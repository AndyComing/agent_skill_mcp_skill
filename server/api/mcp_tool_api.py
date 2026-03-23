"""
Skill 独立 API 接口
每个 Skill 都有对应的 API 接口
"""
from typing import Dict, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from mcpTool.tool_registry import ToolRegistry
from commonTools.response import ResponseFormat

router = APIRouter(prefix="/api/skill", tags=["MCP Tool"])


class SkillRequest(BaseModel):
    """Skill 请求模型"""
    input: str  # 用户输入的信息


# 动态注册所有 Skill 的 API 接口
def create_skill_endpoint(skill_name: str, skill_instance):
    """
    创建 Skill 端点的工厂函数
    
    Args:
        skill_name: Skill 名称
        skill_instance: Skill 实例
    """
    async def skill_endpoint(request: SkillRequest):
        """
        调用指定的 Skill
        
        Args:
            request: Skill 请求（只包含 input 字段）
        """
        try:
            user_input = request.input.strip()
            
            if not user_input:
                return ResponseFormat.validation_error(
                    message="输入内容不能为空",
                    code="400"
                )
            
            # 根据不同的 Skill 类型，智能映射参数
            # 这里可以根据 skill_name 进行不同的处理
            if skill_name == "weather":
                # 天气 Skill：提取城市名
                city = user_input
                remove_words = ["天气", "温度", "气温", "怎么样", "如何", "的", "今天", "明天", "查询", "查", "多少"]
                for word in remove_words:
                    city = city.replace(word, "")
                city = city.strip()
                result = await skill_instance.execute(city=city, unit="C")
            elif skill_name == "ai_query":
                # AI 查询 Skill：直接作为问题
                result = await skill_instance.execute(question=user_input)
            else:
                # 其他 Skill：尝试使用 input 参数
                result = await skill_instance.execute(input=user_input)
            
            # 处理返回结果，提取实际数据
            # 如果 result 包含 success 字段，需要特殊处理
            if isinstance(result, dict):
                if "success" in result:
                    if result.get("success") is False:
                        # 执行失败，返回错误
                        return ResponseFormat.error(
                            message=result.get("error", f"{skill_name} Skill 执行失败"),
                            code="500",
                            data={"skill": skill_name}
                        )
                    else:
                        # 执行成功，提取实际数据
                        # 如果有 data 字段，使用 data；否则去除 success 字段后使用剩余数据
                        if "data" in result:
                            actual_result = result["data"]
                        else:
                            # 去除 success 字段，保留其他数据
                            actual_result = {k: v for k, v in result.items() if k != "success"}
                else:
                    # 没有 success 字段，直接使用原数据
                    actual_result = result
            else:
                actual_result = result
            
            # 返回统一格式
            return ResponseFormat.success(
                data={
                    "skill": skill_name,
                    "result": actual_result
                },
                message=f"{skill_name} Skill 执行成功",
                code="200"
            )
            
        except Exception as e:
            return ResponseFormat.error(
                message=f"执行 Skill '{skill_name}' 时发生错误: {str(e)}",
                code="500"
            )
    
    # 设置函数名和文档
    skill_endpoint.__name__ = f"{skill_name}_endpoint"
    skill_endpoint.__doc__ = f"调用 {skill_name} Skill"
    
    return skill_endpoint


def register_skill_routes():
    """注册所有 Tool 的路由"""
    tool_registry = ToolRegistry()
    tools = tool_registry.list_skills()
    
    for skill_name, skill in tools.items():
        # 为每个 Skill 创建路由
        endpoint_func = create_skill_endpoint(skill_name, skill)
        router.post(
            f"/{skill_name}",
            name=f"调用 {skill_name} Skill"
        )(endpoint_func)
    
    return router


# 注册路由（延迟注册，在应用启动时调用）
def setup_skill_routes():
    """设置 Skill 路由（在应用启动后调用，确保所有 Skill 都已注册）"""
    register_skill_routes()






