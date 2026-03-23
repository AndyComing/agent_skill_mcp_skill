"""
天气查询 Skill
"""
import httpx
from typing import Any, Dict
from .tool_registry import ToolBase, ToolRegistry


@ToolRegistry.register
class WeatherTool(ToolBase):
    """
    天气查询 Skill
    用于查询指定城市的天气信息
    """
    
    name = "weather"
    description = "查询指定城市的天气信息，包括温度、天气状况、湿度等"
    prompt_template = """
当用户询问天气、温度、气候、天气预报等相关问题时，需要调用此 Skill。
例如：
- "北京今天天气怎么样？"
- "上海的温度是多少？"
- "查询深圳的天气"
- "明天广州会下雨吗？"

参数说明：
- city: 城市名称（必填），例如 "北京"、"上海"、"New York"
- unit: 温度单位（可选），"C" 表示摄氏度，"F" 表示华氏度，默认为 "C"
"""
    
    parameters = {
        "type": "object",
        "properties": {
            "city": {
                "type": "string",
                "description": "城市名称，例如：北京、上海、New York"
            },
            "unit": {
                "type": "string",
                "enum": ["C", "F"],
                "description": "温度单位，C 表示摄氏度，F 表示华氏度",
                "default": "C"
            }
        },
        "required": ["city"]
    }
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        """
        执行天气查询
        
        Args:
            city: 城市名称
            unit: 温度单位，默认为 "C"
            
        Returns:
            天气信息字典
        """
        city = kwargs.get("city", "")
        unit = kwargs.get("unit", "C")
        
        if not city:
            return {
                "success": False,
                "error": "缺少必需参数: city"
            }
        
        try:
            # 这里使用一个免费的天气 API 示例
            # 实际使用时可以替换为真实的天气 API（如 OpenWeatherMap、和风天气等）
            # 为了演示，这里返回模拟数据
            
            # 模拟天气数据
            weather_data = {
                "city": city,
                "temperature": 25 if unit == "C" else 77,
                "unit": unit,
                "condition": "晴天",
                "humidity": 65,
                "wind_speed": 10,
                "wind_direction": "东北风",
                "description": f"{city}今天天气晴朗，温度{25 if unit == 'C' else 77}{'°C' if unit == 'C' else '°F'}，湿度65%，东北风10km/h"
            }
            
            # 如果需要使用真实 API，可以取消下面的注释并配置 API Key
            # async with httpx.AsyncClient() as client:
            #     # 示例：使用 OpenWeatherMap API
            #     api_key = "your_api_key"
            #     url = f"http://api.openweathermap.org/data/2.5/weather"
            #     params = {
            #         "q": city,
            #         "appid": api_key,
            #         "units": "metric" if unit == "C" else "imperial"
            #     }
            #     response = await client.get(url, params=params)
            #     if response.status_code == 200:
            #         data = response.json()
            #         weather_data = {
            #             "city": data["name"],
            #             "temperature": data["main"]["temp"],
            #             "unit": unit,
            #             "condition": data["weather"][0]["description"],
            #             "humidity": data["main"]["humidity"],
            #             "wind_speed": data["wind"]["speed"],
            #             "description": f"{city}的天气信息"
            #         }
            #     else:
            #         return {
            #             "success": False,
            #             "error": f"天气 API 调用失败: {response.status_code}"
            #         }
            
            return {
                "success": True,
                "data": weather_data
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"查询天气时发生错误: {str(e)}"
            }
