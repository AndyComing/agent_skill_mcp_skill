"""
MCP Client 管理器
统一管理所有外部 MCP Server 的连接
"""
import os
import json
from typing import Dict, Any, List, Optional
from pathlib import Path

from .http_sse_mcp_client import HttpSSEMCPClient
from .stdio_mcp_client import StdioMCPClient
from commonTools.logger import logger


class MCPClientManager:
    """
    MCP Client 管理器
    负责加载、管理和调度所有外部 MCP Server 连接
    """
    
    def __init__(self, config_file: Optional[str] = None):
        """
        初始化 MCP Client 管理器
        
        Args:
            config_file: MCP 配置文件路径，默认为 server/mcp_servers.json
        """
        self.clients: Dict[str, Any] = {}  # 可以是 HttpSSEMCPClient 或 StdioMCPClient
        self.config_file = config_file or os.path.join(
            os.path.dirname(__file__), "..", "mcp_servers.json"
        )
        self._initialized = False
    
    async def initialize(self):
        """
        初始化 MCP Client Manager
        加载配置并连接到所有外部 MCP Server
        """
        if self._initialized:
            logger.warning("MCP Client Manager already initialized")
            return
        
        try:
            # 加载配置
            config = self._load_config()
            
            if not config or "mcpServers" not in config:
                logger.info("No MCP servers configured, skipping MCP client initialization")
                self._initialized = True
                return
            
            # 连接到所有 MCP Server
            await self.load_servers(config)
            
            self._initialized = True
            logger.info(
                f"MCP Client Manager initialized successfully with "
                f"{len(self.clients)} external MCP servers"
            )
        
        except Exception as e:
            logger.error(f"Failed to initialize MCP Client Manager: {str(e)}", exc_info=True)
            # 不抛出异常，允许应用继续运行
    
    def _load_config(self) -> Optional[Dict[str, Any]]:
        """
        从文件加载 MCP 配置
        
        Returns:
            配置字典，如果文件不存在返回 None
        """
        config_path = Path(self.config_file)
        
        if not config_path.exists():
            logger.info(f"MCP config file not found: {self.config_file}")
            return None
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                logger.info(f"Loaded MCP config from {self.config_file}")
                return config
        
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in MCP config file: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Error reading MCP config file: {str(e)}", exc_info=True)
            return None
    
    async def load_servers(self, config: Dict[str, Any]):
        """
        加载并连接所有 MCP Server
        
        Args:
            config: MCP 配置字典，格式：
                {
                    "mcpServers": {
                        "amap-maps": {
                            "url": "https://mcp.example.com",
                            "required": false,  # 可选，默认为 false
                            "auth": {...},
                            "timeout": 30,
                            "retry": 3
                        }
                    }
                }
        """
        mcp_servers = config.get("mcpServers", {})
        connected_count = 0
        failed_count = 0
        
        for server_name, server_config in mcp_servers.items():
            # 检查是否为必需服务（默认为非必需）
            is_required = server_config.get("required", False)
            
            try:
                logger.info(f"Loading MCP Server: {server_name}")
                
                # 根据配置选择客户端类型
                # 如果有 command 和 args，使用 stdio 方式
                # 如果有 url，使用 HTTP/SSE 方式
                if "command" in server_config and "args" in server_config:
                    # stdio 方式
                    logger.info(f"Using stdio mode for MCP Server '{server_name}'")
                    client = StdioMCPClient(server_name, server_config)
                elif "url" in server_config:
                    # HTTP/SSE 方式
                    logger.info(f"Using HTTP/SSE mode for MCP Server '{server_name}'")
                    client = HttpSSEMCPClient(server_name, server_config)
                else:
                    logger.warning(
                        f"MCP Server '{server_name}' missing 'command'/'args' or 'url' configuration"
                    )
                    failed_count += 1
                    continue
                
                # 连接到 MCP Server（现在返回 bool 而不是抛出异常）
                connected = await client.connect()
                
                if connected:
                    # 保存到客户端列表
                    self.clients[server_name] = client
                    connected_count += 1
                    logger.info(
                        f"Successfully loaded MCP Server '{server_name}' with "
                        f"{len(client.get_tools())} tools"
                    )
                else:
                    failed_count += 1
                    if is_required:
                        # 必需服务连接失败，记录错误
                        logger.error(
                            f"Failed to load required MCP Server '{server_name}'. "
                            "This may affect service functionality."
                        )
                    else:
                        # 可选服务连接失败，记录信息（不是错误）
                        logger.info(
                            f"Optional MCP Server '{server_name}' is not available, "
                            "skipping (service will continue without it)"
                        )
            
            except Exception as e:
                # 处理意外的异常
                failed_count += 1
                if is_required:
                    logger.error(
                        f"Failed to load required MCP Server '{server_name}': {str(e)}",
                        exc_info=True
                    )
                else:
                    logger.warning(
                        f"Error loading optional MCP Server '{server_name}': {str(e)}"
                    )
                # 继续加载其他服务器
        
        # 输出连接摘要
        total_servers = len(mcp_servers)
        if total_servers > 0:
            logger.info(
                f"MCP Server loading complete: {connected_count} connected, "
                f"{failed_count} failed (out of {total_servers} total)"
            )
    
    async def close(self):
        """关闭所有 MCP Client 连接"""
        for server_name, client in self.clients.items():
            try:
                # 两种客户端都有 disconnect 方法
                if hasattr(client, 'disconnect'):
                    await client.disconnect()
            except Exception as e:
                logger.error(
                    f"Error closing MCP Client '{server_name}': {str(e)}",
                    exc_info=True
                )
        
        self.clients.clear()
        self._initialized = False
        logger.info("All MCP clients closed")
    
    def get_client(self, server_name: str):
        """
        获取指定的 MCP Client
        
        Args:
            server_name: MCP Server 名称
            
        Returns:
            MCP Client 实例（HttpSSEMCPClient 或 StdioMCPClient），如果不存在返回 None
        """
        return self.clients.get(server_name)
    
    def list_servers(self) -> List[str]:
        """
        获取所有已连接的 MCP Server 名称列表
        
        Returns:
            服务器名称列表
        """
        return list(self.clients.keys())
    
    def get_all_tools(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        获取所有外部 MCP Server 提供的工具
        
        Returns:
            工具字典，格式：{"server_name": [tools...]}
        """
        all_tools = {}
        for server_name, client in self.clients.items():
            all_tools[server_name] = client.get_tools()
        return all_tools
    
    def get_all_tools_flat(self) -> List[Dict[str, Any]]:
        """
        获取所有外部工具的扁平列表（每个工具带 server_name）
        
        Returns:
            工具列表，格式：[{"server": "xxx", "name": "tool1", ...}, ...]
        """
        flat_tools = []
        for server_name, client in self.clients.items():
            for tool in client.get_tools():
                flat_tools.append({
                    "server": server_name,
                    **tool
                })
        return flat_tools
    
    async def call_tool(
        self,
        server_name: str,
        tool_name: str,
        arguments: Dict[str, Any]
    ) -> Any:
        """
        调用指定 MCP Server 的工具
        
        Args:
            server_name: MCP Server 名称
            tool_name: 工具名称
            arguments: 工具参数
            
        Returns:
            工具执行结果
        """
        client = self.get_client(server_name)
        if not client:
            raise ValueError(f"MCP Server '{server_name}' not found or not connected")
        
        return await client.call_tool(tool_name, arguments)
    
    def get_tools_description(self) -> str:
        """
        获取所有外部工具的描述信息（用于 AI 分析）
        
        Returns:
            格式化的工具描述字符串
        """
        descriptions = []
        
        for server_name, client in self.clients.items():
            tools = client.get_tools()
            if not tools:
                continue
            
            server_desc = f"外部 MCP 服务: {server_name}\n"
            for tool in tools:
                tool_desc = (
                    f"  工具名称: {tool['name']}\n"
                    f"  描述: {tool.get('description', 'N/A')}\n"
                    f"  参数: {json.dumps(tool.get('parameters', {}), ensure_ascii=False)}\n"
                )
                server_desc += tool_desc
            
            descriptions.append(server_desc)
        
        return "\n---\n".join(descriptions) if descriptions else ""
    
    def get_all_stats(self) -> Dict[str, Any]:
        """
        获取所有 MCP Client 的统计信息
        
        Returns:
            统计信息字典
        """
        stats = {
            "total_servers": len(self.clients),
            "connected_servers": sum(1 for c in self.clients.values() if c.is_connected()),
            "total_tools": sum(len(c.get_tools()) for c in self.clients.values()),
            "servers": {}
        }
        
        for server_name, client in self.clients.items():
            stats["servers"][server_name] = client.get_stats()
        
        return stats
    
    async def health_check_all(self) -> Dict[str, bool]:
        """
        对所有 MCP Server 执行健康检查
        
        Returns:
            服务器名称到健康状态的映射
        """
        results = {}
        for server_name, client in self.clients.items():
            results[server_name] = await client.ping()
        return results
    
    def __repr__(self) -> str:
        total_tools = sum(len(client.get_tools()) for client in self.clients.values())
        connected = sum(1 for c in self.clients.values() if c.is_connected())
        return (
            f"<MCPClientManager "
            f"({connected}/{len(self.clients)} servers connected, {total_tools} total tools)>"
        )


# 全局 MCP Client Manager 实例
_mcp_client_manager: Optional[MCPClientManager] = None


def get_mcp_client_manager() -> MCPClientManager:
    """
    获取 MCP Client Manager 实例（单例模式）
    
    Returns:
        MCPClientManager 实例
    """
    global _mcp_client_manager
    if _mcp_client_manager is None:
        _mcp_client_manager = MCPClientManager()
    return _mcp_client_manager
