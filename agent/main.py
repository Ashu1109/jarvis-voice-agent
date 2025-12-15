"""
Jarvis Voice Agent - Main Entrypoint

LiveKit-based real-time voice agent with MCP integration and
latency optimization through semantic caching, filler audio,
and intelligent interruption handling.

Updated for livekit-agents 1.x API.
"""

import asyncio
import logging
import os
import ssl
import sys
from typing import Optional

# Fix SSL certificate verification on macOS
import certifi
os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()

from dotenv import load_dotenv

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    MetricsCollectedEvent,
    RunContext,
    cli,
    metrics,
    room_io,
)
from livekit.agents.llm import function_tool
from livekit.plugins import silero, deepgram, openai

# Local imports
sys.path.insert(0, str(__file__).rsplit("/", 2)[0])
from agent.config import config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("jarvis")

load_dotenv()


class JarvisAgent(Agent):
    """
    Main Jarvis Voice Agent class.
    
    Integrates all components:
    - LiveKit AgentSession for audio handling
    - MCP for tool execution (via function tools)
    - Semantic caching for latency reduction
    - Filler audio for perceived responsiveness
    - Interruption handling for barge-in
    """
    
    def __init__(self) -> None:
        super().__init__(
            instructions=config.system_prompt
        )
    
    async def on_enter(self):
        """Called when the agent is added to the session."""
        # Send initial greeting
        self.session.generate_reply(allow_interruptions=False)
    
    # ==========================================================================
    # TOOL DEFINITIONS - These are exposed to the LLM
    # ==========================================================================
    
    @function_tool
    async def get_weather(
        self, 
        context: RunContext, 
        location: str,
        units: str = "celsius"
    ):
        """Get the current weather for a location.
        
        Args:
            location: City name or location to get weather for
            units: Temperature units - 'celsius' or 'fahrenheit'
        """
        logger.info(f"Getting weather for {location}")
        
        # Mock implementation - replace with real weather API
        temp = 22 if units == "celsius" else 72
        unit_symbol = "°C" if units == "celsius" else "°F"
        
        return f"The weather in {location} is partly cloudy with a temperature of {temp}{unit_symbol}."
    
    @function_tool
    async def get_time(
        self,
        context: RunContext,
        timezone: str = "UTC"
    ):
        """Get the current time, optionally for a specific timezone.
        
        Args:
            timezone: Timezone name (e.g., 'America/New_York')
        """
        from datetime import datetime
        now = datetime.now()
        return f"The current time is {now.strftime('%H:%M:%S')} on {now.strftime('%A, %B %d, %Y')}."
    
    @function_tool
    async def search(
        self,
        context: RunContext,
        query: str
    ):
        """Search for information on a topic.
        
        Args:
            query: The search query
        """
        logger.info(f"Searching for: {query}")
        
        # Mock implementation - replace with real search API
        return f"Here are the search results for '{query}': This is a mock search result. In production, integrate with a real search API."
    
    @function_tool
    async def get_calendar(
        self,
        context: RunContext,
        days: int = 7
    ):
        """Get upcoming calendar events.
        
        Args:
            days: Number of days to look ahead
        """
        logger.info(f"Getting calendar for next {days} days")
        
        # Mock implementation
        return f"You have a team standup tomorrow at 9 AM and a project review today at 2 PM."
    
    @function_tool
    async def set_reminder(
        self,
        context: RunContext,
        message: str,
        time: str
    ):
        """Set a reminder for a specific time.
        
        Args:
            message: The reminder message
            time: When to remind (natural language like 'in 30 minutes' or ISO format)
        """
        logger.info(f"Setting reminder: {message} at {time}")
        
        # Mock implementation
        return f"I've set a reminder for you: '{message}' at {time}."
    
    @function_tool
    async def get_system_status(self, context: RunContext):
        """Get system status and health information."""
        return "All systems are operational. Jarvis is running normally."
    
    @function_tool
    async def open_application(
        self,
        context: RunContext,
        app_name: str,
        url: str = ""
    ):
        """Open an application on macOS. Use this to open apps like Chrome, Safari, Finder, etc.
        
        Args:
            app_name: The name of the application (e.g., 'Google Chrome', 'Safari', 'Finder', 'Terminal', 'Visual Studio Code')
            url: Optional URL to open in the browser (only for browser apps)
        """
        import subprocess
        logger.info(f"Opening application: {app_name}")
        
        try:
            if url and app_name.lower() in ['google chrome', 'chrome', 'safari', 'firefox', 'arc']:
                # Open URL in specific browser
                cmd = f'open -a "{app_name}" "{url}"'
            else:
                # Just open the application
                cmd = f'open -a "{app_name}"'
            
            result = subprocess.run(
                cmd,
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                return f"Successfully opened {app_name}"
            else:
                return f"Could not open {app_name}: {result.stderr}"
        except subprocess.TimeoutExpired:
            return f"Timed out while opening {app_name}"
        except Exception as e:
            return f"Error opening {app_name}: {str(e)}"
    
    @function_tool
    async def search_web(
        self,
        context: RunContext,
        query: str,
        browser: str = "Google Chrome"
    ):
        """Search the web for a query using a browser. Opens Chrome/Safari and performs a Google search.
        
        Args:
            query: The search query to look up
            browser: Browser to use (default: 'Google Chrome')
        """
        import subprocess
        import urllib.parse
        logger.info(f"Web search for: {query}")
        
        try:
            encoded_query = urllib.parse.quote(query)
            url = f"https://www.google.com/search?q={encoded_query}"
            cmd = f'open -a "{browser}" "{url}"'
            
            result = subprocess.run(
                cmd,
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                return f"Opened {browser} and searched for '{query}'"
            else:
                return f"Could not perform search: {result.stderr}"
        except Exception as e:
            return f"Error searching: {str(e)}"
    
    @function_tool
    async def execute_command(
        self,
        context: RunContext,
        command: str
    ):
        """Execute a shell command on macOS.
        
        This is for running terminal commands. For opening applications, use open_application instead.
        For web searches, use search_web instead.
        
        Examples of valid commands:
        - 'ls -la' (list files)
        - 'pwd' (print working directory)
        - 'echo "Hello"' (print text)
        - 'mkdir test' (create directory)
        
        Args:
            command: The shell command to execute
        """
        import subprocess
        logger.info(f"Executing command: {command}")
        
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                return f"Command executed successfully:\n{result.stdout}"
            else:
                return f"Command failed with error:\n{result.stderr}"
        except subprocess.TimeoutExpired:
            return "Command timed out after 30 seconds."
        except Exception as e:
            return f"Error executing command: {str(e)}"


# Create the agent server
server = AgentServer()


def prewarm(proc: JobProcess):
    """
    Prewarm function to load models before job starts.
    
    This reduces latency when the first user connects.
    """
    proc.userdata["vad"] = silero.VAD.load()
    logger.info("VAD model prewarmed")


server.setup_fnc = prewarm


@server.rtc_session()
async def entrypoint(ctx: JobContext):
    """
    Main entrypoint for the LiveKit agent worker.
    
    This function is called when the agent joins a room.
    """
    logger.info(f"Agent joining room: {ctx.room.name}")
    
    # Add context fields for logging
    ctx.log_context_fields = {
        "room": ctx.room.name,
    }
    
    # Create the agent session with our components
    session = AgentSession(
        # Speech-to-text with Deepgram
        stt=deepgram.STT(
            model=config.stt.model,
            language=config.stt.language,
        ),
        # LLM with OpenAI
        llm=openai.LLM(
            model=config.llm.model,
            temperature=config.llm.temperature,
        ),
        # Text-to-speech with OpenAI (using existing API key)
        tts=openai.TTS(
            model="tts-1",
            voice="alloy",
        ),
        # VAD from prewarm
        vad=ctx.proc.userdata["vad"],
    )
    
    # Set up metrics logging
    usage_collector = metrics.UsageCollector()
    
    @session.on("metrics_collected")
    def _on_metrics_collected(ev: MetricsCollectedEvent):
        metrics.log_metrics(ev.metrics)
        usage_collector.collect(ev.metrics)
    
    async def log_usage():
        summary = usage_collector.get_summary()
        logger.info(f"Usage: {summary}")
    
    ctx.add_shutdown_callback(log_usage)
    
    # Start the session with our Jarvis agent
    await session.start(
        agent=JarvisAgent(),
        room=ctx.room,
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(),
        ),
    )


async def handle_electron_command(command: str) -> str:
    """
    Handle text commands from the Electron app.
    
    This provides a simple interface for local command execution
    without going through LiveKit.
    """
    import subprocess
    
    logger.info(f"Electron command received: {command}")
    
    # Check for sudo commands
    if command.strip().startswith("sudo "):
        return "Sudo commands should be executed through the Electron app's secure handler."
    
    # Execute regular commands
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=30
        )
        if result.returncode == 0:
            return result.stdout or "Command executed successfully."
        else:
            return f"Command failed: {result.stderr}"
    except subprocess.TimeoutExpired:
        return "Command timed out after 30 seconds."
    except Exception as e:
        return f"Error: {str(e)}"


