"""
AgentSkills 核心逻辑
使用 Langchain 分析用户问题，调度 Skill，并分析结果
"""
import json
from typing import Dict, Any, List, Optional
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from config import settings
from mcpTool.tool_registry import ToolRegistry
from mcp.mcpserver.mcp_server import get_mcp_server
from mcp.mcpclient.mcp_client_manager import get_mcp_client_manager
from commonTools.logger import logger


class Agent:
    """
    Agent 核心类
    负责分析用户问题、调度 Skill、整合结果
    """
    
    def __init__(self):
        """初始化 Agent"""
        # 初始化 LLM - 使用 DeepSeek
        llm_kwargs = {
            "model": settings.DEEPSEEK_MODEL,
            "temperature": settings.LLM_TEMPERATURE,
            "openai_api_key": settings.DEEPSEEK_API_KEY,  # DeepSeek API 兼容 OpenAI 格式
            "base_url": settings.DEEPSEEK_BASE_URL
        }
        
        self.llm = ChatOpenAI(**llm_kwargs)
        
        # 获取 Tool 注册表和 MCP Server
        self.tool_registry = ToolRegistry()
        self.mcp_server = get_mcp_server()
        
        # 获取 MCP Client Manager（用于连接外部 MCP 服务）
        self.mcp_client_manager = get_mcp_client_manager()
        
        # JSON 输出解析器
        self.json_parser = JsonOutputParser()
        
        # 获取所有 Tool 的描述信息
        self.skill_descriptions = self.tool_registry.get_all_skill_descriptions()
    
    async def analyze_user_question(self, user_input: str) -> List[Dict[str, Any]]:
        """
        使用 Langchain 调用大模型分析用户问题
        判断需要调用哪些 Skill 及其先后顺序（包括内部 Skill 和外部 MCP 工具）
        
        Args:
            user_input: 用户输入的问题
            
        Returns:
            Skill 调用计划列表，格式：
            [
                {"skill": "skill_name", "args": {...}, "type": "internal"},
                {"skill": "tool_name", "server": "mcp_server", "args": {...}, "type": "external"}
            ]
        """
        try:
            # 获取内部 Skill 描述
            internal_skills_desc = self.skill_descriptions
            
            # 获取外部 MCP 工具描述
            external_tools_desc = self.mcp_client_manager.get_tools_description()
            
            # 合并所有工具描述
            all_tools_desc = f"## 内部工具（Skill）：\n{internal_skills_desc}"
            if external_tools_desc:
                all_tools_desc += f"\n\n## 外部 MCP 工具：\n{external_tools_desc}"
            
            # 构建分析提示词
            analysis_prompt = ChatPromptTemplate.from_messages([
                ("system", """你是一个智能代理助手，负责分析用户的问题并决定需要调用哪些工具。

可用的工具列表：
{skill_descriptions}

你的任务是：
1. 仔细分析用户的问题
2. 根据可用的工具描述，判断需要调用哪些工具（可以是内部工具或外部 MCP 工具）
3. 确定工具的调用顺序（如果一个问题需要多个工具）
4. 为每个工具提取所需的参数

请以 JSON 格式返回结果：
- 对于内部工具：{{"skill": "工具名称", "args": {{"参数": "值"}}, "type": "internal", "reason": "原因"}}
- 对于外部工具：{{"skill": "工具名称", "server": "服务名", "args": {{"参数": "值"}}, "type": "external", "reason": "原因"}}

返回格式：
{{
    "skills": [...]
}}

如果不需要调用任何工具，返回空数组 []。
"""),
                ("user", "用户问题：{user_input}")
            ])
            
            # 创建链
            chain = analysis_prompt | self.llm | self.json_parser
            
            # 执行分析
            result = await chain.ainvoke({
                "skill_descriptions": all_tools_desc,
                "user_input": user_input
            })
            
            # 提取 skill 计划
            skill_plan = result.get("skills", [])
            
            # 标准化计划格式（确保有 type 字段）
            for plan in skill_plan:
                if "type" not in plan:
                    # 默认为内部工具
                    plan["type"] = "internal"
            
            logger.info(f"分析结果：需要调用 {len(skill_plan)} 个工具")
            for plan in skill_plan:
                tool_type = plan.get("type", "internal")
                if tool_type == "external":
                    logger.info(
                        f"  - [外部] {plan.get('server', 'unknown')}.{plan.get('skill')}: "
                        f"{plan.get('reason', '')}"
                    )
                else:
                    logger.info(f"  - [内部] {plan.get('skill')}: {plan.get('reason', '')}")
            
            return skill_plan
            
        except Exception as e:
            logger.error(f"分析用户问题时发生错误: {str(e)}", exc_info=True)
            # 如果分析失败，返回空计划
            return []
    
    async def execute_skills(self, skill_plan: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        执行 Skill 调用计划（支持内部 Skill 和外部 MCP 工具）
        
        Args:
            skill_plan: Skill 调用计划，每项包含：
                - type: "internal" 或 "external"
                - skill: 工具名称
                - server: MCP Server 名称（仅外部工具）
                - args: 参数字典
            
        Returns:
            执行结果字典
        """
        if not skill_plan:
            return {
                "success": False,
                "error": "没有需要执行的 Skill",
                "skill_outputs": []
            }
        
        # 按顺序执行所有工具（内部和外部）
        skill_outputs = []
        all_success = True
        
        for plan in skill_plan:
            tool_type = plan.get("type", "internal")
            skill_name = plan.get("skill", "unknown")
            args = plan.get("args", {})
            
            try:
                if tool_type == "external":
                    # 调用外部 MCP 工具
                    server_name = plan.get("server")
                    if not server_name:
                        raise ValueError(f"External tool '{skill_name}' missing server name")
                    
                    logger.info(f"Calling external MCP tool: {server_name}.{skill_name}")
                    result = await self.mcp_client_manager.call_tool(
                        server_name=server_name,
                        tool_name=skill_name,
                        arguments=args
                    )
                    
                    # 外部 MCP 工具返回的结果直接使用
                    skill_outputs.append({
                        "skill": f"{server_name}.{skill_name}",
                        "type": "external",
                        "result": result
                    })
                
                else:
                    # 调用内部 Skill
                    logger.info(f"Calling internal skill: {skill_name}")
                    result = await self.mcp_server.invoke_skill(skill_name, **args)
                    
                    # 处理内部 Skill 返回结果，提取实际数据
                    if isinstance(result, dict):
                        if "success" in result:
                            if result.get("success") is False:
                                # 执行失败
                                all_success = False
                                actual_result = {
                                    "error": result.get("error", "Unknown error")
                                }
                            else:
                                # 执行成功，提取实际数据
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
                    
                    skill_outputs.append({
                        "skill": skill_name,
                        "type": "internal",
                        "result": actual_result
                    })
            
            except Exception as e:
                logger.error(
                    f"Error executing {'external' if tool_type == 'external' else 'internal'} "
                    f"tool '{skill_name}': {str(e)}",
                    exc_info=True
                )
                all_success = False
                skill_outputs.append({
                    "skill": skill_name,
                    "type": tool_type,
                    "result": {
                        "error": str(e)
                    }
                })
        
        return {
            "success": all_success,
            "skill_outputs": skill_outputs
        }
    
    async def analyze_results(
        self,
        user_input: str,
        skill_outputs: List[Dict[str, Any]]
    ) -> str:
        """
        使用大模型对 Skill 执行结果进行二次分析
        整合所有结果并生成最终回复
        
        Args:
            user_input: 原始用户问题
            skill_outputs: 所有 Skill 的执行结果（数组格式）
            
        Returns:
            整合后的最终回复
        """
        try:
            # 构建分析提示词
            analysis_prompt = ChatPromptTemplate.from_messages([
                ("system", """你是一个智能助手，负责整合工具（Skill）的执行结果，并生成对用户问题的最终回复。

请根据以下信息：
1. 用户的原始问题
2. 各个工具（Skill）的执行结果

生成一个清晰、准确、友好的回复。回复应该：
- 直接回答用户的问题
- 整合所有相关的工具执行结果
- 如果某些工具执行失败，在回复中说明
- 使用自然语言，避免直接展示 JSON 数据

请用中文回复。
"""),
                ("user", """用户问题：{user_input}

工具执行结果：
{skill_outputs}

请生成最终回复：""")
            ])
            
            # 创建链
            chain = analysis_prompt | self.llm
            
            # 执行分析
            response = await chain.ainvoke({
                "user_input": user_input,
                "skill_outputs": json.dumps(skill_outputs, ensure_ascii=False, indent=2)
            })
            
            # 提取回复内容
            final_answer = response.content if hasattr(response, 'content') else str(response)
            
            return final_answer
            
        except Exception as e:
            logger.error(f"分析结果时发生错误: {str(e)}", exc_info=True)
            # 如果分析失败，返回原始结果
            return f"工具执行完成，但生成最终回复时发生错误：{str(e)}\n\n原始结果：{json.dumps(skill_outputs, ensure_ascii=False, indent=2)}"
    
    async def process(self, user_input: str) -> Dict[str, Any]:
        """
        处理用户问题的完整流程
        
        流程：
        1. 使用 Langchain 调用大模型分析用户问题
        2. 判断需要调用哪些 Skill 及其顺序
        3. 调用 MCP Server 管理的 Skill
        4. 收集所有 Skill 的执行结果
        5. 使用大模型对结果进行二次分析
        6. 返回最终结果
        
        Args:
            user_input: 用户输入的问题
            
        Returns:
            处理结果字典
        """
        try:
            logger.info(f"开始处理用户问题: {user_input}")
            
            # 步骤 1: 分析用户问题，生成 Skill 调用计划
            skill_plan = await self.analyze_user_question(user_input)
            
            if not skill_plan:
                # 如果没有需要调用的 Skill，直接返回提示
                return {
                    "success": True,
                    "message": "根据您的问题，不需要调用任何工具。如果您需要查询信息或执行操作，请提供更具体的问题。",
                    "skill_plan": [],
                    "skill_outputs": [],
                    "final_answer": "根据您的问题，不需要调用任何工具。如果您需要查询信息或执行操作，请提供更具体的问题。"
                }
            
            # 步骤 2: 执行 Skill 调用计划
            execution_result = await self.execute_skills(skill_plan)
            
            if not execution_result.get("success", False):
                # 如果执行失败，返回错误信息
                return {
                    "success": False,
                    "error": "Skill 执行失败",
                    "skill_plan": skill_plan,
                    "skill_outputs": execution_result.get("skill_outputs", []),
                    "final_answer": f"执行工具时发生错误，请稍后重试。"
                }
            
            skill_outputs = execution_result.get("skill_outputs", {})
            
            # 步骤 3: 对结果进行二次分析
            final_answer = await self.analyze_results(user_input, skill_outputs)
            
            # 返回最终结果
            return {
                "success": True,
                "user_input": user_input,
                "skill_plan": skill_plan,
                "skill_outputs": skill_outputs,
                "final_answer": final_answer
            }
            
        except Exception as e:
            logger.error(f"处理用户问题时发生错误: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "user_input": user_input
            }


# 全局 Agent 实例
_agent: Optional[Agent] = None


def get_agent() -> Agent:
    """获取 Agent 实例（单例模式）"""
    global _agent
    if _agent is None:
        _agent = Agent()
    return _agent
