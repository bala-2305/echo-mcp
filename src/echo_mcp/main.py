"""Echo MCP Server entry point."""

from echo_mcp.server import mcp_server
from echo_mcp.tools import browser, filesystem, gui, system, vision  # noqa: F401


def main() -> None:
    """Main entry point for the Echo MCP server."""
    mcp_server.run()


if __name__ == "__main__":
    main()
