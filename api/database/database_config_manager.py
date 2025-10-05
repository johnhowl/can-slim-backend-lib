#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能数据库配置管理器
支持Docker、阿里云、腾讯云、AWS等多种数据库环境的自动切换
"""


import os
import sys
import configparser
from pathlib import Path
from typing import Dict, Any, Optional

class DatabaseConfigManager:
    """数据库配置管理器"""
    
    def __init__(self, config_file: str = None):
        """
        初始化配置管理器
        
        Args:
            config_file: 配置文件路径，默认使用 database_config_multi.ini
        """
        if config_file is None:
            # 默认配置文件路径
            current_dir = os.path.dirname(os.path.abspath(__file__))
            config_file = os.path.join(current_dir, 'database_config_multi.ini')
        
        self.config_file = config_file
        self.config = configparser.ConfigParser()
        self.load_config()
    
    def load_config(self) -> None:
        """加载配置文件"""
        if not os.path.exists(self.config_file):
            raise FileNotFoundError(f"配置文件不存在: {self.config_file}")
        
        self.config.read(self.config_file, encoding='utf-8')
    
    def get_active_environment(self) -> str:
        """获取当前激活的环境"""
        try:
            return self.config.get('active', 'environment')
        except (configparser.NoSectionError, configparser.NoOptionError):
            print("⚠️  未找到激活环境配置，使用默认环境: docker")
            return 'docker'
    
    def get_database_config(self, environment: str = None) -> Dict[str, Any]:
        """
        获取指定环境的数据库配置
        
        Args:
            environment: 环境名称，为None时使用当前激活环境
            
        Returns:
            数据库配置字典
        """
        if environment is None:
            environment = self.get_active_environment()
        
        if not self.config.has_section(environment):
            raise ValueError(f"环境配置不存在: {environment}")
        
        config = dict(self.config.items(environment))
        
        # 只保留有效的数据库连接参数，过滤掉description等非连接参数
        valid_params = ['host', 'port', 'user', 'password', 'database', 'charset']
        filtered_config = {k: v for k, v in config.items() if k in valid_params}
        
        # 转换端口为整数
        if 'port' in filtered_config:
            filtered_config['port'] = int(filtered_config['port'])
        
        return filtered_config
    
    def get_current_config(self) -> Dict[str, Any]:
        """获取当前激活环境的数据库配置"""
        return self.get_database_config()
    
    def list_environments(self) -> Dict[str, str]:
        """列出所有可用的环境"""
        environments = {}
        for section in self.config.sections():
            if section != 'active':
                description = self.config.get(section, 'description', fallback=f'{section}数据库')
                environments[section] = description
        return environments
    
    def switch_environment(self, environment: str) -> bool:
        """
        切换到指定环境
        
        Args:
            environment: 目标环境名称
            
        Returns:
            切换是否成功
        """
        if not self.config.has_section(environment):
            print(f"环境不存在: {environment}")
            return False
        
        # 更新配置
        if not self.config.has_section('active'):
            self.config.add_section('active')
        
        self.config.set('active', 'environment', environment)
        
        # 保存配置文件
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                self.config.write(f)
            print(f"已切换到环境: {environment}")
            return True
        except Exception as e:
            print(f"保存配置失败: {e}")
            return False
    
    def test_connection(self, environment: str = None) -> bool:
        """
        测试数据库连接
        
        Args:
            environment: 要测试的环境，为None时测试当前环境
            
        Returns:
            连接是否成功
        """
        try:
            import mysql.connector
            from mysql.connector import Error
        except ImportError:
            print("错误: 请先安装mysql-connector-python: pip install mysql-connector-python")
            return False
        
        config = self.get_database_config(environment)
        
        try:
            # 连接配置
            connection_config = {
                'host': config['host'],
                'port': config['port'],
                'user': config['user'],
                'password': config['password'],
                'database': config['database'],
                'charset': config['charset'],
                'connection_timeout': 30,  # 连接超时30秒
                'autocommit': True
            }
            
            print(f"正在测试连接: {config.get('description', '数据库')}")
            print(f"   主机: {config['host']}:{config['port']}")
            
            # 尝试连接
            connection = mysql.connector.connect(**connection_config)
            
            if connection.is_connected():
                cursor = connection.cursor()
                cursor.execute("SELECT VERSION()")
                version = cursor.fetchone()[0]
                print(f"连接成功! MySQL版本: {version}")
                
                cursor.close()
                connection.close()
                return True
                
        except Error as e:
            print(f"连接失败: {e}")
            return False
        except Exception as e:
            print(f"未知错误: {e}")
            return False
    
    def show_status(self) -> None:
        """显示当前配置状态"""
        current_env = self.get_active_environment()
        current_config = self.get_current_config()
        
        print("数据库配置状态")
        print("=" * 50)
        print(f"当前环境: {current_env}")
        print(f"描述: {current_config.get('description', '无描述')}")
        print(f"主机: {current_config['host']}:{current_config['port']}")
        print(f"数据库: {current_config['database']}")
        print(f"用户: {current_config['user']}")
        print()
        
        print("可用环境:")
        environments = self.list_environments()
        for env, desc in environments.items():
            status = "[当前]" if env == current_env else "[可用]"
            print(f"  {status} {env}: {desc}")

def main():
    """命令行工具主函数"""
    # 设置Windows下UTF-8输出编码
    if os.name == "nt" and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    if len(sys.argv) < 2:
        print("数据库配置管理工具")
        print()
        print("用法:")
        print("  python database_config_manager.py status          # 显示当前状态")
        print("  python database_config_manager.py list            # 列出所有环境")
        print("  python database_config_manager.py switch <env>    # 切换环境")
        print("  python database_config_manager.py test [env]      # 测试连接")
        print()
        print("示例:")
        print("  python database_config_manager.py switch docker  # 切换到Docker")
        print("  python database_config_manager.py switch aliyun  # 切换到阿里云")
        print("  python database_config_manager.py test           # 测试当前环境")
        return
    
    manager = DatabaseConfigManager()
    command = sys.argv[1].lower()
    
    if command == 'status':
        manager.show_status()
    
    elif command == 'list':
        environments = manager.list_environments()
        current_env = manager.get_active_environment()
        
        print("可用的数据库环境:")
        for env, desc in environments.items():
            status = "[当前]" if env == current_env else "[可用]"
            print(f"  {status} {env}: {desc}")
    
    elif command == 'switch':
        if len(sys.argv) < 3:
            print("[ERROR] 请指定要切换的环境")
            return
        
        target_env = sys.argv[2]
        manager.switch_environment(target_env)
    
    elif command == 'test':
        env = sys.argv[2] if len(sys.argv) > 2 else None
        manager.test_connection(env)
    
    else:
        print(f"[ERROR] 未知命令: {command}")

if __name__ == "__main__":
    main()
