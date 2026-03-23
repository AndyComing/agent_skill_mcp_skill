import logging
from logging.handlers import TimedRotatingFileHandler
import os
from functools import wraps
from typing import Callable, TypeVar, Any
from datetime import datetime
import colorlog  # type: ignore

F = TypeVar('F', bound=Callable[..., Any])

"""
日志记录器类
使用方法：
from commonTools.logger import logger, logger_function, logger_execution_time
logger.info('Hello, World!')
logger.error('An error occurred!')
装饰器
@logger_function  
@logger_execution_time
""" 



class Logger:
    def __init__(self, log_folder: str = 'log', log_filename: str = 'app.log', backup_count: int = 30, log_level: str = 'INFO'):
        self.log_folder = log_folder
        self.log_filename = log_filename
        self.backup_count = backup_count
        self.log_level = log_level
        self.logger = self.setup_logger()

    def setup_logger(self):
        # 创建日志文件夹（如果不存在）
        if not os.path.exists(self.log_folder):
            os.makedirs(self.log_folder)

        # 创建日志记录器
        logger = logging.getLogger('AgentSkills')
        # 使用配置的日志级别
        logger.setLevel(getattr(logging, self.log_level.upper(), logging.INFO))

        # 关键修复：如果已经有handlers，直接返回logger，避免重复添加
        if logger.handlers:
            return logger

        # 生成带日期的日志文件名
        current_date = datetime.now().strftime('%Y-%m-%d')
        base_name = self.log_filename.rsplit('.', 1)[0]  # 获取文件名（不含扩展名）
        extension = self.log_filename.rsplit('.', 1)[1] if '.' in self.log_filename else 'log'
        dated_filename = f"{current_date}_{base_name}.{extension}"
        
        # 创建一个处理器，每天创建新文件 when='midnight'表示每天午夜轮转，interval=1表示每1天轮转一次
        handler = TimedRotatingFileHandler(
            os.path.join(self.log_folder, dated_filename), 
            when='midnight', 
            interval=1, 
            backupCount=self.backup_count,
            encoding='utf-8'
        )
        # 设置日志文件名后缀格式为日期
        handler.suffix = "%Y-%m-%d"
        handler.setLevel(logging.DEBUG)
        
        # 创建日志格式
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)

      # 控制台日志输出，并加上颜色
        console_handler = colorlog.StreamHandler()  # type: ignore
        console_formatter = colorlog.ColoredFormatter(  # type: ignore
            '%(log_color)s%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
            log_colors={
                'DEBUG': 'white',
                'INFO': 'green',
                'WARNING': 'yellow',
                'ERROR': 'red',
                'CRITICAL': 'bold_red',
            }
        )
        console_handler.setFormatter(console_formatter)  # type: ignore

        logger.addHandler(handler)
        logger.addHandler(console_handler)  # type: ignore

        return logger

    def get_logger(self):
        return self.logger

    # 日志装饰器
    def log_function(self, func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            self.logger.info(f"Entering {func.__name__} method")
            try:
                result = func(*args, **kwargs)
                self.logger.info(f"Exiting {func.__name__} method successfully")
                return result
            except Exception as e:
                self.logger.error(f"Error in {func.__name__} method: {str(e)}")
                raise
        return wrapper  # type: ignore

    def log_execution_time(self, func: F) -> F:
        """装饰器：记录函数执行时间"""
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            import time
            start_time = time.time()
            self.logger.debug(f"Starting execution of {func.__name__}")
            try:
                result = func(*args, **kwargs)
                execution_time = time.time() - start_time
                self.logger.info(f"{func.__name__} executed in {execution_time:.4f} seconds")
                return result
            except Exception as e:
                execution_time = time.time() - start_time
                self.logger.error(f"{func.__name__} failed after {execution_time:.4f} seconds with error: {str(e)}")
                raise
        return wrapper  # type: ignore


# 尝试从配置读取日志级别
try:
    from config import settings
    log_level = settings.LOG_LEVEL
except:
    log_level = 'INFO'

logger_instance = Logger(log_level=log_level)

# 获取日志记录器
logger = logger_instance.get_logger()

# 简化装饰器
def logger_function(func: F) -> F:
    return logger_instance.log_function(func)

def logger_execution_time(func: F) -> F:
    return logger_instance.log_execution_time(func)