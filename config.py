#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAN SLIM 后端配置管理模块
支持从环境变量或 .env 文件读取配置
"""

import os
from pathlib import Path
from typing import Any

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    if env_path.exists():
        load_dotenv(env_path)
        print(f"✅ 已加载环境配置文件: {env_path}")
    else:
        print(f"⚠️  未找到 .env 文件，使用默认配置")
except ImportError:
    print("⚠️  未安装 python-dotenv，使用默认配置")


class Config:
    """应用配置类"""

    # ============ 应用配置 ============
    APP_ENV = os.getenv('APP_ENV', 'production')
    DEBUG = os.getenv('DEBUG', 'False').lower() in ('true', '1', 'yes')

    # ============ 服务器配置 ============
    HOST = os.getenv('HOST', '0.0.0.0')
    PORT = int(os.getenv('PORT', 5000))

    # ============ 日志配置 ============
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE = os.getenv('LOG_FILE', 'api_server.log')

    # ============ WSGI 服务器配置 ============
    WAITRESS_THREADS = int(os.getenv('WAITRESS_THREADS', 8))
    CHANNEL_TIMEOUT = int(os.getenv('CHANNEL_TIMEOUT', 60))
    CLEANUP_INTERVAL = int(os.getenv('CLEANUP_INTERVAL', 30))

    # ============ 数据库配置 ============
    DB_ENVIRONMENT = os.getenv('DB_ENVIRONMENT', 'docker')
    DB_POOL_SIZE = int(os.getenv('DB_POOL_SIZE', 5))

    # ============ 安全配置 ============
    CORS_ORIGINS = os.getenv('CORS_ORIGINS', '*')
    API_KEY = os.getenv('API_KEY', None)

    # ============ 性能配置 ============
    MAX_SEARCH_RESULTS = int(os.getenv('MAX_SEARCH_RESULTS', 50))

    # ============ 其他配置 ============
    API_VERSION = os.getenv('API_VERSION', 'v1.0')
    TIMEZONE = os.getenv('TIMEZONE', 'Asia/Shanghai')

    @classmethod
    def get(cls, key: str, default: Any = None) -> Any:
        """获取配置值"""
        return getattr(cls, key, default)

    @classmethod
    def is_production(cls) -> bool:
        """是否为生产环境"""
        return cls.APP_ENV == 'production'

    @classmethod
    def is_development(cls) -> bool:
        """是否为开发环境"""
        return cls.APP_ENV == 'development'

    @classmethod
    def show_config(cls):
        """显示当前配置"""
        print("\n" + "=" * 60)
        print("当前配置信息")
        print("=" * 60)
        print(f"运行环境: {cls.APP_ENV}")
        print(f"调试模式: {cls.DEBUG}")
        print(f"服务地址: {cls.HOST}:{cls.PORT}")
        print(f"日志级别: {cls.LOG_LEVEL}")
        print(f"数据库环境: {cls.DB_ENVIRONMENT}")
        print(f"WSGI线程数: {cls.WAITRESS_THREADS}")
        print(f"API版本: {cls.API_VERSION}")
        print("=" * 60 + "\n")


# 导出配置实例
config = Config()


if __name__ == '__main__':
    # 测试配置
    config.show_config()
