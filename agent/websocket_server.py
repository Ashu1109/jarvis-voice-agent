"""
Jarvis Voice Agent - WebSocket Server for Electron App

Provides WebSocket interface for local Electron app communication.
"""

import asyncio
import json
import logging
from typing import Optional, Callable, Any

try:
    import websockets
    from websockets.server import WebSocketServerProtocol
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False

logger = logging.getLogger("jarvis.websocket")


class ElectronWebSocketServer:
    """
    WebSocket server for communication with Electron desktop app.
    
    Handles:
    - Receiving text commands from the Electron app
    - Receiving audio data for STT processing
    - Sending responses back to the app
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8765,
        on_command: Optional[Callable[[str], Any]] = None,
        on_audio: Optional[Callable[[bytes], Any]] = None
    ):
        self.host = host
        self.port = port
        self.on_command = on_command
        self.on_audio = on_audio
        self.clients: set[WebSocketServerProtocol] = set()
        self.server = None
        self._running = False
    
    async def start(self):
        """Start the WebSocket server."""
        if not WEBSOCKETS_AVAILABLE:
            logger.error("websockets library not installed. Run: pip install websockets")
            return
        
        self.server = await websockets.serve(
            self._handle_client,
            self.host,
            self.port
        )
        self._running = True
        logger.info(f"WebSocket server started on ws://{self.host}:{self.port}")
    
    async def stop(self):
        """Stop the WebSocket server."""
        self._running = False
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            logger.info("WebSocket server stopped")
    
    async def _handle_client(self, websocket: WebSocketServerProtocol, path: str = ""):
        """Handle a connected client."""
        self.clients.add(websocket)
        client_id = id(websocket)
        logger.info(f"Client connected: {client_id}")
        
        try:
            # Send welcome message
            await websocket.send(json.dumps({
                "type": "status",
                "status": "connected",
                "message": "Connected to Jarvis Voice Agent"
            }))
            
            async for message in websocket:
                await self._process_message(websocket, message)
                
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"Client disconnected: {client_id}")
        except Exception as e:
            logger.error(f"Error handling client {client_id}: {e}")
        finally:
            self.clients.discard(websocket)
    
    async def _process_message(self, websocket: WebSocketServerProtocol, message):
        """Process an incoming message."""
        try:
            if isinstance(message, bytes):
                # Audio data
                if self.on_audio:
                    result = await self._call_handler(self.on_audio, message)
                    if result:
                        await self.send_response(websocket, result)
            else:
                # Text/JSON message
                data = json.loads(message)
                msg_type = data.get("type", "unknown")
                
                if msg_type == "command":
                    # Text command
                    command = data.get("text", "")
                    if command and self.on_command:
                        result = await self._call_handler(self.on_command, command)
                        if result:
                            await self.send_response(websocket, result)
                            
                elif msg_type == "ping":
                    # Health check
                    await websocket.send(json.dumps({"type": "pong"}))
                    
                else:
                    logger.warning(f"Unknown message type: {msg_type}")
                    
        except json.JSONDecodeError:
            logger.error("Failed to parse JSON message")
            await self.send_error(websocket, "Invalid JSON")
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            await self.send_error(websocket, str(e))
    
    async def _call_handler(self, handler: Callable, *args) -> Optional[str]:
        """Call a handler function (sync or async)."""
        try:
            if asyncio.iscoroutinefunction(handler):
                return await handler(*args)
            else:
                return handler(*args)
        except Exception as e:
            logger.error(f"Handler error: {e}")
            return None
    
    async def send_response(self, websocket: WebSocketServerProtocol, text: str):
        """Send a response to a specific client."""
        try:
            await websocket.send(json.dumps({
                "type": "response",
                "text": text
            }))
        except Exception as e:
            logger.error(f"Failed to send response: {e}")
    
    async def send_transcript(self, websocket: WebSocketServerProtocol, text: str):
        """Send a transcript update to a specific client."""
        try:
            await websocket.send(json.dumps({
                "type": "transcript",
                "text": text
            }))
        except Exception as e:
            logger.error(f"Failed to send transcript: {e}")
    
    async def send_error(self, websocket: WebSocketServerProtocol, error: str):
        """Send an error to a specific client."""
        try:
            await websocket.send(json.dumps({
                "type": "error",
                "error": error
            }))
        except Exception as e:
            logger.error(f"Failed to send error: {e}")
    
    async def broadcast(self, message: dict):
        """Broadcast a message to all connected clients."""
        if not self.clients:
            return
        
        message_json = json.dumps(message)
        await asyncio.gather(
            *[client.send(message_json) for client in self.clients],
            return_exceptions=True
        )
    
    async def broadcast_response(self, text: str):
        """Broadcast a response to all clients."""
        await self.broadcast({"type": "response", "text": text})
    
    @property
    def client_count(self) -> int:
        """Get the number of connected clients."""
        return len(self.clients)
    
    @property
    def is_running(self) -> bool:
        """Check if the server is running."""
        return self._running


# Convenience function to create and start the server
async def create_websocket_server(
    host: str = "localhost",
    port: int = 8765,
    on_command: Optional[Callable[[str], Any]] = None,
    on_audio: Optional[Callable[[bytes], Any]] = None
) -> ElectronWebSocketServer:
    """Create and start a WebSocket server."""
    server = ElectronWebSocketServer(host, port, on_command, on_audio)
    await server.start()
    return server
