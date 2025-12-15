"""
Jarvis Voice Agent - Configuration Management

Centralized configuration with environment variable loading and validation.
"""

import os
from dataclasses import dataclass, field
from typing import List
from dotenv import load_dotenv

load_dotenv()


@dataclass
class LiveKitConfig:
    """LiveKit connection configuration."""
    url: str = field(default_factory=lambda: os.getenv("LIVEKIT_URL", ""))
    api_key: str = field(default_factory=lambda: os.getenv("LIVEKIT_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("LIVEKIT_API_SECRET", ""))


@dataclass
class STTConfig:
    """Speech-to-Text configuration (Deepgram Nova-2)."""
    provider: str = "deepgram"
    api_key: str = field(default_factory=lambda: os.getenv("DEEPGRAM_API_KEY", ""))
    model: str = "nova-2"
    language: str = "en-US"


@dataclass
class LLMConfig:
    """LLM configuration (OpenAI GPT-4o)."""
    provider: str = "openai"
    api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    model: str = "gpt-4o"
    temperature: float = 0.7
    max_tokens: int = 1024


@dataclass
class TTSConfig:
    """Text-to-Speech configuration (Cartesia Sonic)."""
    provider: str = "cartesia"
    api_key: str = field(default_factory=lambda: os.getenv("CARTESIA_API_KEY", ""))
    model: str = "sonic-english"
    voice: str = "794f9389-aac1-45b6-b726-9d9369183238"  # Default Cartesia voice


@dataclass
class VADConfig:
    """Voice Activity Detection configuration (optimized for low latency)."""
    # Aggressive settings for "Jarvis" feel
    min_silence_duration_ms: int = field(
        default_factory=lambda: int(os.getenv("AGENT_VAD_SILENCE_DURATION_MS", "200"))
    )
    speech_duration_threshold_ms: int = 100
    padding_duration_ms: int = 200
    activation_threshold: float = 0.5


@dataclass
class CacheConfig:
    """Semantic caching configuration (Redis)."""
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    ttl_seconds: int = field(
        default_factory=lambda: int(os.getenv("AGENT_CACHE_TTL_SECONDS", "300"))
    )
    semantic_similarity_threshold: float = 0.85
    embedding_model: str = "all-MiniLM-L6-v2"


@dataclass
class MCPConfig:
    """MCP Server configuration."""
    server_url: str = field(default_factory=lambda: os.getenv("MCP_SERVER_URL", "http://localhost:8000/sse"))
    api_key: str = field(default_factory=lambda: os.getenv("MCP_API_KEY", ""))
    session_timeout_seconds: int = 300


@dataclass
class FillerAudioConfig:
    """Optimistic filler audio configuration."""
    enabled: bool = field(
        default_factory=lambda: os.getenv("AGENT_FILLER_ENABLED", "true").lower() == "true"
    )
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
    min_tool_latency_ms: int = 500  # Only use filler if tool takes > 500ms


@dataclass
class AgentConfig:
    """Main agent configuration aggregating all sub-configs."""
    livekit: LiveKitConfig = field(default_factory=LiveKitConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    vad: VADConfig = field(default_factory=VADConfig)
    cache: CacheConfig = field(default_factory=CacheConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    filler: FillerAudioConfig = field(default_factory=FillerAudioConfig)
    
    # System prompt for the agent
    system_prompt: str = """You are Jarvis, an advanced AI assistant with real-time voice capabilities.
You have access to various tools through the MCP protocol to help users with their tasks.
Respond concisely and naturally, as if in a conversation.
When using tools, be efficient and report results clearly.
If you encounter errors, explain them simply without technical jargon."""

    def validate(self) -> List[str]:
        """Validate configuration and return list of missing required fields."""
        missing = []
        if not self.livekit.url:
            missing.append("LIVEKIT_URL")
        if not self.livekit.api_key:
            missing.append("LIVEKIT_API_KEY")
        if not self.livekit.api_secret:
            missing.append("LIVEKIT_API_SECRET")
        if not self.stt.api_key:
            missing.append("DEEPGRAM_API_KEY")
        if not self.llm.api_key:
            missing.append("OPENAI_API_KEY")
        if not self.tts.api_key:
            missing.append("CARTESIA_API_KEY")
        return missing


# Global configuration instance
config = AgentConfig()
