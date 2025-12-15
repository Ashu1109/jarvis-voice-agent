# 🤖 Jarvis Voice Agent

A real-time voice AI agent with **sub-1000ms latency**, built on the LiveKit Agents framework. Features MCP (Model Context Protocol) integration, semantic caching, filler audio for perceived responsiveness, and intelligent barge-in handling.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![LiveKit Agents](https://img.shields.io/badge/LiveKit-Agents%201.x-green.svg)](https://docs.livekit.io/agents/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 🎯 Key Features

| Feature | Description |
|---------|-------------|
| **🧠 Semantic Caching** | Redis-based caching with embedding similarity detection reduces MCP tool latency from ~2000ms to ~5ms |
| **🎤 Filler Audio** | Optimistic phrases ("On it...", "Let me check...") mask tool execution latency |
| **🛑 Barge-In Support** | Real-time interruption handling with intelligent operation cancellation |
| **🌐 WebRTC Transport** | UDP-based audio for minimal network latency with native echo cancellation |
| **🔧 macOS Integration** | Native tools for opening apps, web search, and terminal command execution |
| **🔌 MCP Protocol** | Extensible tool system via Model Context Protocol (SSE/stdio transport) |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Jarvis Voice Agent                              │
├─────────────────────────────────────────────────────────────────────────┤
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐           │
│  │   VAD    │───▶│   STT    │───▶│   LLM    │───▶│   TTS    │           │
│  │  Silero  │    │ Deepgram │    │  GPT-4o  │    │  OpenAI  │           │
│  │  200ms   │    │  Nova-2  │    │   200ms  │    │  150ms   │           │
│  └──────────┘    └──────────┘    └────┬─────┘    └──────────┘           │
│                                       │                                  │
│  ┌────────────────────────────────────▼─────────────────────────────────┐│
│  │                       Middleware Layer                                ││
│  │  ┌────────────────┐  ┌────────────────┐  ┌─────────────────────────┐ ││
│  │  │ Semantic Cache │  │  Filler Audio  │  │  Interruption Handler   │ ││
│  │  │    (Redis)     │  │   (Parallel)   │  │      (Barge-In)         │ ││
│  │  │  ~5ms hits     │  │   ~200ms mask  │  │   Cancel operations     │ ││
│  │  └────────────────┘  └────────────────┘  └─────────────────────────┘ ││
│  └──────────────────────────────────────────────────────────────────────┘│
│                                       │                                  │
│  ┌────────────────────────────────────▼─────────────────────────────────┐│
│  │                      Native Tools + MCP Server                        ││
│  │  • open_application  • search_web  • execute_command  • get_weather  ││
│  │  • get_time  • get_calendar  • set_reminder  • get_system_status     ││
│  └──────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 📊 Latency Budget

| Component | Standard | Optimized | Strategy |
|-----------|----------|-----------|----------|
| Transport | 100ms | 30ms | WebRTC (UDP) |
| VAD | 500ms | 200ms | Tuned silence threshold |
| STT | 800ms | 300ms | Deepgram Nova-2 streaming |
| LLM | 600ms | 200ms | GPT-4o with optimized prompts |
| MCP Tools | Variable | 5-50ms | Semantic caching + filler audio |
| TTS | 400ms | 150ms | OpenAI TTS streaming |
| **Total** | **~2.5s** | **~930ms** | **< 1000ms target ✓** |

---

## 📁 Project Structure

```
jarvis-voice-agent/
├── agent/                        # LiveKit Agent Core
│   ├── main.py                   # JarvisAgent class with function tools
│   ├── config.py                 # Configuration management (dataclasses)
│   └── websocket_server.py       # WebSocket server for local clients
│
├── middleware/                   # Latency Optimization Layer
│   ├── semantic_cache.py         # Redis caching + sentence embeddings
│   ├── filler_audio.py           # Optimistic phrase emission
│   └── interruption.py           # Barge-in detection & cancellation
│
├── mac_mcp/                      # macOS MCP Server (Bun/TypeScript)
│   ├── index.ts                  # MCP server entry (stdio transport)
│   ├── ExecuteCommandOnTerminal.ts
│   └── package.json
│
├── mcp_server/                   # Python MCP Server (SSE transport)
│   └── index.ts
│
├── tests/                        # Test Suite
│   ├── test_cache.py             # Semantic cache tests
│   ├── test_interruption.py      # Barge-in handling tests
│   ├── test_latency.py           # Latency benchmarks
│   └── test_mcp_tools.py         # MCP tool tests
│
├── docker-compose.yml            # Multi-service orchestration
├── Dockerfile.agent              # Agent container
├── Dockerfile.mcp                # MCP server container
├── pyproject.toml                # Python dependencies (uv/pip)
└── .env.example                  # Environment template
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **[uv](https://github.com/astral-sh/uv)** package manager (recommended)
- **Redis** (for semantic caching)
- **LiveKit Cloud** account (or self-hosted LiveKit server)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd jarvis-voice-agent

# Install dependencies with uv
uv sync

# Copy environment template
cp .env.example .env
```

### Configuration

Edit `.env` with your API keys:

```env
# LiveKit Connection
LIVEKIT_URL=wss://your-instance.livekit.cloud
LIVEKIT_API_KEY=your_api_key
LIVEKIT_API_SECRET=your_api_secret

# Deepgram (Speech-to-Text)
DEEPGRAM_API_KEY=your_deepgram_key

# OpenAI (LLM + TTS)
OPENAI_API_KEY=your_openai_key

# Cartesia (Optional TTS alternative)
CARTESIA_API_KEY=your_cartesia_key

# Redis (Semantic Caching)
REDIS_URL=redis://localhost:6379/0

# MCP Server
MCP_SERVER_URL=http://localhost:8000/sse
MCP_API_KEY=sk_live_your_secure_api_key_here

# Agent Tuning
AGENT_FILLER_ENABLED=true
AGENT_CACHE_TTL_SECONDS=300
AGENT_VAD_SILENCE_DURATION_MS=200
```

### Running Locally

1. **Start Redis** (if not already running):
   ```bash
   redis-server
   ```

2. **Start the Voice Agent** (dev mode):
   ```bash
   uv run python agent/main.py dev
   ```

3. **Connect via LiveKit** - Use the [LiveKit Agents Playground](https://agents-playground.livekit.io) or your own LiveKit client.

---

## 🐳 Docker Deployment

### Quick Start with Docker Compose

```bash
# 1. Configure environment
cp .env.example .env
# Edit .env with your API keys

# 2. Build and run all services
docker compose up -d

# 3. View logs
docker compose logs -f agent

# 4. Stop services
docker compose down
```

### Services

| Service | Port | Description |
|---------|------|-------------|
| `redis` | 6379 | Semantic cache storage (Redis 7 Alpine) |
| `mcp-server` | 8000 | MCP tool execution server (SSE) |
| `agent` | - | Voice agent (connects to LiveKit Cloud) |

### Build Individual Images

```bash
# Build agent image
docker build -f Dockerfile.agent -t jarvis-agent .

# Build MCP server image
docker build -f Dockerfile.mcp -t jarvis-mcp .

# Run individually
docker run -d --name redis redis:7-alpine
docker run -d --name mcp -p 8000:8000 jarvis-mcp
docker run -d --env-file .env jarvis-agent
```

---

## 🔧 Available Tools

The Jarvis agent comes with built-in tools accessible via voice commands:

| Tool | Description | Example Voice Command |
|------|-------------|-----------------------|
| `get_weather` | Get weather for a location | *"What's the weather in Tokyo?"* |
| `get_time` | Get current time | *"What time is it?"* |
| `get_calendar` | Get upcoming events | *"What's on my calendar?"* |
| `set_reminder` | Set a reminder | *"Remind me to call Mom in 30 minutes"* |
| `open_application` | Open macOS apps | *"Open Google Chrome"* |
| `search_web` | Web search via browser | *"Search for LiveKit documentation"* |
| `execute_command` | Run terminal commands | *"List files in the current directory"* |
| `get_system_status` | Check system health | *"What's the system status?"* |

---

## 🧪 Testing

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run specific test suites
uv run pytest tests/test_cache.py -v      # Cache tests
uv run pytest tests/test_interruption.py -v  # Barge-in tests
uv run pytest tests/test_latency.py -v    # Latency benchmarks
uv run pytest tests/test_mcp_tools.py -v  # MCP tool tests
```

---

## ⚙️ Customization

### Adding New Tools

Add new function tools to `agent/main.py`:

```python
@function_tool
async def my_new_tool(
    self, 
    context: RunContext,
    param1: str,
    param2: int = 10
):
    """Description of what this tool does.
    
    Args:
        param1: Description of first parameter
        param2: Description of second parameter (default: 10)
    """
    # Your implementation here
    return f"Result: {param1}, {param2}"
```

### Customizing Filler Phrases

Edit `agent/config.py`:

```python
@dataclass
class FillerAudioConfig:
    phrases: List[str] = field(default_factory=lambda: [
        "On it...",
        "Let me check...",
        "Accessing the grid...",
        "Computing...",
        # Add your custom phrases
    ])
```

### Tuning VAD Sensitivity

For faster response (more aggressive detection):

```python
VADConfig(
    min_silence_duration_ms=150,  # Lower = faster detection
    activation_threshold=0.4      # Lower = more sensitive
)
```

### Marking Tools as Non-Interruptible

In `middleware/interruption.py`, non-idempotent tools won't be cancelled during barge-in:

```python
self._non_idempotent_tools: Set[str] = {
    "send_email",
    "create_event",
    "delete_file",
    "make_payment",
    # Add tools that should complete even if interrupted
}
```

---

## 📊 Middleware Components

### 1. Semantic Cache (`middleware/semantic_cache.py`)

- **Redis-backed** with TTL-based expiration
- **Exact match caching** via SHA256 hash of tool name + arguments
- **Semantic similarity** using `sentence-transformers` (MiniLM-L6-v2)
- **Temporal proximity** for follow-up queries within 10 seconds

### 2. Filler Audio (`middleware/filler_audio.py`)

- **Latency masking** with optimistic phrases
- **Phrase history** prevents repetition
- **Latency prediction** based on historical tool execution times

### 3. Interruption Handler (`middleware/interruption.py`)

- **Barge-in detection** via VAD during agent speech
- **Operation cancellation** for idempotent tools
- **Context preservation** for non-idempotent operations
- **Conversation truncation** to reflect interrupted turns

---

## 🔌 MCP Servers

### Python MCP Server (SSE)

Located in `mcp_server/` - Runs on port 8000 with Server-Sent Events transport.

### Bun/TypeScript MCP Server (stdio)

Located in `mac_mcp/` - Uses stdio transport for local command execution:

```bash
cd mac_mcp
bun install
bun run index.ts
```

---

## 📚 References

- [LiveKit Agents Documentation](https://docs.livekit.io/agents/)
- [LiveKit Agents Playground](https://agents-playground.livekit.io)
- [Model Context Protocol (MCP)](https://github.com/modelcontextprotocol)
- [Deepgram API](https://developers.deepgram.com/)
- [OpenAI API](https://platform.openai.com/docs)

---

## 📄 License

MIT License - see [LICENSE](LICENSE) file for details.

---

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request
