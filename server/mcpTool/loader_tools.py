"""
Tool 加载器
统一管理所有 Tool 的导入和注册
"""

# 导入所有 Tool（通过 @ToolRegistry.register 装饰器自动注册）
from .weather_tool import WeatherTool
from .ai_query_tool import AIQueryTool

# 以后添加新的 Tool，只需要在这里添加导入即可
# from .your_new_tool import YourNewTool

__all__ = [
    "WeatherTool",
    "AIQueryTool",
]
