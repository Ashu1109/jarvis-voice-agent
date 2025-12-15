"""
Middleware package for Jarvis Voice Agent.

Contains latency optimization components:
- Semantic caching for MCP tool results
- Filler audio for perceived responsiveness  
- Interruption handling for barge-in support
"""

from .semantic_cache import SemanticCache, semantic_cache
from .filler_audio import FillerAudioManager, filler_manager, latency_predictor
from .interruption import (
    InterruptionHandler,
    InterruptionState,
    ConversationContextManager,
    interruption_handler,
    context_manager
)

__all__ = [
    # Semantic Cache
    "SemanticCache",
    "semantic_cache",
    
    # Filler Audio
    "FillerAudioManager", 
    "filler_manager",
    "latency_predictor",
    
    # Interruption
    "InterruptionHandler",
    "InterruptionState",
    "ConversationContextManager",
    "interruption_handler",
    "context_manager",
]