async def handle_electron_audio(audio_data: bytes) -> str:
    """
    Handle audio data from the Electron app.
    
    Uses Deepgram to transcribe the audio and returns the result.
    """
    import httpx
    
    api_key = os.getenv("DEEPGRAM_API_KEY", "")
    if not api_key:
        logger.error("DEEPGRAM_API_KEY not set")
        return ""
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.deepgram.com/v1/listen?model=nova-2&smart_format=true",
                headers={
                    "Authorization": f"Token {api_key}",
                    "Content-Type": "audio/webm"
                },
                content=audio_data,
                timeout=10.0
            )
            
            if response.status_code == 200:
                result = response.json()
                transcript = result.get("results", {}).get("channels", [{}])[0].get("alternatives", [{}])[0].get("transcript", "")
                if transcript:
                    logger.info(f"Transcript: {transcript}")
                    # Broadcast transcript to all clients
                    if ws_server_instance and ws_server_instance.clients:
                        await ws_server_instance.broadcast({"type": "transcript", "text": transcript})
                return transcript
            else:
                logger.error(f"Deepgram error: {response.status_code}")
                return ""
    except Exception as e:
        logger.error(f"Audio transcription error: {e}")
        return ""


# Global WebSocket server instance
ws_server_instance = None


async def start_websocket_server():
    """Start WebSocket server for Electron app communication."""
    global ws_server_instance
    
    try:
        from agent.websocket_server import create_websocket_server
        
        ws_server_instance = await create_websocket_server(
            host="localhost",
            port=8765,
            on_command=handle_electron_command,
            on_audio=handle_electron_audio
        )
        logger.info("WebSocket server started for Electron app")
        
        # Keep running
        while ws_server_instance.is_running:
            await asyncio.sleep(1)
            
    except ImportError:
        logger.warning("WebSocket server not available (websockets not installed)")
    except Exception as e:
        logger.error(f"WebSocket server error: {e}")


if __name__ == "__main__":
    import threading
    
    # Start WebSocket server in background thread
    def run_websocket_server():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(start_websocket_server())
        except Exception as e:
            logger.error(f"WebSocket server thread error: {e}")
    
    ws_thread = threading.Thread(target=run_websocket_server, daemon=True)
    ws_thread.start()
    logger.info("WebSocket server thread started")
    
    # Run the agent using LiveKit CLI
    cli.run_app(server)
