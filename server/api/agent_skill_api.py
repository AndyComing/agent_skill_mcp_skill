"""
Agent 主问题分析 API 接口
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, List, Optional

from agentSkills.query_agen_skill import get_agent
from commonTools.response import ResponseFormat

router = APIRouter(prefix="/api/agent", tags=["AgentSkills"])


class AgentRequest(BaseModel):
    """Agent 请求模型"""
    user_input: str  # 用户输入的问题


@router.post("/query")
async def agent_query(request: AgentRequest):
    """
    主问题分析接口
    
    接收用户的问题，使用 Langchain 分析问题，
    调用相应的 Skill，并对结果进行二次分析后返回
    
    Args:
        request: 包含用户问题的请求
        
    Returns:
        统一格式的 Agent 处理结果
    """
    try:
        if not request.user_input or not request.user_input.strip():
            return ResponseFormat.validation_error(
                message="user_input 不能为空",
                code="400"
            )
        
        # 获取 Agent 实例
        agent = get_agent()
        
        # 处理用户问题
        result = await agent.process(request.user_input)
        
        # 根据处理结果返回相应格式
        if result.get("success"):
            return ResponseFormat.success(
                data={
                    "user_input": result.get("user_input", request.user_input),
                    "skill_plan": result.get("skill_plan", []),
                    "skill_outputs": result.get("skill_outputs", {}),
                    "final_answer": result.get("final_answer", result.get("message", ""))
                },
                message="问题分析处理成功",
                code="200"
            )
        else:
            return ResponseFormat.error(
                message=result.get("error", "处理失败"),
                code="500",
                data={
                    "user_input": request.user_input
                }
            )
        
    except Exception as e:
        return ResponseFormat.error(
            message=f"处理请求时发生错误: {str(e)}",
            code="500"
        )


