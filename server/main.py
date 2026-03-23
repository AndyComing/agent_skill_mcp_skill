"""
AgentSkills Server 主入口文件
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from config import settings
# from dbmanager import init_db, close_db  # 暂时不用数据库，先注释掉
from api import skill_router, agent_router
from commonTools.auth import APIKeyMiddleware, get_api_keys
from commonTools.logger import logger
from commonTools.response import ResponseFormat

# 导入 Tool 以确保它们被注册
from mcpTool import ToolRegistry
from mcpTool import loader_tools  # loader_tools 会自动加载所有 Tool
# 导入 MCP 模块
from mcp import get_mcp_client_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    """
    # 启动时执行
    logger.info("正在启动 AgentSkills Server...")
    
    # 初始化数据库 -- 暂时用不到， 之后需要用到数据库时再启用
    # try:
    #     await init_db()
    #     logger.info("数据库初始化成功")
    # except Exception as e:
    #     logger.error(f"数据库初始化失败: {str(e)}", exc_info=True)
        # 如果数据库连接失败，记录错误但不阻止应用启动
        # 因为某些功能可能不需要数据库
    
    # 检查 Tool 注册情况
    tools = ToolRegistry.list_skills()
    logger.info(f"已注册 {len(tools)} 个内部 Tool: {', '.join(tools.keys())}")
    
    # 初始化 MCP Client Manager（连接外部 MCP 服务）
    mcp_client_manager = get_mcp_client_manager()
    await mcp_client_manager.initialize()
    
    external_servers = mcp_client_manager.list_servers()
    if external_servers:
        logger.info(f"已连接 {len(external_servers)} 个外部 MCP Server: {', '.join(external_servers)}")
        # 统计外部工具数量
        total_external_tools = sum(
            len(client.get_tools()) 
            for client in mcp_client_manager.clients.values()
        )
        logger.info(f"外部 MCP 工具总数: {total_external_tools}")
    else:
        logger.info("未配置外部 MCP 服务")
    
    # 检查 API Key 认证状态
    api_keys = get_api_keys()
    if api_keys:
        logger.info(f"API Key 认证已启用，共 {len(api_keys)} 个有效密钥")
    else:
        logger.warning("⚠️  API Key 认证未启用，所有接口均可自由访问")
    
    yield
    
    # 关闭时执行
    logger.info("正在关闭 AgentSkills Server...")
    # 关闭所有 MCP Client 连接
    await mcp_client_manager.close()
    # await close_db()  # 暂时不用数据库，先注释掉
    logger.info("AgentSkills Server 已关闭")


# 创建 FastAPI 应用
app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    description="AgentSkills Server - 一个基于 FastAPI + Langchain + MCP 的工具 Skill 管理服务",
    lifespan=lifespan
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该设置具体的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 配置 API Key 认证中间件
app.add_middleware(APIKeyMiddleware)

# 注册路由
app.include_router(agent_router)
app.include_router(skill_router)

# 设置 Tool 路由（需要在 Tool 注册后调用）
from api.mcp_tool_api import setup_skill_routes
setup_skill_routes()


@app.get("/health", tags=["Health"])
async def health():
    """
    健康检查
    """
    return ResponseFormat.success(
        data={
            "status": "healthy",
            "version": settings.API_VERSION
        },
        message="服务运行正常",
        code="200"
    )


if __name__ == "__main__":
    # 启动服务
    uvicorn.run(
        "main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=True,  # 开发模式，自动重载
        log_level=settings.LOG_LEVEL.lower()
    )
