"""
Interruption and Barge-In Tests

Tests for the barge-in detection and interruption handling system.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

import sys
sys.path.insert(0, str(__file__).rsplit("/", 2)[0])

from middleware.interruption import (
    InterruptionHandler,
    InterruptionState,
    InterruptionContext,
    ConversationContextManager,
    PendingOperation
)
from middleware.filler_audio import FillerAudioManager, FillerConfig


@pytest.fixture
def handler():
    """Create an InterruptionHandler."""
    return InterruptionHandler()


@pytest.fixture
def context_mgr():
    """Create a ConversationContextManager."""
    return ConversationContextManager()


@pytest.fixture
def filler_mgr():
    """Create a FillerAudioManager."""
    return FillerAudioManager()


class TestInterruptionState:
    """Test state management."""
    
    def test_initial_state_idle(self, handler):
        """Handler should start in IDLE state."""
        assert handler.state == InterruptionState.IDLE
    
    def test_state_transition(self, handler):
        """State should transition correctly."""
        handler.set_state(InterruptionState.SPEAKING)
        assert handler.state == InterruptionState.SPEAKING
        
        handler.set_state(InterruptionState.INTERRUPTED)
        assert handler.state == InterruptionState.INTERRUPTED


class TestOperationTracking:
    """Test pending operation tracking."""
    
    def test_register_operation(self, handler):
        """Should track registered operations."""
        handler.register_operation(
            operation_id="op1",
            operation_type="mcp_tool",
            tool_name="get_weather"
        )
        
        assert "op1" in handler._pending_operations
        assert handler._pending_operations["op1"].tool_name == "get_weather"
    
    def test_unregister_operation(self, handler):
        """Should remove completed operations."""
        handler.register_operation("op1", "mcp_tool")
        handler.unregister_operation("op1")
        
        assert "op1" not in handler._pending_operations
    
    def test_idempotent_tool_detection(self, handler):
        """Should correctly identify idempotent tools."""
        handler.register_operation(
            "op1", "mcp_tool", tool_name="get_weather"
        )
        assert handler._pending_operations["op1"].is_idempotent == True
        
        handler.register_operation(
            "op2", "mcp_tool", tool_name="send_email"
        )
        assert handler._pending_operations["op2"].is_idempotent == False


class TestInterruptionHandling:
    """Test barge-in handling."""
    
    def test_can_be_interrupted_while_speaking(self, handler):
        """Should be interruptible while speaking."""
        handler.set_state(InterruptionState.IDLE)
        assert handler.can_be_interrupted() == False
        
        handler.set_state(InterruptionState.SPEAKING)
        assert handler.can_be_interrupted() == True
    
    def test_can_be_interrupted_while_executing(self, handler):
        """Should be interruptible while executing tools."""
        handler.set_state(InterruptionState.TOOL_EXECUTING)
        assert handler.can_be_interrupted() == True
    
    @pytest.mark.asyncio
    async def test_handle_interruption_clears_audio(self, handler):
        """Interruption should clear audio buffer."""
        clear_called = False
        
        async def mock_clear():
            nonlocal clear_called
            clear_called = True
        
        handler._on_audio_clear = mock_clear
        handler.set_state(InterruptionState.SPEAKING)
        
        await handler.handle_interruption()
        
        assert clear_called
    
    @pytest.mark.asyncio
    async def test_handle_interruption_cancels_idempotent_ops(self, handler):
        """Should cancel idempotent operations."""
        task = MagicMock()
        task.done.return_value = False
        task.cancel = MagicMock()
        
        handler.register_operation(
            "op1", "mcp_tool",
            tool_name="get_weather",
            task=task
        )
        handler.set_state(InterruptionState.SPEAKING)
        
        await handler.handle_interruption()
        
        task.cancel.assert_called_once()
        assert "op1" not in handler._pending_operations
    
    @pytest.mark.asyncio
    async def test_handle_interruption_preserves_non_idempotent(self, handler):
        """Should NOT cancel non-idempotent operations."""
        task = MagicMock()
        task.done.return_value = False
        task.cancel = MagicMock()
        
        handler.register_operation(
            "op1", "mcp_tool",
            tool_name="send_email",  # Non-idempotent
            task=task
        )
        handler.set_state(InterruptionState.SPEAKING)
        
        await handler.handle_interruption()
        
        task.cancel.assert_not_called()
        assert "op1" in handler._pending_operations


class TestContextManager:
    """Test conversation context management."""
    
    def test_add_turn(self, context_mgr):
        """Should add conversation turns."""
        context_mgr.add_turn("user", "Hello Jarvis")
        context_mgr.add_turn("assistant", "Hello! How can I help?")
        
        context = context_mgr.get_context()
        assert len(context) == 2
        assert context[0]["role"] == "user"
        assert context[1]["role"] == "assistant"
    
    def test_update_interrupted_turn(self, context_mgr):
        """Should truncate interrupted assistant turns."""
        context_mgr.add_turn("user", "Read my email")
        context_mgr.add_turn("assistant", "Here is your email summary with lots of details and information that goes on and on")
        
        interruption_ctx = InterruptionContext(
            interrupted_text="Here is your email summary with lots of details and information that goes on and on",
            interrupted_at_word=5
        )
        
        context_mgr.update_last_assistant_turn(interruption_ctx)
        
        context = context_mgr.get_context()
        assert "[interrupted by user]" in context[1]["content"]
        assert context[1]["was_interrupted"] == True
    
    def test_clear_context(self, context_mgr):
        """Should clear all history."""
        context_mgr.add_turn("user", "Hello")
        context_mgr.clear()
        
        assert len(context_mgr.get_context()) == 0


class TestFillerAudioManager:
    """Test filler audio functionality."""
    
    def test_phrase_selection_no_repetition(self, filler_mgr):
        """Should avoid repeating recent phrases."""
        phrases = set()
        for _ in range(4):
            phrase = filler_mgr._select_phrase()
            phrases.add(phrase)
        
        # With history_size=3, we should have at least 2 unique phrases
        assert len(phrases) >= 2
    
    @pytest.mark.asyncio
    async def test_filler_emission_on_slow_tool(self, filler_mgr):
        """Should emit filler for slow tools."""
        emitted = []
        
        async def mock_say(text):
            emitted.append(text)
        
        filler_mgr.set_say_callback(mock_say)
        
        await filler_mgr.on_tool_call_start("slow_tool", expected_latency_ms=1000)
        
        # Give time for async emission
        await asyncio.sleep(0.1)
        
        assert len(emitted) == 1
        assert emitted[0] in filler_mgr.config.phrases
    
    @pytest.mark.asyncio
    async def test_no_filler_for_fast_tool(self, filler_mgr):
        """Should NOT emit filler for fast tools."""
        filler_mgr.config.min_latency_threshold_ms = 500
        emitted = []
        
        async def mock_say(text):
            emitted.append(text)
        
        filler_mgr.set_say_callback(mock_say)
        
        # Tool expected to be fast
        await filler_mgr.on_tool_call_start("fast_tool", expected_latency_ms=100)
        
        await asyncio.sleep(0.1)
        
        assert len(emitted) == 0
    
    def test_cancel_filler(self, filler_mgr):
        """Should cancel active filler task."""
        # Create a mock task
        mock_task = MagicMock()
        mock_task.done.return_value = False
        mock_task.cancel = MagicMock()
        
        filler_mgr._active_filler_task = mock_task
        filler_mgr.cancel_filler()
        
        mock_task.cancel.assert_called_once()
        assert filler_mgr._active_filler_task is None


class TestEndToEndInterruption:
    """Test full interruption flow."""
    
    @pytest.mark.asyncio
    async def test_full_barge_in_flow(self):
        """Test complete barge-in scenario."""
        handler = InterruptionHandler()
        context_mgr = ConversationContextManager()
        filler_mgr = FillerAudioManager()
        
        audio_cleared = False
        
        async def clear_audio():
            nonlocal audio_cleared
            audio_cleared = True
        
        async def update_context(ctx):
            context_mgr.update_last_assistant_turn(ctx)
        
        handler._on_audio_clear = clear_audio
        handler._on_context_update = update_context
        
        # Setup: Agent is speaking
        context_mgr.add_turn("user", "Read my calendar")
        context_mgr.add_turn("assistant", "Here are your upcoming events for today and tomorrow and the rest of the week")
        handler.on_speech_output_start("Here are your upcoming events for today and tomorrow and the rest of the week")
        
        # Simulate speaking a few words
        for _ in range(5):
            handler.on_speech_word_spoken()
        
        # User interrupts
        assert handler.can_be_interrupted()
        result = await handler.handle_interruption()
        
        # Verify
        assert audio_cleared
        assert handler.state == InterruptionState.IDLE
        assert result.interrupted_at_word == 5
        
        # Check context was updated
        context = context_mgr.get_context()
        assert context[1]["was_interrupted"] == True
