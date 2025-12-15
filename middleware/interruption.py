"""
Barge-In and Interruption Handler

Provides real-time interruption handling for the voice agent:
- Detects user speech during agent output
- Clears audio output buffer immediately
- Cancels LLM generation stream
- Cancels pending MCP tool calls (if idempotent)
- Truncates context window to reflect interrupted turn
"""

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, List, Optional, Set, Awaitable

logger = logging.getLogger("jarvis.interruption")


class InterruptionState(Enum):
    """Current state of the voice agent output."""
    IDLE = "idle"
    SPEAKING = "speaking"
    TOOL_EXECUTING = "tool_executing"
    INTERRUPTED = "interrupted"


@dataclass
class PendingOperation:
    """Represents a cancellable operation."""
    operation_id: str
    operation_type: str  # "llm_stream", "tts_stream", "mcp_tool"
    tool_name: Optional[str] = None
    is_idempotent: bool = True
    task: Optional[asyncio.Task] = None
    
    def cancel(self) -> bool:
        """Attempt to cancel this operation."""
        if self.task and not self.task.done():
            self.task.cancel()
            return True
        return False


@dataclass
class InterruptionContext:
    """Context preserved when an interruption occurs."""
    interrupted_text: str = ""
    interrupted_at_word: int = 0
    pending_tool_results: dict = field(default_factory=dict)


class InterruptionHandler:
    """
    Manages barge-in detection and graceful interruption of agent output.
    
    A true "real-time" agent must be interruptible. If Jarvis is reading
    a long email summary and the user says "Stop," the agent must cease instantly.
    """
    
    def __init__(
        self,
        on_audio_clear: Optional[Callable[[], Awaitable[None]]] = None,
        on_context_update: Optional[Callable[[InterruptionContext], Awaitable[None]]] = None
    ):
        """
        Initialize the interruption handler.
        
        Args:
            on_audio_clear: Callback to clear audio output buffer
            on_context_update: Callback to update conversation context
        """
        self._state = InterruptionState.IDLE
        self._pending_operations: dict[str, PendingOperation] = {}
        self._on_audio_clear = on_audio_clear
        self._on_context_update = on_context_update
        self._current_output_text = ""
        self._output_word_count = 0
        
        # Idempotent tools that are safe to cancel
        self._idempotent_tools: Set[str] = {
            "get_weather",
            "get_time",
            "get_calendar",
            "search",
            "read_file",
            "list_files",
            "get_email",
            "get_status",
        }
        
        # Non-idempotent tools that should complete
        self._non_idempotent_tools: Set[str] = {
            "send_email",
            "create_event",
            "delete_file",
            "update_record",
            "make_payment",
        }
    
    @property
    def state(self) -> InterruptionState:
        """Get current interruption state."""
        return self._state
    
    def set_state(self, state: InterruptionState) -> None:
        """Update the current state."""
        logger.debug(f"State transition: {self._state.value} -> {state.value}")
        self._state = state
    
    def register_operation(
        self,
        operation_id: str,
        operation_type: str,
        task: Optional[asyncio.Task] = None,
        tool_name: Optional[str] = None
    ) -> None:
        """
        Register a pending operation that may need to be cancelled.
        
        Args:
            operation_id: Unique identifier for the operation
            operation_type: Type of operation (llm_stream, tts_stream, mcp_tool)
            task: Asyncio task associated with the operation
            tool_name: For MCP tools, the tool name
        """
        is_idempotent = True
        if tool_name:
            is_idempotent = tool_name not in self._non_idempotent_tools
            
        self._pending_operations[operation_id] = PendingOperation(
            operation_id=operation_id,
            operation_type=operation_type,
            tool_name=tool_name,
            is_idempotent=is_idempotent,
            task=task
        )
        logger.debug(f"Registered operation: {operation_id} ({operation_type})")
    
    def unregister_operation(self, operation_id: str) -> None:
        """Remove a completed operation from tracking."""
        if operation_id in self._pending_operations:
            del self._pending_operations[operation_id]
            logger.debug(f"Unregistered operation: {operation_id}")
    
    def on_speech_output_start(self, text: str) -> None:
        """Called when the agent starts speaking."""
        self._state = InterruptionState.SPEAKING
        self._current_output_text = text
        self._output_word_count = 0
    
    def on_speech_word_spoken(self) -> None:
        """Called as each word is spoken (for partial tracking)."""
        self._output_word_count += 1
    
    async def handle_interruption(self) -> InterruptionContext:
        """
        Handle a user interruption (barge-in).
        
        This is triggered when VAD detects user speech while
        the agent is outputting audio.
        
        Returns:
            Context about what was interrupted
        """
        logger.info("Handling user interruption (barge-in)")
        self._state = InterruptionState.INTERRUPTED
        
        # 1. Clear audio output buffer
        if self._on_audio_clear:
            await self._on_audio_clear()
        
        # 2. Cancel pending operations
        cancelled_ops = []
        preserved_ops = []
        
        for op_id, operation in list(self._pending_operations.items()):
            if operation.is_idempotent:
                if operation.cancel():
                    cancelled_ops.append(op_id)
                    del self._pending_operations[op_id]
            else:
                # Don't cancel non-idempotent operations
                preserved_ops.append(op_id)
                logger.warning(
                    f"Preserving non-idempotent operation: {op_id} ({operation.tool_name})"
                )
        
        if cancelled_ops:
            logger.info(f"Cancelled operations: {cancelled_ops}")
        if preserved_ops:
            logger.info(f"Preserved operations (non-idempotent): {preserved_ops}")
        
        # 3. Create interruption context
        context = InterruptionContext(
            interrupted_text=self._current_output_text,
            interrupted_at_word=self._output_word_count,
            pending_tool_results={
                op_id: op.tool_name 
                for op_id, op in self._pending_operations.items()
            }
        )
        
        # 4. Notify context update callback
        if self._on_context_update:
            await self._on_context_update(context)
        
        # 5. Reset to idle
        self._state = InterruptionState.IDLE
        self._current_output_text = ""
        self._output_word_count = 0
        
        return context
    
    def can_be_interrupted(self) -> bool:
        """Check if the agent can currently be interrupted."""
        return self._state in (
            InterruptionState.SPEAKING,
            InterruptionState.TOOL_EXECUTING
        )
    
    def add_idempotent_tool(self, tool_name: str) -> None:
        """Mark a tool as safe to cancel during interruption."""
        self._idempotent_tools.add(tool_name)
        self._non_idempotent_tools.discard(tool_name)
    
    def add_non_idempotent_tool(self, tool_name: str) -> None:
        """Mark a tool as NOT safe to cancel during interruption."""
        self._non_idempotent_tools.add(tool_name)
        self._idempotent_tools.discard(tool_name)


