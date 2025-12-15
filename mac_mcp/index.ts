import {
  McpServer,
  ResourceTemplate,
} from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { ExecuteCommandOnTerminal } from "./ExecuteCommandOnTerminal.ts";

// Create an MCP server
const server = new McpServer({
  name: "Demo",
  version: "1.0.0",
});

server.tool(
  "ExecuteCommandOnTerminal",
  { command: z.string() },
  async ({ command }) => {
    const data = await ExecuteCommandOnTerminal(command);
    return { content: [{ type: "text", text: String(data) }] };
  }
);

// Start receiving messages on stdin and sending messages on stdout
const transport = new StdioServerTransport();
await server.connect(transport);
