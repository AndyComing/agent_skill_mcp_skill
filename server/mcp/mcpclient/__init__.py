"""
MCP Client 模块
用于连接外部 MCP Server（如高德地图、GitHub 等）
支持两种连接方式：
- HTTP/SSE 方式：通过 URL 连接（HttpSSEMCPClient）
- stdio 方式：通过 command/args 启动进程（StdioMCPClient）
"""
from .http_sse_mcp_client import HttpSSEMCPClient
from .stdio_mcp_client import StdioMCPClient
from .mcp_client_manager import MCPClientManager, get_mcp_client_manager

__all__ = [
    "HttpSSEMCPClient",
    "StdioMCPClient",
    "MCPClientManager",
    "get_mcp_client_manager"
]