class ConversationContextManager:
    """
    Manages conversation context updates after interruptions.
    
    When an interruption occurs, the context window needs to be
    updated to reflect that the previous turn was truncated.
    """
    
    def __init__(self):
        self._conversation_history: List[dict] = []
        
    def add_turn(self, role: str, content: str, was_interrupted: bool = False) -> None:
        """Add a turn to the conversation history."""
        self._conversation_history.append({
            "role": role,
            "content": content,
            "was_interrupted": was_interrupted
        })
    
    def update_last_assistant_turn(self, context: InterruptionContext) -> None:
        """
        Update the last assistant turn to reflect interruption.
        
        The truncated content helps the LLM understand that its
        previous response was cut off by the user.
        """
        if not self._conversation_history:
            return
            
        # Find last assistant turn
        for i in range(len(self._conversation_history) - 1, -1, -1):
            if self._conversation_history[i]["role"] == "assistant":
                original = self._conversation_history[i]["content"]
                words = original.split()
                truncated = " ".join(words[:context.interrupted_at_word])
                
                self._conversation_history[i] = {
                    "role": "assistant",
                    "content": f"{truncated}... [interrupted by user]",
                    "was_interrupted": True
                }
                logger.debug(f"Updated context: truncated to {context.interrupted_at_word} words")
                break
    
    def get_context(self) -> List[dict]:
        """Get the current conversation context."""
        return self._conversation_history.copy()
    
    def clear(self) -> None:
        """Clear conversation history."""
        self._conversation_history.clear()


# Global instances
interruption_handler = InterruptionHandler()
context_manager = ConversationContextManager()
