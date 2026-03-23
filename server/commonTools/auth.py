"""
API Key 认证中间件
"""
from typing import List, Optional
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config import settings


def get_api_keys() -> List[str]:
    """
    获取有效的 API Keys 列表
    
    Returns:
        API Keys 列表
    """
    if not settings.AGENTSKILL_SERVER_KEY:
        return []
    
    # 从配置中获取 API Keys（逗号分隔）
    keys = [key.strip() for key in settings.AGENTSKILL_SERVER_KEY.split(",") if key.strip()]
    return keys


class APIKeyMiddleware(BaseHTTPMiddleware):
    """
    API Key 认证中间件
    验证请求头中的 API Key
    """
    
    # 不需要认证的路径列表
    WHITELIST_PATHS = [
        "/",
        "/health",
        "/docs",
        "/redoc",
        "/openapi.json",
    ]
    
    def __init__(self, app, api_keys: Optional[List[str]] = None):
        """
        初始化中间件
        
        Args:
            app: FastAPI 应用实例
            api_keys: 有效的 API Keys 列表，如果为 None 则从配置读取
        """
        super().__init__(app)
        self.api_keys = api_keys if api_keys is not None else get_api_keys()
        self.enabled = len(self.api_keys) > 0
    
    async def dispatch(self, request: Request, call_next):
        """
        处理请求
        
        Args:
            request: 请求对象
            call_next: 下一个中间件或路由处理器
        """
        # 如果未启用认证，直接放行
        if not self.enabled:
            return await call_next(request)
        
        # 检查是否在白名单中
        if request.url.path in self.WHITELIST_PATHS:
            return await call_next(request)
        
        # 检查是否以白名单路径开头（用于 /docs、/redoc 的静态资源）
        for whitelist_path in self.WHITELIST_PATHS:
            if request.url.path.startswith(whitelist_path):
                return await call_next(request)
        
        # 获取 API Key
        api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization")
        
        # 如果使用 Authorization 头，去掉 Bearer 前缀
        if api_key and api_key.startswith("Bearer "):
            api_key = api_key[7:]
        
        # 验证 API Key
        if not api_key:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "success": False,
                    "error": "缺少 API Key",
                    "message": "请在请求头中提供 X-API-Key 或 Authorization"
                }
            )
        
        if api_key not in self.api_keys:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "success": False,
                    "error": "无效的 API Key",
                    "message": "提供的 API Key 无效或已过期"
                }
            )
        
        # 验证通过，继续处理请求
        return await call_next(request)
