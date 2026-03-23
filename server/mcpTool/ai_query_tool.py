"""
AI 智能查询 Skill
使用 DeepSeek 模型回答用户的各种问题
"""
from typing import Any, Dict
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from config import settings
from .tool_registry import ToolBase, ToolRegistry


@ToolRegistry.register
class AIQueryTool(ToolBase):
    """
    AI 智能查询 Skill
    使用 DeepSeek 大模型回答用户的各种问题
    支持旅游规划、美食制作、知识问答等多种场景
    """
    
    name = "ai_query"
    description = "使用 AI 大模型回答用户的各种问题，包括但不限于旅游计划、美食制作、知识查询、建议咨询等"
    prompt_template = """
当用户询问以下类型的问题时，需要调用此 Skill：
- 旅游规划：例如"帮我规划一个北京三日游"、"去上海旅游有什么推荐"
- 美食制作：例如"怎么做红烧肉"、"番茄炒蛋的做法"
- 知识问答：例如"什么是人工智能"、"如何学习编程"
- 生活建议：例如"如何提高工作效率"、"健康饮食建议"
- 创意生成：例如"帮我写一首诗"、"起一个公司名字"
- 问题分析：例如"分析一下这个问题的解决方案"
- 其他各类需要 AI 智能回答的问题

参数说明：
- question: 用户的问题（必填），字符串类型
- context: 额外的上下文信息（可选），用于提供更多背景
"""
    
    parameters = {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "用户的问题或查询内容"
            },
            "context": {
                "type": "string",
                "description": "额外的上下文信息（可选）",
                "default": ""
            }
        },
        "required": ["question"]
    }
    
    def __init__(self):
        """初始化 AI Query Skill"""
        super().__init__()
        
        # 初始化 DeepSeek LLM
        self.llm = ChatOpenAI(
            model=settings.DEEPSEEK_MODEL,
            temperature=settings.LLM_TEMPERATURE,
            openai_api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.DEEPSEEK_BASE_URL
        )
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        """
        执行 AI 查询
        
        Args:
            question: 用户的问题
            context: 额外的上下文信息（可选）
            
        Returns:
            AI 回答结果字典
        """
        question = kwargs.get("question", "")
        context = kwargs.get("context", "")
        
        if not question:
            return {
                "success": False,
                "error": "缺少必需参数: question"
            }
        
        try:
            # 构建提示词
            if context:
                prompt = ChatPromptTemplate.from_messages([
                    ("system", """你是一个智能助手，擅长回答各种问题。
你的回答应该：
1. 准确、详细、有条理
2. 根据问题类型提供相应的建议或方案
3. 如果是制作类问题，给出步骤说明
4. 如果是规划类问题，给出详细的计划
5. 语言友好、易于理解

上下文信息：{context}
"""),
                    ("user", "{question}")
                ])
            else:
                prompt = ChatPromptTemplate.from_messages([
                    ("system", """你是一个智能助手，擅长回答各种问题。
你的回答应该：
1. 准确、详细、有条理
2. 根据问题类型提供相应的建议或方案
3. 如果是制作类问题，给出步骤说明
4. 如果是规划类问题，给出详细的计划
5. 语言友好、易于理解
"""),
                    ("user", "{question}")
                ])
            
            # 创建链并执行
            chain = prompt | self.llm
            
            # 调用 DeepSeek
            if context:
                response = await chain.ainvoke({
                    "question": question,
                    "context": context
                })
            else:
                response = await chain.ainvoke({
                    "question": question
                })
            
            # 提取回答内容
            answer = response.content if hasattr(response, 'content') else str(response)
            
            return {
                "success": True,
                "question": question,
                "answer": answer,
                "model": settings.DEEPSEEK_MODEL,
                "context": context if context else None
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"AI 查询时发生错误: {str(e)}",
                "question": question
            }
