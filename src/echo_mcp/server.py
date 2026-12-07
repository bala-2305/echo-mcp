"""MCP server instance compatibility layer for mcp v1 and v2."""

try:
    from mcp.server.mcpserver import Image as MCPImage
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - fallback for mcp < 2.0
    from mcp.server.fastmcp import FastMCP as MCPServer
    from mcp.server.fastmcp import Image as MCPImage

mcp_server = MCPServer("EchoMCP")

__all__ = ["MCPImage", "MCPServer", "mcp_server"]
