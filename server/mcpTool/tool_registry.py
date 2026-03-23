"""
Tool 注册管理类
"""
from typing import Dict, Type, Any, Optional
from abc import ABC, abstractmethod
import json


class ToolBase(ABC):
    """
    Tool 基类
    所有 Tool 都需要继承此类
    """
    
    # Tool 基本信息
    name: str = ""  # Tool 名称（唯一标识）
    description: str = ""  # Tool 功能描述
    prompt_template: str = ""  # Tool 提示词模板，用于 AI 分析时判断是否需要调用此 Tool
    
    # Tool 参数定义
    parameters: Dict[str, Any] = {}  # Tool 参数定义（JSON Schema 格式）
    
    def __init__(self):
        """初始化 Tool"""
        if not self.name:
            raise ValueError(f"Tool {self.__class__.__name__} 必须定义 name 属性")
        if not self.description:
            raise ValueError(f"Tool {self.__class__.__name__} 必须定义 description 属性")
        if not self.prompt_template:
            raise ValueError(f"Tool {self.__class__.__name__} 必须定义 prompt_template 属性")
    
    @abstractmethod
    async def execute(self, **kwargs) -> Any:
        """
        执行 Tool 的核心逻辑
        子类必须实现此方法
        
        Args:
            **kwargs: Tool 所需的参数
            
        Returns:
            Tool 执行结果
        """
        raise NotImplementedError
    
    def get_info(self) -> Dict[str, Any]:
        """
        获取 Tool 的完整信息
        
        Returns:
            Tool 信息字典
        """
        return {
            "name": self.name,
            "description": self.description,
            "prompt_template": self.prompt_template,
            "parameters": self.parameters
        }
    
    def get_description_for_llm(self) -> str:
        """
        获取用于 LLM 分析的完整描述
        包含功能描述和提示词模板
        
        Returns:
            完整的 Tool 描述字符串
        """
        return f"""
Tool名称: {self.name}
功能描述: {self.description}
提示词模板: {self.prompt_template}
参数定义: {json.dumps(self.parameters, ensure_ascii=False, indent=2)}
"""


class ToolRegistry:
    """
    Tool 注册管理器
    用于注册和管理所有 Tool
    """
    
    _skills: Dict[str, ToolBase] = {}
    
    @classmethod
    def register(cls, tool_class: Type[ToolBase]) -> Type[ToolBase]:
        """
        注册一个 Tool
        
        Args:
            tool_class: Tool 类
            
        Returns:
            注册的 Tool 类（用于装饰器模式）
        """
        tool_instance = tool_class()
        if tool_instance.name in cls._skills:
            raise ValueError(f"Tool '{tool_instance.name}' 已经注册")
        cls._skills[tool_instance.name] = tool_instance
        return tool_class
    
    @classmethod
    def get_skill(cls, name: str) -> Optional[ToolBase]:
        """
        根据名称获取 Tool
        
        Args:
            name: Tool 名称
            
        Returns:
            Tool 实例，如果不存在返回 None
        """
        return cls._skills.get(name)
    
    @classmethod
    def list_skills(cls) -> Dict[str, ToolBase]:
        """
        获取所有已注册的 Tool
        
        Returns:
            Tool 字典
        """
        return cls._skills.copy()
    
    @classmethod
    def get_all_skill_descriptions(cls) -> str:
        """
        获取所有 Tool 的描述信息（用于 LLM 分析）
        
        Returns:
            所有 Tool 描述的字符串
        """
        descriptions = []
        for skill in cls._skills.values():
            descriptions.append(skill.get_description_for_llm())
        return "\n\n".join(descriptions)
    
    @classmethod
    def clear(cls):
        """
        清空所有注册的 Tool（主要用于测试）
        """
        cls._skills.clear()
