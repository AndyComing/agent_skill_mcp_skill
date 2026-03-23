"""
MCP Server 实现
用于管理调用和调度 Skill
"""
from typing import Any, Dict, List, Optional
import json
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from mcpTool.tool_registry import ToolRegistry
from commonTools.logger import logger


class MCPServer:
    """
    MCP Server 类
    用于管理 Skill 的调用和调度
    """
    
    def __init__(self):
        self.tool_registry = ToolRegistry()
        self.app = FastAPI(title="MCP Server", version="1.0.0")
        self._setup_routes()
    
    def _setup_routes(self):
        """设置路由"""
        
        @self.app.get("/")
        async def root():
            return {"message": "MCP Server is running", "version": "1.0.0"}
        
        @self.app.get("/tools")
        async def list_tools():
            """列出所有可用的工具（Tool）"""
            tools_dict = self.tool_registry.list_skills()
            tools = []
            for skill_name, skill in tools_dict.items():
                tools.append({
                    "name": skill.name,
                    "description": skill.description,
                    "parameters": skill.parameters
                })
            return {"tools": tools}
        
        @self.app.post("/tools/{tool_name}/invoke")
        async def invoke_tool(tool_name: str, request: Dict[str, Any]):
            """调用指定的工具（Tool）"""
            skill = self.tool_registry.get_skill(tool_name)
            if not skill:
                raise HTTPException(
                    status_code=404,
                    detail=f"Tool '{tool_name}' not found"
                )
            
            try:
                # 获取参数
                arguments = request.get("arguments", {})
                
                # 执行 Skill
                result = await skill.execute(**arguments)
                
                return {
                    "tool": tool_name,
                    "result": result
                }
            except Exception as e:
                logger.error(f"Error invoking tool {tool_name}: {str(e)}", exc_info=True)
                raise HTTPException(
                    status_code=500,
                    detail=f"Error invoking tool: {str(e)}"
                )
        
        @self.app.post("/tools/batch_invoke")
        async def batch_invoke_tools(request: Dict[str, Any]):
            """批量调用多个工具（Skill）"""
            tools = request.get("tools", [])
            results = []
            
            for tool_request in tools:
                tool_name = tool_request.get("name")
                arguments = tool_request.get("arguments", {})
                
                skill = self.tool_registry.get_skill(tool_name)
                if not skill:
                    results.append({
                        "tool": tool_name,
                        "success": False,
                        "error": f"Tool '{tool_name}' not found"
                    })
                    continue
                
                try:
                    result = await skill.execute(**arguments)
                    results.append({
                        "tool": tool_name,
                        "success": True,
                        "result": result
                    })
                except Exception as e:
                    logger.error(f"Error invoking tool {tool_name}: {str(e)}", exc_info=True)
                    results.append({
                        "tool": tool_name,
                        "success": False,
                        "error": str(e)
                    })
            
            return {"results": results}
    
    async def invoke_skill(self, skill_name: str, **kwargs) -> Any:
        """
        直接调用 Tool（用于内部调用）
        
        Args:
            skill_name: Tool 名称
            **kwargs: Tool 参数
            
        Returns:
            Tool 执行结果
        """
        skill = self.tool_registry.get_skill(skill_name)
        if not skill:
            raise ValueError(f"Skill '{skill_name}' not found")
        
        return await skill.execute(**kwargs)
    
    async def invoke_skills_sequential(self, skill_plan: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        按顺序调用多个 Skill
        
        Args:
            skill_plan: Skill 调用计划，格式：[{"skill": "skill_name", "args": {...}}, ...]
            
        Returns:
            执行结果列表
        """
        results = []
        
        for plan in skill_plan:
            skill_name = plan.get("skill")
            args = plan.get("args", {})
            
            if not skill_name:
                results.append({
                    "success": False,
                    "error": "Missing skill name in plan"
                })
                continue
            
            try:
                result = await self.invoke_skill(skill_name, **args)
                results.append({
                    "skill": skill_name,
                    "success": True,
                    "result": result
                })
            except Exception as e:
                logger.error(f"Error invoking skill {skill_name}: {str(e)}", exc_info=True)
                results.append({
                    "skill": skill_name,
                    "success": False,
                    "error": str(e)
                })
        
        return results
    
    def get_app(self) -> FastAPI:
        """获取 FastAPI 应用实例"""
        return self.app


# 全局 MCP Server 实例
_mcp_server: Optional[MCPServer] = None


def get_mcp_server() -> MCPServer:
    """获取 MCP Server 实例（单例模式）"""
    global _mcp_server
    if _mcp_server is None:
        _mcp_server = MCPServer()
    return _mcp_server
