"""
MCP Client 实现 (HTTP/SSE 版本)
用于连接单个外部 MCP Server
企业级实现：支持分布式部署、负载均衡、高可用
"""
import asyncio
import json
from typing import Dict, Any, List, Optional
import httpx
from datetime import datetime

from commonTools.logger import logger


class HttpSSEMCPClient:
    """
    MCP Client 类 (HTTP/SSE 企业级版本)
    用于通过 HTTP/HTTPS 连接外部 MCP Server 并调用其提供的工具
    
    特性：
    - 支持 HTTPS 加密传输
    - 支持多种认证方式（Bearer Token, API Key, Basic Auth）
    - 自动重试和超时控制
    - 连接池管理
    - 健康检查
    """
    
    def __init__(self, server_name: str, config: Dict[str, Any]):
        """
        初始化 MCP Client
        
        Args:
            server_name: MCP Server 名称
            config: MCP Server 配置，格式：
                {
                    "url": "https://mcp.example.com",  # MCP Server 地址
                    "required": false,  # 是否为必需服务（默认 false）
                    "auth": {  # 认证配置（可选）
                        "type": "bearer",  # bearer, apikey, basic, none
                        "token": "xxx",  # bearer 类型使用
                        "key": "xxx",  # apikey 类型使用
                        "header": "X-API-Key",  # apikey 的 header 名称
                        "param": "key"  # apikey 在 query 中的参数名
                    },
                    "timeout": 30,  # 请求超时（秒）
                    "retry": 3,  # 重试次数
                    "api_key_in_query": false,  # API key 是否在 query 参数中传递（默认 false，在 header 中）
                    "endpoints": {  # 自定义端点路径（可选）
                        "health": "/health",
                        "tools": "/tools",
                        "invoke": "/tools/{tool_name}/invoke"
                    }
                }
        """
        self.server_name = server_name
        self.config = config
        self.base_url = config.get("url", "").rstrip("/")
        self.tools: List[Dict[str, Any]] = []
        self._connected = False
        
        # 认证配置
        self.auth_config = config.get("auth", {})
        self.auth_type = self.auth_config.get("type", "none")
        
        # 端点路径配置（支持自定义）
        self.endpoints = {
            "health": config.get("endpoints", {}).get("health", "/health"),
            "tools": config.get("endpoints", {}).get("tools", "/tools"),
            "invoke": config.get("endpoints", {}).get("invoke", "/tools/{tool_name}/invoke")
        }
        
        # API key 传递方式（header 或 query）
        self.api_key_in_query = config.get("api_key_in_query", False)
        
        # 超时和重试配置
        self.timeout = config.get("timeout", 30)
        self.retry_count = config.get("retry", 3)
        
        # 创建 HTTP 客户端
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
            follow_redirects=True
        )
        
        # 连接统计
        self._last_connected_time: Optional[datetime] = None
        self._total_requests = 0
        self._failed_requests = 0
    
    def _get_auth_headers(self) -> Dict[str, str]:
        """
        获取认证请求头
        
        Returns:
            认证请求头字典
        """
        headers = {
            "Content-Type": "application/json",
            "User-Agent": f"AgentSkills-MCP-Client/1.0 ({self.server_name})"
        }
        
        if self.auth_type == "bearer":
            token = self.auth_config.get("token")
            if token:
                headers["Authorization"] = f"Bearer {token}"
        
        elif self.auth_type == "apikey":
            # 如果配置为在 query 中传递，不在 header 中添加
            if not self.api_key_in_query:
                key = self.auth_config.get("key")
                header_name = self.auth_config.get("header", "X-API-Key")
                if key:
                    headers[header_name] = key
        
        elif self.auth_type == "basic":
            username = self.auth_config.get("username")
            password = self.auth_config.get("password")
            if username and password:
                import base64
                credentials = base64.b64encode(f"{username}:{password}".encode()).decode()
                headers["Authorization"] = f"Basic {credentials}"
        
        return headers
    
    def _get_auth_params(self) -> Dict[str, str]:
        """
        获取认证查询参数（用于 API key 在 query 中传递的情况）
        
        Returns:
            查询参数字典
        """
        params = {}
        if self.auth_type == "apikey" and self.api_key_in_query:
            key = self.auth_config.get("key")
            param_name = self.auth_config.get("param", "key")
            if key:
                params[param_name] = key
        return params
    
    async def connect(self) -> bool:
        """
        连接到外部 MCP Server (HTTP 版本)
        执行健康检查并获取工具列表
        
        Returns:
            True 如果连接成功，False 如果连接失败
        """
        if self._connected:
            logger.warning(f"HTTP/SSE MCP Client '{self.server_name}' already connected")
            return True
        
        try:
            logger.info(f"Connecting to HTTP/SSE MCP Server '{self.server_name}' at {self.base_url}")
            
            # 1. 健康检查（可选，失败不影响连接）
            health_path = self.endpoints["health"]
            health_url = f"{self.base_url}{health_path}"
            try:
                auth_params = self._get_auth_params()
                response = await self.client.get(
                    health_url,
                    headers=self._get_auth_headers(),
                    params=auth_params,
                    timeout=5.0
                )
                response.raise_for_status()
                logger.debug(f"Health check passed for '{self.server_name}'")
            except httpx.HTTPStatusError as e:
                logger.debug(
                    f"Health check failed for '{self.server_name}' (status {e.response.status_code}), "
                    "continuing anyway..."
                )
            except Exception:
                # 健康检查失败不影响连接，静默处理
                pass
            
            # 2. 获取工具列表
            tools_path = self.endpoints["tools"]
            tools_url = f"{self.base_url}{tools_path}"
            auth_params = self._get_auth_params()
            response = await self._request_with_retry(
                "GET",
                tools_url,
                headers=self._get_auth_headers(),
                params=auth_params
            )
            
            # 解析工具列表
            data = response.json()
            
            # 支持多种响应格式
            if isinstance(data, dict):
                if "tools" in data:
                    tools_data = data["tools"]
                elif "data" in data and isinstance(data["data"], dict) and "tools" in data["data"]:
                    tools_data = data["data"]["tools"]
                else:
                    tools_data = []
            elif isinstance(data, list):
                tools_data = data
            else:
                tools_data = []
            
            # 标准化工具格式
            self.tools = []
            for tool in tools_data:
                if isinstance(tool, dict):
                    self.tools.append({
                        "name": tool.get("name", ""),
                        "description": tool.get("description", ""),
                        "parameters": tool.get("parameters", tool.get("inputSchema", {}))
                    })
            
            self._connected = True
            self._last_connected_time = datetime.now()
            
            logger.info(
                f"Successfully connected to MCP Server '{self.server_name}', "
                f"found {len(self.tools)} tools"
            )
            return True
        
        except httpx.HTTPStatusError as e:
            # 4xx/5xx 错误，记录简要信息
            error_msg = f"HTTP {e.response.status_code}: {e.response.url}"
            logger.warning(
                f"Failed to connect to MCP Server '{self.server_name}': {error_msg}"
            )
            self._connected = False
            return False
        
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            # 连接错误，记录简要信息
            logger.warning(
                f"Failed to connect to MCP Server '{self.server_name}': {type(e).__name__}"
            )
            self._connected = False
            return False
        
        except Exception as e:
            # 其他错误，记录简要信息
            logger.warning(
                f"Failed to connect to MCP Server '{self.server_name}': {type(e).__name__}: {str(e)}"
            )
            self._connected = False
            return False
    
    async def _request_with_retry(
        self, 
        method: str, 
        url: str, 
        **kwargs
    ) -> httpx.Response:
        """
        带重试的 HTTP 请求
        
        Args:
            method: HTTP 方法 (GET, POST, etc.)
            url: 请求 URL
            **kwargs: 其他请求参数
            
        Returns:
            HTTP 响应
        """
        last_error = None
        
        for attempt in range(self.retry_count):
            try:
                response = await self.client.request(method, url, **kwargs)
                response.raise_for_status()
                self._total_requests += 1
                return response
            
            except httpx.HTTPStatusError as e:
                last_error = e
                # 只在最后一次尝试时记录警告，避免日志过多
                if attempt == self.retry_count - 1:
                    logger.debug(
                        f"Request failed (attempt {attempt + 1}/{self.retry_count}): "
                        f"{method} {url} - Status {e.response.status_code}"
                    )
                
                # 对于 4xx 错误，不重试
                if 400 <= e.response.status_code < 500:
                    self._failed_requests += 1
                    raise
                
                # 对于 5xx 错误，等待后重试
                if attempt < self.retry_count - 1:
                    wait_time = 2 ** attempt  # 指数退避
                    await asyncio.sleep(wait_time)
            
            except (httpx.ConnectError, httpx.TimeoutException) as e:
                last_error = e
                # 只在最后一次尝试时记录警告
                if attempt == self.retry_count - 1:
                    logger.debug(
                        f"Connection error (attempt {attempt + 1}/{self.retry_count}): {type(e).__name__}"
                    )
                
                if attempt < self.retry_count - 1:
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
        
        self._failed_requests += 1
        raise last_error if last_error else Exception("Request failed after all retries")
    
    async def disconnect(self):
        """
        断开与 MCP Server 的连接
        关闭 HTTP 客户端并释放资源
        """
        if self.client:
            try:
                await self.client.aclose()
                self._connected = False
                
                logger.info(
                    f"Disconnected from MCP Server '{self.server_name}' "
                    f"(Total requests: {self._total_requests}, "
                    f"Failed: {self._failed_requests})"
                )
            except Exception as e:
                logger.error(
                    f"Error disconnecting from MCP Server '{self.server_name}': {str(e)}",
                    exc_info=True
                )
    
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self._connected
    
    def get_tools(self) -> List[Dict[str, Any]]:
        """
        获取 MCP Server 提供的工具列表
        
        Returns:
            工具列表，格式：[{"name": "tool1", "description": "...", "parameters": {...}}, ...]
        """
        return self.tools
    
    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """
        调用 MCP Server 的工具 (HTTP 版本)
        
        Args:
            tool_name: 工具名称
            arguments: 工具参数
            
        Returns:
            工具执行结果
        """
        if not self._connected:
            raise RuntimeError(
                f"HTTP/SSE MCP Client '{self.server_name}' is not connected. "
                "Please call connect() first."
            )
        
        try:
            logger.info(
                f"Calling tool '{tool_name}' on MCP Server '{self.server_name}' "
                f"with arguments: {arguments}"
            )
            
            # 构建请求 URL
            invoke_path = self.endpoints["invoke"].format(tool_name=tool_name)
            tool_url = f"{self.base_url}{invoke_path}"
            
            # 构建请求体
            payload = {
                "arguments": arguments,
                "tool": tool_name  # 有些实现可能需要
            }
            
            # 发送 POST 请求
            auth_params = self._get_auth_params()
            response = await self._request_with_retry(
                "POST",
                tool_url,
                headers=self._get_auth_headers(),
                params=auth_params,
                json=payload
            )
            
            # 解析响应
            result = response.json()
            
            logger.info(
                f"Tool '{tool_name}' executed successfully "
                f"(status: {response.status_code})"
            )
            
            return result
        
        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP {e.response.status_code}: {e.response.text}"
            logger.error(
                f"HTTP error calling tool '{tool_name}' on MCP Server '{self.server_name}': {error_msg}",
                exc_info=True
            )
            raise RuntimeError(f"Tool call failed: {error_msg}")
        
        except Exception as e:
            logger.error(
                f"Error calling tool '{tool_name}' on MCP Server '{self.server_name}': {str(e)}",
                exc_info=True
            )
            raise
    
    def get_tool_info(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """
        获取指定工具的信息
        
        Args:
            tool_name: 工具名称
            
        Returns:
            工具信息，如果不存在返回 None
        """
        for tool in self.tools:
            if tool["name"] == tool_name:
                return tool
        return None
    
    def get_stats(self) -> Dict[str, Any]:
        """
        获取客户端统计信息
        
        Returns:
            统计信息字典
        """
        return {
            "server_name": self.server_name,
            "base_url": self.base_url,
            "connected": self._connected,
            "last_connected": self._last_connected_time.isoformat() if self._last_connected_time else None,
            "total_requests": self._total_requests,
            "failed_requests": self._failed_requests,
            "success_rate": (
                (self._total_requests - self._failed_requests) / self._total_requests * 100
                if self._total_requests > 0 else 0
            ),
            "tools_count": len(self.tools)
        }
    
    async def ping(self) -> bool:
        """
        Ping MCP Server 检查连接状态
        
        Returns:
            True if server is reachable, False otherwise
        """
        try:
            response = await self.client.get(
                f"{self.base_url}/health",
                headers=self._get_auth_headers(),
                timeout=5.0
            )
            return response.status_code == 200
        except Exception:
            return False
    
    def __repr__(self) -> str:
        status = "connected" if self._connected else "disconnected"
        success_rate = (
            (self._total_requests - self._failed_requests) / self._total_requests * 100
            if self._total_requests > 0 else 0
        )
        return (
            f"<HttpSSEMCPClient '{self.server_name}' "
            f"({status}, {len(self.tools)} tools, "
            f"{self._total_requests} reqs, {success_rate:.1f}% success)>"
        )
