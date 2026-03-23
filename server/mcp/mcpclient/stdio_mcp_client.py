"""
MCP Client 实现 (stdio 版本)
用于通过 stdio 连接外部 MCP Server（如 npm 包）
"""
import os
import asyncio
import json
import subprocess
from typing import Dict, Any, List, Optional
from datetime import datetime

from commonTools.logger import logger


class StdioMCPClient:
    """
    MCP Client 类 (stdio 版本)
    用于通过 stdio 连接外部 MCP Server（通过 command/args 启动）
    
    特性：
    - 支持通过命令行启动 MCP Server
    - 通过 stdin/stdout 进行 JSON-RPC 通信
    - 自动管理进程生命周期
    """
    
    def __init__(self, server_name: str, config: Dict[str, Any]):
        """
        初始化 Stdio MCP Client
        
        Args:
            server_name: MCP Server 名称
            config: MCP Server 配置，格式：
                {
                    "command": "npx",  # 命令
                    "args": ["-y", "@amap/amap-maps-mcp-server"],  # 参数
                    "env": {  # 环境变量（可选）
                        "AMAP_MAPS_API_KEY": "api_key"
                    },
                    "required": false  # 是否为必需服务
                }
        """
        self.server_name = server_name
        self.config = config
        self.command = config.get("command", "")
        self.args = config.get("args", [])
        self.env = config.get("env", {})
        self.tools: List[Dict[str, Any]] = []
        self._connected = False
        self._process: Optional[subprocess.Popen] = None
        self._request_id = 0
        self._pending_requests: Dict[int, asyncio.Future] = {}
        
        # 连接统计
        self._last_connected_time: Optional[datetime] = None
        self._total_requests = 0
        self._failed_requests = 0
    
    async def connect(self) -> bool:
        """
        连接到外部 MCP Server (stdio 版本)
        启动进程并初始化连接
        
        Returns:
            True 如果连接成功，False 如果连接失败
        """
        if self._connected:
            logger.warning(f"Stdio MCP Client '{self.server_name}' already connected")
            return True
        
        if not self.command:
            logger.warning(f"Stdio MCP Client '{self.server_name}' missing command")
            return False
        
        try:
            logger.info(f"Starting stdio MCP Server '{self.server_name}' with command: {self.command} {' '.join(self.args)}")
            
            # 准备环境变量
            env = os.environ.copy()
            env.update(self.env)
            
            # 启动进程（使用二进制模式，稍后手动编码/解码）
            self._process = subprocess.Popen(
                [self.command] + self.args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                bufsize=0
            )
            
            # 启动读取任务
            asyncio.create_task(self._read_stdout())
            asyncio.create_task(self._read_stderr())
            
            # 等待进程启动
            await asyncio.sleep(0.5)
            
            if self._process.poll() is not None:
                # 进程已退出
                error_output = self._process.stderr.read() if self._process.stderr else ""
                logger.warning(
                    f"Stdio MCP Server '{self.server_name}' exited immediately. "
                    f"Error: {error_output}"
                )
                self._connected = False
                return False
            
            # 初始化连接（发送 initialize 请求）
            try:
                await asyncio.wait_for(
                    self._initialize(),
                    timeout=10.0
                )
            except asyncio.TimeoutError:
                logger.warning(f"Initialize timeout for '{self.server_name}'")
                self._connected = False
                return False
            
            # 获取工具列表
            try:
                await self._list_tools()
            except Exception as e:
                logger.warning(f"Failed to list tools for '{self.server_name}': {str(e)}")
                # 即使获取工具列表失败，也认为连接成功
            
            self._connected = True
            self._last_connected_time = datetime.now()
            
            logger.info(
                f"Successfully connected to stdio MCP Server '{self.server_name}', "
                f"found {len(self.tools)} tools"
            )
            return True
        
        except Exception as e:
            logger.warning(
                f"Failed to connect to stdio MCP Server '{self.server_name}': {type(e).__name__}: {str(e)}"
            )
            self._connected = False
            if self._process:
                try:
                    self._process.terminate()
                    self._process.wait(timeout=5)
                except:
                    self._process.kill()
            return False
    
    async def _initialize(self):
        """发送 initialize 请求"""
        request = {
            "jsonrpc": "2.0",
            "id": self._get_next_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "AgentSkills",
                    "version": "1.0.0"
                }
            }
        }
        
        response = await self._send_request(request)
        if response and "result" in response:
            # 发送 initialized 通知
            notification = {
                "jsonrpc": "2.0",
                "method": "notifications/initialized"
            }
            await self._send_notification(notification)
            return True
        return False
    
    async def _list_tools(self):
        """获取工具列表"""
        request = {
            "jsonrpc": "2.0",
            "id": self._get_next_id(),
            "method": "tools/list",
            "params": {}
        }
        
        response = await self._send_request(request)
        if response and "result" in response:
            tools_data = response["result"].get("tools", [])
            self.tools = []
            for tool in tools_data:
                if isinstance(tool, dict):
                    self.tools.append({
                        "name": tool.get("name", ""),
                        "description": tool.get("description", ""),
                        "parameters": tool.get("inputSchema", {})
                    })
            return True
        return False
    
    async def _read_stdout(self):
        """读取 stdout"""
        if not self._process or not self._process.stdout:
            return
        
        buffer = ""
        try:
            # 使用异步读取
            while True:
                if self._process.poll() is not None:
                    break
                
                # 读取一行
                line_bytes = await asyncio.get_event_loop().run_in_executor(
                    None,
                    self._process.stdout.readline
                )
                if not line_bytes:
                    break
                
                line = line_bytes.decode('utf-8', errors='ignore').strip()
                if line:
                    try:
                        message = json.loads(line)
                        await self._handle_message(message)
                    except json.JSONDecodeError:
                        logger.debug(f"Failed to parse JSON from '{self.server_name}': {line}")
        
        except Exception as e:
            logger.error(f"Error reading stdout for '{self.server_name}': {str(e)}")
    
    async def _read_stderr(self):
        """读取 stderr"""
        if not self._process or not self._process.stderr:
            return
        
        try:
            while True:
                if self._process.poll() is not None:
                    break
                
                line_bytes = await asyncio.get_event_loop().run_in_executor(
                    None,
                    self._process.stderr.readline
                )
                if not line_bytes:
                    break
                
                line = line_bytes.decode('utf-8', errors='ignore').strip()
                if line:
                    logger.debug(f"Stdio MCP Server '{self.server_name}' stderr: {line}")
        
        except Exception as e:
            logger.debug(f"Error reading stderr for '{self.server_name}': {str(e)}")
    
    async def _handle_message(self, message: Dict[str, Any]):
        """处理收到的消息"""
        if "id" in message:
            # 响应消息
            request_id = message["id"]
            if request_id in self._pending_requests:
                future = self._pending_requests.pop(request_id)
                if not future.done():
                    future.set_result(message)
        # 通知消息可以在这里处理
    
    async def _send_request(self, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """发送请求并等待响应"""
        if not self._process or not self._process.stdin:
            return None
        
        request_id = request["id"]
        future = asyncio.Future()
        self._pending_requests[request_id] = future
        
        try:
            # 发送请求
            request_str = json.dumps(request, ensure_ascii=False) + "\n"
            request_bytes = request_str.encode('utf-8')
            await asyncio.get_event_loop().run_in_executor(
                None,
                self._process.stdin.write,
                request_bytes
            )
            await asyncio.get_event_loop().run_in_executor(
                None,
                self._process.stdin.flush
            )
            
            # 等待响应
            response = await asyncio.wait_for(future, timeout=30.0)
            self._total_requests += 1
            return response
        
        except asyncio.TimeoutError:
            self._pending_requests.pop(request_id, None)
            self._failed_requests += 1
            logger.warning(f"Request timeout for '{self.server_name}'")
            return None
        except Exception as e:
            self._pending_requests.pop(request_id, None)
            self._failed_requests += 1
            logger.error(f"Error sending request to '{self.server_name}': {str(e)}")
            return None
    
    async def _send_notification(self, notification: Dict[str, Any]):
        """发送通知（不需要响应）"""
        if not self._process or not self._process.stdin:
            return
        
        try:
            notification_str = json.dumps(notification, ensure_ascii=False) + "\n"
            notification_bytes = notification_str.encode('utf-8')
            await asyncio.get_event_loop().run_in_executor(
                None,
                self._process.stdin.write,
                notification_bytes
            )
            await asyncio.get_event_loop().run_in_executor(
                None,
                self._process.stdin.flush
            )
        except Exception as e:
            logger.error(f"Error sending notification to '{self.server_name}': {str(e)}")
    
    def _get_next_id(self) -> int:
        """获取下一个请求 ID"""
        self._request_id += 1
        return self._request_id
    
    async def disconnect(self):
        """断开连接并关闭进程"""
        if self._process:
            try:
                self._process.terminate()
                await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(
                        None,
                        self._process.wait
                    ),
                    timeout=5.0
                )
            except asyncio.TimeoutError:
                self._process.kill()
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    self._process.wait
                )
            except Exception as e:
                logger.error(f"Error disconnecting from '{self.server_name}': {str(e)}")
        
        self._connected = False
        logger.info(
            f"Disconnected from stdio MCP Server '{self.server_name}' "
            f"(Total requests: {self._total_requests}, Failed: {self._failed_requests})"
        )
    
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self._connected and self._process and self._process.poll() is None
    
    def get_tools(self) -> List[Dict[str, Any]]:
        """获取工具列表"""
        return self.tools
    
    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """调用工具"""
        if not self._connected:
            raise RuntimeError(
                f"Stdio MCP Client '{self.server_name}' is not connected. "
                "Please call connect() first."
            )
        
        try:
            logger.info(
                f"Calling tool '{tool_name}' on stdio MCP Server '{self.server_name}' "
                f"with arguments: {arguments}"
            )
            
            request = {
                "jsonrpc": "2.0",
                "id": self._get_next_id(),
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments
                }
            }
            
            response = await self._send_request(request)
            
            if response and "result" in response:
                result = response["result"]
                logger.info(f"Tool '{tool_name}' executed successfully")
                return result
            else:
                error = response.get("error", {}) if response else {}
                error_msg = error.get("message", "Unknown error")
                raise RuntimeError(f"Tool call failed: {error_msg}")
        
        except Exception as e:
            logger.error(
                f"Error calling tool '{tool_name}' on stdio MCP Server '{self.server_name}': {str(e)}",
                exc_info=True
            )
            raise
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "server_name": self.server_name,
            "command": self.command,
            "connected": self.is_connected(),
            "last_connected": self._last_connected_time.isoformat() if self._last_connected_time else None,
            "total_requests": self._total_requests,
            "failed_requests": self._failed_requests,
            "success_rate": (
                (self._total_requests - self._failed_requests) / self._total_requests * 100
                if self._total_requests > 0 else 0
            ),
            "tools_count": len(self.tools)
        }
