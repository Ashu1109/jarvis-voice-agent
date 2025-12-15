"""
Optimistic Filler Audio System

Masks tool execution latency by emitting filler phrases ("On it...", "Let me check...")
immediately upon detecting a tool call, parallel to MCP execution.

Transforms: User → Silence (2s) → Result
Into:       User → "On it..." (200ms) → Result
"""

import asyncio
import logging
import random
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Awaitable

logger = logging.getLogger("jarvis.filler")


@dataclass
class FillerConfig:
    """Configuration for filler audio behavior."""
    enabled: bool = True
    phrases: List[str] = field(default_factory=lambda: [
        "On it...",
        "Let me check...",
        "One moment...",
        "Accessing the grid...",
        "Looking into that...",
        "Working on it...",
        "Just a sec...",
        "Checking now...",
    ])
    # Only emit filler if we expect tool to take longer than this
    min_latency_threshold_ms: int = 500
    # Track recently used phrases to avoid repetition
    history_size: int = 3


class FillerAudioManager:
    """
    Manages optimistic filler audio emission during tool execution.
    
    This class coordinates with the voice assistant to emit short
    acknowledgment phrases while waiting for slow tool operations.
    """
    
    def __init__(
        self,
        config: Optional[FillerConfig] = None,
        say_callback: Optional[Callable[[str], Awaitable[None]]] = None
    ):
        """
        Initialize the filler audio manager.
        
        Args:
            config: Filler audio configuration
            say_callback: Async callback to speak text (injected from VoiceAssistant)
        """
        self.config = config or FillerConfig()
        self._say_callback = say_callback
        self._phrase_history: List[str] = []
        self._active_filler_task: Optional[asyncio.Task] = None
        self._tool_start_times: dict[str, float] = {}
        
    def set_say_callback(self, callback: Callable[[str], Awaitable[None]]) -> None:
        """Set the speech synthesis callback (injected at runtime)."""
        self._say_callback = callback
        
    def _select_phrase(self) -> str:
        """
        Select a filler phrase, avoiding recent repetition.
        
        Returns:
            A filler phrase not recently used
        """
        available = [p for p in self.config.phrases if p not in self._phrase_history]
        if not available:
            # All phrases used recently, reset history
            self._phrase_history.clear()
            available = self.config.phrases
            
        phrase = random.choice(available)
        
        # Update history
        self._phrase_history.append(phrase)
        if len(self._phrase_history) > self.config.history_size:
            self._phrase_history.pop(0)
            
        return phrase
    
    async def on_tool_call_start(
        self,
        tool_name: str,
        expected_latency_ms: Optional[int] = None
    ) -> None:
        """
        Called when a tool execution begins.
        
        If the expected latency exceeds the threshold, immediately
        emits a filler phrase in parallel with the tool execution.
        
        Args:
            tool_name: Name of the tool being executed
            expected_latency_ms: Optional expected execution time
        """
        if not self.config.enabled or not self._say_callback:
            return
            
        self._tool_start_times[tool_name] = time.time()
        
        # Check if we should emit filler
        should_emit = (
            expected_latency_ms is None or 
            expected_latency_ms >= self.config.min_latency_threshold_ms
        )
        
        if should_emit:
            phrase = self._select_phrase()
            logger.info(f"Emitting filler for {tool_name}: '{phrase}'")
            
            # Fire and forget - don't await, run in parallel
            self._active_filler_task = asyncio.create_task(
                self._emit_filler(phrase)
            )
    
    async def _emit_filler(self, phrase: str) -> None:
        """Emit a filler phrase via the speech callback."""
        try:
            if self._say_callback:
                await self._say_callback(phrase)
        except asyncio.CancelledError:
            logger.debug("Filler emission cancelled")
        except Exception as e:
            logger.warning(f"Filler emission failed: {e}")
    
    async def on_tool_call_end(self, tool_name: str) -> None:
        """
        Called when a tool execution completes.
        
        Logs latency metrics for monitoring.
        
        Args:
            tool_name: Name of the completed tool
        """
        if tool_name in self._tool_start_times:
            latency = (time.time() - self._tool_start_times[tool_name]) * 1000
            logger.info(f"Tool {tool_name} completed in {latency:.0f}ms")
            del self._tool_start_times[tool_name]
    
    def cancel_filler(self) -> None:
        """Cancel any active filler audio (used during interruption)."""
        if self._active_filler_task and not self._active_filler_task.done():
            self._active_filler_task.cancel()
            self._active_filler_task = None
            logger.debug("Cancelled active filler audio")


class ToolLatencyPredictor:
    """
    Tracks historical latency of tool executions to predict
    whether filler audio should be emitted.
    """
    
    def __init__(self, default_estimate_ms: int = 1000):
        self._latencies: dict[str, List[float]] = {}
        self._max_history = 10
        self._default_estimate = default_estimate_ms
        
    def record(self, tool_name: str, latency_ms: float) -> None:
        """Record an observed latency for a tool."""
        if tool_name not in self._latencies:
            self._latencies[tool_name] = []
        
        self._latencies[tool_name].append(latency_ms)
        
        # Keep only recent history
        if len(self._latencies[tool_name]) > self._max_history:
            self._latencies[tool_name].pop(0)
    
    def predict(self, tool_name: str) -> int:
        """
        Predict expected latency for a tool based on history.
        
        Returns:
            Estimated latency in milliseconds
        """
        if tool_name not in self._latencies or not self._latencies[tool_name]:
            return self._default_estimate
            
        # Use 75th percentile for conservative estimate
        latencies = sorted(self._latencies[tool_name])
        idx = int(len(latencies) * 0.75)
        return int(latencies[idx])


# Global instances
filler_manager = FillerAudioManager()
latency_predictor = ToolLatencyPredictor()
