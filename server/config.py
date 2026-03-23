"""
配置文件
"""
import os
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """应用配置"""
    
    # API 配置
    API_HOST: str = Field(default="localhost", description="API 服务主机")
    API_PORT: int = Field(default=8999, description="API 服务端口")
    API_TITLE: str = Field(default="AgentSkills Server", description="API 标题")
    API_VERSION: str = Field(default="1.0.0", description="API 版本")
    
    # API 认证配置
    AGENTSKILL_SERVER_KEY: str = Field(
        default="",
        description="AgentSkills 服务访问密钥，多个密钥用逗号分隔，留空则不启用认证"
    )
    
    # 数据库配置
    POSTGRES_USER: str = Field(default="admin", description="PostgreSQL 用户名")
    POSTGRES_PASSWORD: str = Field(default="admin123456", description="PostgreSQL 密码")
    POSTGRES_DB: str = Field(default="agentskills", description="PostgreSQL 数据库名")
    POSTGRES_HOST: str = Field(default="localhost", description="PostgreSQL 主机")
    POSTGRES_PORT: int = Field(default=5432, description="PostgreSQL 端口")
    
    # LLM 配置 - DeepSeek
    DEEPSEEK_API_KEY: Optional[str] = Field(default=None, description="DeepSeek API Key")
    DEEPSEEK_BASE_URL: str = Field(
        default="https://api.deepseek.com",
        description="DeepSeek API Base URL"
    )
    DEEPSEEK_MODEL: str = Field(
        default="deepseek-chat",
        description="DeepSeek 模型名称 (deepseek-chat 或 deepseek-coder)"
    )
    LLM_TEMPERATURE: float = Field(default=0.7, description="LLM 温度参数")
    
    # MCP Server 配置
    MCP_SERVER_HOST: str = Field(default="0.0.0.0", description="MCP Server 主机")
    MCP_SERVER_PORT: int = Field(default=9000, description="MCP Server 端口")
    
    # 日志配置
    LOG_LEVEL: str = Field(default="INFO", description="日志级别")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


# 创建全局配置实例
settings = Settings()


# 异步数据库 URL (用于 asyncpg)
DATABASE_URL = (
    f"postgresql+asyncpg://{settings.POSTGRES_USER}:"
    f"{settings.POSTGRES_PASSWORD}@{settings.POSTGRES_HOST}:"
    f"{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}"
)

# 同步数据库 URL (用于某些同步操作)
DATABASE_URL_SYNC = (
    f"postgresql://{settings.POSTGRES_USER}:"
    f"{settings.POSTGRES_PASSWORD}@{settings.POSTGRES_HOST}:"
    f"{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}"
)
