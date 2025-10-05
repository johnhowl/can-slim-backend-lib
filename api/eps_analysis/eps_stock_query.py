"""
EPS评分因子查询模块
用于查询和分析已计算的EPS评分数据，支持详细模式显示原始数据
"""

import mysql.connector
from mysql.connector import pooling
import pandas as pd
import numpy as np

from pathlib import Path
import sys

# 添加数据库配置路径
database_path = Path(__file__).parent.parent / 'database'
if str(database_path) not in sys.path:
    sys.path.insert(0, str(database_path))

from database_config_manager import DatabaseConfigManager
from datetime import datetime, date
from typing import Dict, List, Optional, Union, Any, Tuple
import argparse
import sys
import warnings
import json

# 添加数据库配置路径
database_path = Path(__file__).parent.parent / 'database'
if str(database_path) not in sys.path:
    sys.path.insert(0, str(database_path))

from database_config_manager import DatabaseConfigManager

# 抑制 pandas SQLAlchemy 警告
warnings.filterwarnings('ignore', message='pandas only supports SQLAlchemy connectable')

def json_serial(obj):
    """JSON序列化器，处理日期和numpy类型"""
    if isinstance(obj, (datetime, date)):
        return obj.strftime('%Y-%m-%d')
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif obj is pd.NaT or pd.isna(obj):
        return None
    else:
        return float(obj) if obj is not None else None

class EPSStockQuery:
    """EPS评分股票查询器"""
    
    # 基本EPS字段（与eps_batch_calculator.py完全一致的24个字段 + stock_code + report_date）
    BASIC_EPS_FIELDS = [
        'stock_code', 'report_date',
        'eps_growth_current', 'eps_growth_last', 
        'eps_growth_current_year', 'eps_growth_last_year', 'eps_growth_2year_ago',
        'revenue_growth_current', 'revenue_growth_last',
        'rank_eps_current', 'rank_eps_last',
        'rank_eps_current_year', 'rank_eps_last_year', 'rank_eps_2year_ago',
        'rank_revenue_current', 'rank_revenue_last',
        'score_eps_current', 'score_eps_last',
        'score_eps_current_year', 'score_eps_last_year', 'score_eps_2year_ago',
        'score_revenue_current', 'score_revenue_last',
        'score_eps_3year', 'score_revenue',
        'score_rank_then_weight'
    ]
    
    # 详细信息字段（原始数据，用于显示计算增长率的原始值）
    DETAILED_FIELDS = [
        'basic_eps',           # 基本每股收益
        'diluted_eps',         # 稀释每股收益  
        'revenue',             # 营业收入
        'fiscal_year',         # 财政年度
        'company_name'         # 公司名称
    ]
    
    # 字段名称映射
    FIELD_NAME_MAP = {
        # 增长率信息（7条）
        'eps_growth_current': '当季EPS同比增长率(%)',
        'eps_growth_last': '上季度EPS同比增长率(%)',
        'eps_growth_current_year': '当年EPS同比增长率(%)',
        'eps_growth_last_year': '上年EPS同比增长率(%)', 
        'eps_growth_2year_ago': '上上年EPS同比增长率(%)',
        'revenue_growth_current': '当季营收同比增长率(%)',
        'revenue_growth_last': '上季营收同比增长率(%)',
        
        # 排名信息（7条）
        'rank_eps_current': '当季EPS增长率排名',
        'rank_eps_last': '上季度EPS增长率排名',
        'rank_eps_current_year': '当年EPS增长率排名',
        'rank_eps_last_year': '上年EPS增长率排名',
        'rank_eps_2year_ago': '上上年EPS增长率排名',
        'rank_revenue_current': '当季营收增长率排名',
        'rank_revenue_last': '上季营收增长率排名',
        
        # 分数信息（10条）
        'score_eps_current': '当季EPS增长率分数',
        'score_eps_last': '上季度EPS增长率分数',
        'score_eps_current_year': '当年EPS增长率分数',
        'score_eps_last_year': '上年EPS增长率分数',
        'score_eps_2year_ago': '上上年EPS增长率分数',
        'score_revenue_current': '当季营收增长率分数',
        'score_revenue_last': '上季营收增长率分数',
        'score_eps_3year': '近三年EPS增长率综合分数',
        'score_revenue': '营收增长率综合分数',
        'score_rank_then_weight': '最终综合分数',
        
        # 基础数据字段
        'basic_eps': '基本每股收益',
        'diluted_eps': '稀释每股收益',
        'revenue': '营业收入(元)',
        'fiscal_year': '财政年度',
        'company_name': '公司名称'
    }
    
    def __init__(self, pool_size: int = 5):
        """初始化查询器"""
        self.pool_size = pool_size
        self.connection_pool = None
        self._init_connection_pool()
    
    def _init_connection_pool(self):
        """初始化数据库连接池"""
        try:
            config = self._read_config()

            self.connection_pool = pooling.MySQLConnectionPool(
                pool_name="eps_query_pool",
                pool_size=self.pool_size,
                host=config['host'],
                port=config['port'],
                user=config['user'],
                password=config['password'],
                database=config['database'],
                charset=config['charset']
            )
            print(f"EPS查询连接池创建成功，池大小: {self.pool_size}")
        except Exception as e:
            print(f"创建EPS查询连接池失败: {e}")

    def _read_config(self) -> Dict:
        """读取数据库配置"""
        config_manager = DatabaseConfigManager()
        config = config_manager.get_database_config()
        return config
    
    def get_connection(self):
        """获取数据库连接"""
        if self.connection_pool is None:
            raise Exception("数据库连接池未初始化")
        return self.connection_pool.get_connection()
    
    def query_stock_eps_data(self, stock_code: str, report_date: str = None, detailed: bool = False) -> Dict[str, Any]:
        """查询单只股票的EPS数据"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)
            
            # 构建查询字段
            all_fields = self.BASIC_EPS_FIELDS.copy()
            if detailed:
                all_fields.extend(self.DETAILED_FIELDS)
            
            fields_str = ', '.join(all_fields)
            
            if report_date:
                sql = f"""
                SELECT {fields_str}
                FROM financial_data 
                WHERE stock_code = %s AND report_date = %s
                """
                cursor.execute(sql, (stock_code, report_date))
            else:
                sql = f"""
                SELECT {fields_str}
                FROM financial_data 
                WHERE stock_code = %s 
                ORDER BY report_date DESC 
                LIMIT 1
                """
                cursor.execute(sql, (stock_code,))
            
            result = cursor.fetchone()
            
            if result:
                if detailed:
                    # 获取计算增长率所需的原始数据
                    raw_data = self._get_detailed_raw_data(stock_code, report_date or result.get('report_date'))
                    result.update(raw_data)
                
                return result
            else:
                return {}
                
        except Exception as e:
            print(f"查询股票 {stock_code} EPS数据失败: {e}")
            return {}
        finally:
            cursor.close()
            conn.close()
    
    def get_score_rank(self, score_field: str, score_value: float, report_date: str = None, stock_code: str = None) -> int:
        """从数据库直接获取预计算的排名（优化版）"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            # 映射分数字段到对应的排名字段
            score_to_rank_mapping = {
                'score_eps_3year': 'rank_eps_3year',
                'score_revenue': 'rank_revenue',
                'score_rank_then_weight': None  # 这个字段没有对应的预计算排名
            }

            # 如果是有预计算排名的字段，直接查询
            if score_field in score_to_rank_mapping and score_to_rank_mapping[score_field]:
                rank_field = score_to_rank_mapping[score_field]

                if report_date and stock_code:
                    # 查询指定股票在指定报告期的排名
                    sql = f"""
                    SELECT {rank_field}
                    FROM financial_data
                    WHERE stock_code = %s AND report_date = %s AND {rank_field} IS NOT NULL
                    """
                    cursor.execute(sql, (stock_code, report_date))
                    result = cursor.fetchone()
                    if result and result[0] is not None:
                        return int(result[0])

            # 回退到实时计算（用于没有预计算排名的字段或查询失败的情况）
            if report_date:
                sql = f"""
                SELECT COUNT(*) + 1 AS ranking
                FROM financial_data
                WHERE {score_field} > %s AND report_date = %s
                """
                cursor.execute(sql, (score_value, report_date))
            else:
                # 在最新数据中排名
                sql = f"""
                SELECT COUNT(*) + 1 AS ranking
                FROM financial_data
                WHERE {score_field} > %s
                """
                cursor.execute(sql, (score_value,))

            result = cursor.fetchone()
            return result[0] if result else 1

        except Exception as e:
            print(f"获取 {score_field} 排名失败: {e}")
            return None
        finally:
            cursor.close()
            conn.close()
    
    def _get_previous_quarter(self, quarter_date: str) -> str:
        """
        获取上个季度日期

        Args:
            quarter_date: 任意季度日期 (YYYY-MM-DD格式，仅支持03-31, 06-30, 09-30, 12-31)

        Returns:
            上个季度日期 (YYYY-MM-DD)
        """
        year = int(quarter_date[:4])
        month = int(quarter_date[5:7])

        if month == 3:  # Q1 -> 去年Q4
            return f"{year-1}-12-31"
        elif month == 6:  # Q2 -> Q1
            return f"{year}-03-31"
        elif month == 9:  # Q3 -> Q2
            return f"{year}-06-30"
        elif month == 12:  # Q4 -> Q3
            return f"{year}-09-30"
        else:
            # 非标准季度日期，抛出异常
            raise ValueError(f"非标准季度日期: {quarter_date}，支持的季度末日期: 03-31, 06-30, 09-30, 12-31")

    def _get_year_ago_quarter(self, quarter_date: str) -> str:
        """
        获取去年同期日期

        Args:
            quarter_date: 任意季度日期 (YYYY-MM-DD)

        Returns:
            去年同期日期 (YYYY-MM-DD)
        """
        year = int(quarter_date[:4])
        return f"{year-1}{quarter_date[4:]}"

    def _get_current_year(self, quarter_date: str) -> int:
        """
        获取当年年份（根据财报日期定义）

        Args:
            quarter_date: 财报日期 (YYYY-MM-DD)

        Returns:
            当年年份
            - 如果月份是3,6,9，则当年是输入日期年份-1
            - 如果月份是12，则当年就是输入日期年份
        """
        year = int(quarter_date[:4])
        month = int(quarter_date[5:7])

        if month in [3, 6, 9]:
            return year - 1
        elif month == 12:
            return year
        else:
            # 非标准季度月份，抛出异常
            raise ValueError(f"非标准季度月份: {month}，支持的月份: 3, 6, 9, 12")

    def _calculate_single_quarter(self, stock_code: str, report_date: str, conn, field_name: str) -> float:
        """计算单季度数据（可用于EPS、营收等）

        如果field_name是EPS相关字段且查询结果为空，会尝试查询基本每股收益
        """
        year = int(report_date[:4])
        month = int(report_date[5:7])
        cursor = conn.cursor()

        try:
            if month == 3:
                # 一季度直接从数据库读取
                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, report_date))
                result = cursor.fetchone()
                value = result[0] if result and result[0] is not None else None

                # 如果是EPS字段且值为空，尝试使用基本每股收益
                if field_name == 'diluted_eps' and value is None:
                    cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                 (stock_code, report_date))
                    backup_result = cursor.fetchone()
                    if backup_result and backup_result[0] is not None:
                        value = backup_result[0]

            elif month == 6:
                # 二季度 = 中报 - 一季度
                h1_date = f"{year}-06-30"
                q1_date = f"{year}-03-31"

                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, h1_date))
                h1_result = cursor.fetchone()
                h1_val = h1_result[0] if h1_result and h1_result[0] is not None else None

                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, q1_date))
                q1_result = cursor.fetchone()
                q1_val = q1_result[0] if q1_result and q1_result[0] is not None else None

                # 如果是EPS字段且值为空，尝试使用基本每股收益
                if field_name == 'diluted_eps':
                    if h1_val is None:
                        cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                     (stock_code, h1_date))
                        backup_result = cursor.fetchone()
                        if backup_result and backup_result[0] is not None:
                            h1_val = backup_result[0]

                    if q1_val is None:
                        cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                     (stock_code, q1_date))
                        backup_result = cursor.fetchone()
                        if backup_result and backup_result[0] is not None:
                            q1_val = backup_result[0]

                if h1_val is not None and q1_val is not None:
                    value = h1_val - q1_val
                else:
                    value = None

            elif month == 9:
                # 三季度 = 三季报 - 中报
                q3_date = f"{year}-09-30"
                h1_date = f"{year}-06-30"

                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, q3_date))
                q3_result = cursor.fetchone()
                q3_val = q3_result[0] if q3_result and q3_result[0] is not None else None

                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, h1_date))
                h1_result = cursor.fetchone()
                h1_val = h1_result[0] if h1_result and h1_result[0] is not None else None

                # 如果是EPS字段且值为空，尝试使用基本每股收益
                if field_name == 'diluted_eps':
                    if q3_val is None:
                        cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                     (stock_code, q3_date))
                        backup_result = cursor.fetchone()
                        if backup_result and backup_result[0] is not None:
                            q3_val = backup_result[0]

                    if h1_val is None:
                        cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                     (stock_code, h1_date))
                        backup_result = cursor.fetchone()
                        if backup_result and backup_result[0] is not None:
                            h1_val = backup_result[0]

                if q3_val is not None and h1_val is not None:
                    value = q3_val - h1_val
                else:
                    value = None

            else:  # month == 12
                # 四季度 = 年报 - 三季报
                annual_date = f"{year}-12-31"
                q3_date = f"{year}-09-30"

                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, annual_date))
                annual_result = cursor.fetchone()
                annual_val = annual_result[0] if annual_result and annual_result[0] is not None else None

                cursor.execute(f"SELECT {field_name} FROM financial_data WHERE stock_code = %s AND report_date = %s",
                             (stock_code, q3_date))
                q3_result = cursor.fetchone()
                q3_val = q3_result[0] if q3_result and q3_result[0] is not None else None

                # 如果是EPS字段且值为空，尝试使用基本每股收益
                if field_name == 'diluted_eps':
                    if annual_val is None:
                        cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                     (stock_code, annual_date))
                        backup_result = cursor.fetchone()
                        if backup_result and backup_result[0] is not None:
                            annual_val = backup_result[0]

                    if q3_val is None:
                        cursor.execute("SELECT basic_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                     (stock_code, q3_date))
                        backup_result = cursor.fetchone()
                        if backup_result and backup_result[0] is not None:
                            q3_val = backup_result[0]

                if annual_val is not None and q3_val is not None:
                    value = annual_val - q3_val
                else:
                    value = None

        except Exception as e:
            print(f"计算 {stock_code} 单季度数据失败: {e}")
            value = None
        finally:
            cursor.close()

        return float(value) if value is not None else None

    def _get_detailed_raw_data(self, stock_code: str, report_date: str) -> Dict[str, Any]:
        """获取详细的原始数据用于显示（计算增长率所需的原始值）"""
        raw_data = {}

        try:
            conn = self.get_connection()

            # 获取各个时期的日期
            current_quarter = report_date  # 当季
            previous_quarter = self._get_previous_quarter(report_date)  # 上季
            current_year_ago = self._get_year_ago_quarter(report_date)  # 当季去年同期
            previous_year_ago = self._get_year_ago_quarter(previous_quarter)  # 上季去年同期

            # 获取年度数据的时期
            current_year = self._get_current_year(report_date)

            # 1. 获取季度稀释EPS数据（4个值，用于计算2个季度增长率）
            quarter_eps_data = {
                '当季单季稀释EPS': self._calculate_single_quarter(stock_code, current_quarter, conn, 'diluted_eps'),
                '当季去年同期单季稀释EPS': self._calculate_single_quarter(stock_code, current_year_ago, conn, 'diluted_eps'),
                '上季单季稀释EPS': self._calculate_single_quarter(stock_code, previous_quarter, conn, 'diluted_eps'),
                '上季去年同期单季稀释EPS': self._calculate_single_quarter(stock_code, previous_year_ago, conn, 'diluted_eps')
            }
            raw_data.update(quarter_eps_data)

            # 2. 获取季度营收数据（4个值，用于计算2个营收增长率）
            quarter_revenue_data = {
                '当季单季营收': self._calculate_single_quarter(stock_code, current_quarter, conn, 'revenue'),
                '当季去年同期单季营收': self._calculate_single_quarter(stock_code, current_year_ago, conn, 'revenue'),
                '上季单季营收': self._calculate_single_quarter(stock_code, previous_quarter, conn, 'revenue'),
                '上季去年同期单季营收': self._calculate_single_quarter(stock_code, previous_year_ago, conn, 'revenue')
            }
            raw_data.update(quarter_revenue_data)

            # 3. 获取年度稀释EPS数据（4个值，用于计算3个年度增长率）
            year_eps_data = {}
            cursor = conn.cursor()
            for i, year_desc in enumerate(['当年', '上一年', '上上一年', '上上上一年']):
                year = current_year - i
                year_date = f"{year}-12-31"
                try:
                    cursor.execute("SELECT diluted_eps FROM financial_data WHERE stock_code = %s AND report_date = %s",
                                 (stock_code, year_date))
                    result = cursor.fetchone()
                    year_eps_data[f'{year_desc}稀释每股收益'] = result[0] if result else None
                except:
                    year_eps_data[f'{year_desc}稀释每股收益'] = None
            raw_data.update(year_eps_data)

            cursor.close()
            conn.close()

        except Exception as e:
            print(f"获取详细原始数据失败: {e}")

        return raw_data
    
    def format_stock_display(self, stock_data: Dict[str, Any], detailed: bool = False) -> str:
        """格式化股票数据显示"""
        if not stock_data:
            return "无股票数据"
        
        output = []
        output.append("=" * 80)
        output.append("📈 股票EPS评分详情")
        output.append("=" * 80)
        output.append(f"股票代码: {stock_data.get('stock_code', 'N/A')}")
        output.append(f"报告日期: {stock_data.get('report_date', 'N/A')}")
        
        # 增长率信息
        output.append("\n📊 增长率信息")
        output.append("-" * 50)
        growth_fields = [
            ('eps_growth_current', 'eps_growth_last'),  # 2个季度EPS增长率
            ('eps_growth_current_year', 'eps_growth_last_year', 'eps_growth_2year_ago'),  # 3个年度EPS增长率
            ('revenue_growth_current', 'revenue_growth_last')  # 2个季度营收增长率
        ]
        
        output.append("  季度EPS增长率:")
        for field in growth_fields[0]:
            if field in stock_data and stock_data[field] is not None:
                name = self.FIELD_NAME_MAP.get(field, field)
                value = stock_data[field]
                output.append(f"    {name:30}: {value:>8.2f}%")
        
        output.append("  年度EPS增长率:")
        for field in growth_fields[1]:
            if field in stock_data and stock_data[field] is not None:
                name = self.FIELD_NAME_MAP.get(field, field)
                value = stock_data[field]
                output.append(f"    {name:30}: {value:>8.2f}%")
        
        output.append("  季度营收增长率:")
        for field in growth_fields[2]:
            if field in stock_data and stock_data[field] is not None:
                name = self.FIELD_NAME_MAP.get(field, field)
                value = stock_data[field]
                output.append(f"    {name:30}: {value:>8.2f}%")
        
        # 排名信息
        output.append("\n🏆 排名信息")
        output.append("-" * 50)
        rank_fields = ['rank_eps_current', 'rank_eps_last', 'rank_eps_current_year', 
                      'rank_eps_last_year', 'rank_eps_2year_ago', 'rank_revenue_current', 'rank_revenue_last']
        for field in rank_fields:
            if field in stock_data and stock_data[field] is not None:
                name = self.FIELD_NAME_MAP.get(field, field)
                value = stock_data[field]
                output.append(f"  {name:30}: {value:>8.0f}")
        
        # 分数信息
        output.append("\n🎯 分数信息")
        output.append("-" * 50)
        score_fields = ['score_eps_current', 'score_eps_last', 'score_eps_current_year', 
                       'score_eps_last_year', 'score_eps_2year_ago', 'score_revenue_current', 
                       'score_revenue_last', 'score_eps_3year', 'score_revenue']
        for field in score_fields:
            if field in stock_data and stock_data[field] is not None:
                name = self.FIELD_NAME_MAP.get(field, field)
                value = stock_data[field]
                output.append(f"  {name:30}: {value:>8.3f}")
        
        # 最终综合分数
        if 'score_rank_then_weight' in stock_data and stock_data['score_rank_then_weight'] is not None:
            output.append("\n⭐ 最终综合分数")
            output.append("-" * 50)
            value = stock_data['score_rank_then_weight']
            output.append(f"  最终综合分数: {value:>8.3f}")
        
        # 详细模式 - 显示原始数据
        if detailed:
            output.append("\n📋 详细原始数据（用于计算增长率的原始值）")
            output.append("=" * 80)
            
            # 年度稀释EPS原始数据（4个值）
            output.append("📅 年度稀释EPS原始数据（用于计算3个年度增长率）:")
            output.append("-" * 50)
            annual_eps_fields = ['当年稀释每股收益', '上一年稀释每股收益', '上上一年稀释每股收益', '上上上一年稀释每股收益']
            for field in annual_eps_fields:
                if field in stock_data:
                    value = stock_data[field]
                    if value is not None:
                        output.append(f"  {field:<20}: {value:>10.4f}")
                    else:
                        output.append(f"  {field:<20}: {'N/A':>10}")
            
            # 季度稀释EPS原始数据（4个值）
            output.append("\n📈 季度稀释EPS原始数据（用于计算2个季度增长率）:")
            output.append("-" * 50)
            quarterly_eps_fields = ['当季单季稀释EPS', '当季去年同期单季稀释EPS', '上季单季稀释EPS', '上季去年同期单季稀释EPS']
            for field in quarterly_eps_fields:
                if field in stock_data:
                    value = stock_data[field]
                    if value is not None:
                        output.append(f"  {field:<25}: {value:>10.4f}")
                    else:
                        output.append(f"  {field:<25}: {'N/A':>10}")
            
            # 季度营收原始数据（4个值）
            output.append("\n💰 季度营收原始数据（用于计算2个营收增长率）:")
            output.append("-" * 50)
            quarterly_revenue_fields = ['当季单季营收', '当季去年同期单季营收', '上季单季营收', '上季去年同期单季营收']
            for field in quarterly_revenue_fields:
                if field in stock_data:
                    value = stock_data[field]
                    if value is not None:
                        output.append(f"  {field:<25}: {value:>15,.0f} 元")
                    else:
                        output.append(f"  {field:<25}: {'N/A':>15}")
            
            # 增长率计算验证
            output.append("\n🔍 增长率计算验证:")
            output.append("-" * 50)
            self._add_growth_rate_verification(output, stock_data)
        
        return "\n".join(output)
    
    def _add_growth_rate_verification(self, output: List[str], stock_data: Dict[str, Any]):
        """添加增长率计算验证信息"""
        
        # 验证年度EPS增长率
        output.append("  年度EPS增长率验证:")
        annual_verifications = [
            ('当年稀释每股收益', '上一年稀释每股收益', 'eps_growth_current_year', '当年EPS同比增长率'),
            ('上一年稀释每股收益', '上上一年稀释每股收益', 'eps_growth_last_year', '上年EPS同比增长率'),
            ('上上一年稀释每股收益', '上上上一年稀释每股收益', 'eps_growth_2year_ago', '上上年EPS同比增长率')
        ]
        
        for current_field, previous_field, growth_field, desc in annual_verifications:
            current_val = stock_data.get(current_field)
            previous_val = stock_data.get(previous_field)
            system_growth = stock_data.get(growth_field)
            
            if current_val is not None and previous_val is not None and previous_val != 0:
                manual_growth = ((float(current_val) - float(previous_val)) / abs(float(previous_val))) * 100
                if system_growth is not None:
                    diff = abs(manual_growth - float(system_growth))
                    status = "✅" if diff < 0.01 else "❌"
                    output.append(f"    {desc}: 系统 {float(system_growth):>8.2f}% | 手动 {manual_growth:>8.2f}% {status}")
                else:
                    output.append(f"    {desc}: 系统 N/A | 手动 {manual_growth:>8.2f}%")
        
        # 验证季度EPS增长率
        output.append("  季度EPS增长率验证:")
        quarterly_eps_verifications = [
            ('当季单季稀释EPS', '当季去年同期单季稀释EPS', 'eps_growth_current', '当季EPS同比增长率'),
            ('上季单季稀释EPS', '上季去年同期单季稀释EPS', 'eps_growth_last', '上季度EPS同比增长率')
        ]
        
        for current_field, previous_field, growth_field, desc in quarterly_eps_verifications:
            current_val = stock_data.get(current_field)
            previous_val = stock_data.get(previous_field)
            system_growth = stock_data.get(growth_field)
            
            if current_val is not None and previous_val is not None and previous_val != 0:
                manual_growth = ((float(current_val) - float(previous_val)) / abs(float(previous_val))) * 100
                if system_growth is not None:
                    diff = abs(manual_growth - float(system_growth))
                    status = "✅" if diff < 0.01 else "❌"
                    output.append(f"    {desc}: 系统 {float(system_growth):>8.2f}% | 手动 {manual_growth:>8.2f}% {status}")
                else:
                    output.append(f"    {desc}: 系统 N/A | 手动 {manual_growth:>8.2f}%")
        
        # 验证季度营收增长率
        output.append("  季度营收增长率验证:")
        quarterly_revenue_verifications = [
            ('当季单季营收', '当季去年同期单季营收', 'revenue_growth_current', '当季营收同比增长率'),
            ('上季单季营收', '上季去年同期单季营收', 'revenue_growth_last', '上季营收同比增长率')
        ]
        
        for current_field, previous_field, growth_field, desc in quarterly_revenue_verifications:
            current_val = stock_data.get(current_field)
            previous_val = stock_data.get(previous_field)
            system_growth = stock_data.get(growth_field)
            
            if current_val is not None and previous_val is not None and previous_val != 0:
                manual_growth = ((float(current_val) - float(previous_val)) / float(previous_val)) * 100
                if system_growth is not None:
                    diff = abs(manual_growth - float(system_growth))
                    status = "✅" if diff < 0.01 else "❌"
                    output.append(f"    {desc}: 系统 {float(system_growth):>8.2f}% | 手动 {manual_growth:>8.2f}% {status}")
                else:
                    output.append(f"    {desc}: 系统 N/A | 手动 {manual_growth:>8.2f}%")

    def _calculate_growth_rate(self, current: float, previous: float) -> float:
        """
        计算增长率（从eps_batch_calculator.py移植）
        使用统一公式：增长率 = (今年值 - 去年值) / |去年值| * 100%

        Args:
            current: 当前值
            previous: 去年同期值

        Returns:
            增长率（百分比）
        """
        # 处理空值
        if current is None or previous is None:
            return None

        # 特殊情况：去年为0
        if previous == 0:
            if current > 0:
                return 100.0
            elif current < 0:
                return -100.0
            else:
                return 0.0

        # 特殊情况：去年值很小（接近0）
        if abs(previous) < 1e-9:
            if current > 0:
                return 10000.0
            elif current < 0:
                return -10000.0
            else:
                return 0.0

        # 正常计算增长率
        growth_rate = (current - previous) / abs(previous) * 100

        # 限制极端值
        if growth_rate > 10000:
            return 10000.0
        elif growth_rate < -10000:
            return -10000.0

        return round(growth_rate, 2)

    def get_stock_quarter_eps_values(self, stock_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """
        获取股票单季EPS值及同比增长率（优化版：批量查询）

        Returns:
            [{
                'date': '2024-03-31',
                'eps': 0.35,           # 单季EPS
                'yoy_growth': 15.2,    # 单季EPS同比增长率
                'quarter': 'Q1',
                'year': '2024'
            }]
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            # 计算需要查询的年份范围（包括去年同期）
            start_year = int(start_date[:4]) - 1
            end_year = int(end_date[:4])

            # 批量查询所有需要的季度数据
            sql = """
                SELECT report_date, diluted_eps, basic_eps
                FROM financial_data
                WHERE stock_code = %s
                AND YEAR(report_date) BETWEEN %s AND %s
                AND MONTH(report_date) IN (3, 6, 9, 12)
                ORDER BY report_date
            """
            cursor.execute(sql, (stock_code, start_year, end_year))
            all_data = cursor.fetchall()

            # 构建数据字典，方便快速查找
            data_dict = {}
            for row in all_data:
                date_str = row['report_date'].strftime('%Y-%m-%d')
                eps = row['diluted_eps'] if row['diluted_eps'] is not None else row['basic_eps']
                data_dict[date_str] = eps

            # 计算单季EPS和同比增长
            result = []
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')

            current_year = start_dt.year
            start_month = start_dt.month
            start_quarter = (start_month - 1) // 3 + 1

            while True:
                for quarter in range(start_quarter, 5):
                    quarter_months = {1: '03-31', 2: '06-30', 3: '09-30', 4: '12-31'}
                    quarter_date = f"{current_year}-{quarter_months[quarter]}"
                    quarter_dt = datetime.strptime(quarter_date, '%Y-%m-%d')

                    if quarter_dt > end_dt:
                        break

                    if quarter_dt >= start_dt:
                        # 计算单季EPS
                        current_eps = self._calculate_single_quarter_from_dict(
                            quarter_date, data_dict
                        )

                        # 计算去年同期单季EPS
                        last_year_date = f"{current_year - 1}-{quarter_months[quarter]}"
                        last_year_eps = self._calculate_single_quarter_from_dict(
                            last_year_date, data_dict
                        )

                        # 计算同比增长率
                        yoy_growth = self._calculate_growth_rate(current_eps, last_year_eps)

                        if current_eps is not None:
                            quarter_label = {'03': 'Q1', '06': 'Q2', '09': 'Q3', '12': 'Q4'}[quarter_date[5:7]]
                            result.append({
                                'date': quarter_date,
                                'eps': round(current_eps, 4),
                                'yoy_growth': yoy_growth,
                                'quarter': quarter_label,
                                'year': quarter_date[:4]
                            })

                if quarter_dt > end_dt:
                    break
                current_year += 1
                start_quarter = 1

            cursor.close()
            conn.close()
            return result

        except Exception as e:
            print(f"获取单季EPS失败: {e}")
            return []

    def _calculate_single_quarter_from_dict(self, report_date: str, data_dict: Dict[str, float]) -> float:
        """从数据字典计算单季EPS"""
        year = int(report_date[:4])
        month = int(report_date[5:7])

        if month == 3:
            # Q1直接取值
            return data_dict.get(report_date)
        elif month == 6:
            # Q2 = H1 - Q1
            h1_val = data_dict.get(report_date)
            q1_val = data_dict.get(f"{year}-03-31")
            if h1_val is not None and q1_val is not None:
                return h1_val - q1_val
        elif month == 9:
            # Q3 = 9M - H1
            q3_val = data_dict.get(report_date)
            h1_val = data_dict.get(f"{year}-06-30")
            if q3_val is not None and h1_val is not None:
                return q3_val - h1_val
        elif month == 12:
            # Q4 = 年报 - 9M
            annual_val = data_dict.get(report_date)
            q3_val = data_dict.get(f"{year}-09-30")
            if annual_val is not None and q3_val is not None:
                return annual_val - q3_val

        return None

    def get_stock_accumulated_eps_values(self, stock_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """
        获取股票累计EPS值及同比增长率（优化版：批量查询）

        Returns:
            [{
                'date': '2024-03-31',
                'eps': 1.25,           # 累计EPS（财报原始值）
                'yoy_growth': 12.0,    # 累计EPS同比增长率
                'quarter': 'Q1',
                'year': '2024'
            }]
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            # 计算需要查询的年份范围（包括去年同期）
            start_year = int(start_date[:4]) - 1
            end_year = int(end_date[:4])

            # 批量查询所有需要的季度数据
            sql = """
                SELECT report_date, diluted_eps, basic_eps
                FROM financial_data
                WHERE stock_code = %s
                AND YEAR(report_date) BETWEEN %s AND %s
                AND MONTH(report_date) IN (3, 6, 9, 12)
                ORDER BY report_date
            """
            cursor.execute(sql, (stock_code, start_year, end_year))
            all_data = cursor.fetchall()

            # 构建数据字典
            data_dict = {}
            for row in all_data:
                date_str = row['report_date'].strftime('%Y-%m-%d')
                eps = row['diluted_eps'] if row['diluted_eps'] is not None else row['basic_eps']
                data_dict[date_str] = eps

            # 计算累计EPS和同比增长
            result = []
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')

            current_year = start_dt.year
            start_month = start_dt.month
            start_quarter = (start_month - 1) // 3 + 1

            while True:
                for quarter in range(start_quarter, 5):
                    quarter_months = {1: '03-31', 2: '06-30', 3: '09-30', 4: '12-31'}
                    quarter_date = f"{current_year}-{quarter_months[quarter]}"
                    quarter_dt = datetime.strptime(quarter_date, '%Y-%m-%d')

                    if quarter_dt > end_dt:
                        break

                    if quarter_dt >= start_dt:
                        # 获取累计EPS
                        current_eps = data_dict.get(quarter_date)

                        # 获取去年同期累计EPS
                        last_year_date = f"{current_year - 1}-{quarter_months[quarter]}"
                        last_year_eps = data_dict.get(last_year_date)

                        # 计算同比增长率
                        yoy_growth = self._calculate_growth_rate(current_eps, last_year_eps)

                        if current_eps is not None:
                            quarter_label = {'03': 'Q1', '06': 'Q2', '09': 'Q3', '12': 'Q4'}[quarter_date[5:7]]
                            result.append({
                                'date': quarter_date,
                                'eps': round(float(current_eps), 4),
                                'yoy_growth': yoy_growth,
                                'quarter': quarter_label,
                                'year': quarter_date[:4]
                            })

                if quarter_dt > end_dt:
                    break
                current_year += 1
                start_quarter = 1

            cursor.close()
            conn.close()
            return result

        except Exception as e:
            print(f"获取累计EPS失败: {e}")
            return []

    def get_stock_roe_values(self, stock_code: str, start_date: str, end_date: str) -> List[Dict]:
        """
        获取股票加权ROE值及同比增长率（批量查询）

        Args:
            stock_code: 股票代码
            start_date: 开始日期 (YYYY-MM-DD)
            end_date: 结束日期 (YYYY-MM-DD)

        Returns:
            [{
                'date': '2024-03-31',
                'roe': 12.5,           # 加权ROE (%)
                'yoy_growth': 20.5,    # ROE同比增长率 (%)
                'quarter': 'Q1',
                'year': '2024'
            }]
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            # 计算需要查询的年份范围（包括去年同期）
            start_year = int(start_date[:4]) - 1
            end_year = int(end_date[:4])

            # 批量查询所有需要的季度数据
            sql = """
                SELECT report_date, weighted_roe
                FROM financial_data
                WHERE stock_code = %s
                  AND YEAR(report_date) >= %s
                  AND YEAR(report_date) <= %s
                ORDER BY report_date
            """

            cursor.execute(sql, (stock_code, start_year, end_year))
            all_data = cursor.fetchall()

            # 构建日期->ROE的映射
            roe_map = {}
            for row in all_data:
                date_str = row['report_date'].strftime('%Y-%m-%d')
                roe_map[date_str] = float(row['weighted_roe']) if row['weighted_roe'] is not None else None

            # 计算ROE和同比增长
            result = []
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')

            current_year = start_dt.year
            start_month = start_dt.month
            start_quarter = (start_month - 1) // 3 + 1

            while True:
                for quarter in range(start_quarter, 5):
                    quarter_months = {1: '03-31', 2: '06-30', 3: '09-30', 4: '12-31'}
                    quarter_date = f"{current_year}-{quarter_months[quarter]}"
                    quarter_dt = datetime.strptime(quarter_date, '%Y-%m-%d')

                    if quarter_dt > end_dt:
                        break

                    if quarter_dt >= start_dt:
                        # 当前季度ROE
                        current_roe = roe_map.get(quarter_date)

                        # 去年同期ROE
                        last_year_date = f"{current_year - 1}-{quarter_months[quarter]}"
                        last_year_roe = roe_map.get(last_year_date)

                        # 计算同比增长率（百分比增长率，与EPS一致）
                        # ROE从10%增长到12%，增长率 = (12-10)/10 * 100% = 20%
                        yoy_growth = self._calculate_growth_rate(current_roe, last_year_roe)

                        if current_roe is not None:
                            quarter_label = {'03': 'Q1', '06': 'Q2', '09': 'Q3', '12': 'Q4'}[quarter_date[5:7]]
                            result.append({
                                'date': quarter_date,
                                'roe': round(current_roe, 2),
                                'yoy_growth': yoy_growth,
                                'quarter': quarter_label,
                                'year': quarter_date[:4]
                            })

                if quarter_dt > end_dt:
                    break
                current_year += 1
                start_quarter = 1

            cursor.close()
            conn.close()
            return result

        except Exception as e:
            print(f"获取ROE数据失败: {e}")
            return []

# ===== 新增：前端API支持函数 =====
def normalize_for_frontend(stock_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    将查询结果转换为前端友好的结构
    返回格式：{growth_info: [], rank_info: [], score_info: [], detail_raw: []}
    """
    if not stock_data:
        return {}

    # 7个增长率字段
    growth_keys = [
        'eps_growth_current', 'eps_growth_last',
        'eps_growth_current_year', 'eps_growth_last_year', 'eps_growth_2year_ago',
        'revenue_growth_current', 'revenue_growth_last'
    ]
    
    # 7个排名字段
    rank_keys = [
        'rank_eps_current', 'rank_eps_last',
        'rank_eps_current_year', 'rank_eps_last_year', 'rank_eps_2year_ago',
        'rank_revenue_current', 'rank_revenue_last'
    ]
    
    # 10个分数字段
    score_keys = [
        'score_eps_current', 'score_eps_last',
        'score_eps_current_year', 'score_eps_last_year', 'score_eps_2year_ago',
        'score_revenue_current', 'score_revenue_last',
        'score_eps_3year', 'score_revenue',
        'score_rank_then_weight'
    ]

    # 详细原始值字段
    detail_keys = [
        '当年稀释每股收益', '上一年稀释每股收益', '上上一年稀释每股收益', '上上上一年稀释每股收益',
        '当季单季稀释EPS', '当季去年同期单季稀释EPS', '上季单季稀释EPS', '上季去年同期单季稀释EPS',
        '当季单季营收', '当季去年同期单季营收', '上季单季营收', '上季去年同期单季营收',
        'basic_eps', 'diluted_eps', 'revenue', 'fiscal_year', 'company_name'
    ]

    # 使用现有的字段名称映射
    name_map = EPSStockQuery.FIELD_NAME_MAP

    # 构建前端数据结构
    growth_info = [
        {'key': k, 'name': name_map.get(k, k), 'value': stock_data.get(k)}
        for k in growth_keys if k in stock_data and stock_data[k] is not None
    ]
    
    rank_info = [
        {'key': k, 'name': name_map.get(k, k), 'value': stock_data.get(k)}
        for k in rank_keys if k in stock_data and stock_data[k] is not None
    ]
    
    # 添加综合指标的排名查询
    try:
        query_tool = EPSStockQuery()
        report_date = stock_data.get('report_date')
        
        # 为近三年EPS综合分数添加排名
        if 'score_eps_3year' in stock_data and stock_data['score_eps_3year'] is not None:
            eps_3year_rank = query_tool.get_score_rank('score_eps_3year', stock_data['score_eps_3year'], report_date)
            if eps_3year_rank:
                rank_info.append({
                    'key': 'rank_eps_3year',
                    'name': '近三年EPS综合分排名',
                    'value': eps_3year_rank
                })
        
        # 为营收综合分数添加排名
        if 'score_revenue' in stock_data and stock_data['score_revenue'] is not None:
            revenue_rank = query_tool.get_score_rank('score_revenue', stock_data['score_revenue'], report_date)
            if revenue_rank:
                rank_info.append({
                    'key': 'rank_revenue',
                    'name': '营收综合分排名',
                    'value': revenue_rank
                })
        
        # 为EPS综合评分添加排名
        if 'score_rank_then_weight' in stock_data and stock_data['score_rank_then_weight'] is not None:
            eps_total_rank = query_tool.get_score_rank('score_rank_then_weight', stock_data['score_rank_then_weight'], report_date)
            if eps_total_rank:
                rank_info.append({
                    'key': 'rank_eps_total',
                    'name': 'EPS综合评分排名',
                    'value': eps_total_rank
                })
                
    except Exception as e:
        print(f"添加综合指标排名时出错: {e}")
        # 如果排名查询失败，继续使用原有数据
    
    score_info = []
    for k in score_keys:
        if k in stock_data and stock_data[k] is not None:
            # 最终综合分数用特殊标识便于前端高亮
            if k == 'score_rank_then_weight':
                score_info.append({
                    'key': 'eps_total_score',
                    'name': 'EPS综合分',
                    'value': stock_data[k]
                })
            else:
                score_info.append({
                    'key': k,
                    'name': name_map.get(k, k),
                    'value': stock_data[k]
                })
    
    detail_raw = [
        {'key': k, 'name': name_map.get(k, k), 'value': stock_data.get(k)}
        for k in detail_keys if k in stock_data and stock_data[k] is not None
    ]

    return {
        'stock_code': stock_data.get('stock_code'),
        'report_date': stock_data.get('report_date'),
        'stock_name': stock_data.get('company_name'),
        'growth_info': growth_info,
        'rank_info': rank_info,
        'score_info': score_info,
        'detail_raw': detail_raw
    }

def analyze_eps_for_stock(stock_code: str, report_date: Optional[str] = None, 
                         detailed: bool = False, for_frontend: bool = True) -> Dict[str, Any]:
    """
    供后端API调用的函数
    """
    query_tool = EPSStockQuery()
    data = query_tool.query_stock_eps_data(stock_code=stock_code, report_date=report_date, detailed=detailed)
    
    if not data:
        return {}
    
    if for_frontend:
        return normalize_for_frontend(data)
    else:
        return data

def main():
    """主函数，命令行接口"""
    parser = argparse.ArgumentParser(description='EPS股票查询工具')
    parser.add_argument('--stock_code', type=str, help='股票代码')
    parser.add_argument('--report_date', type=str, help='财报日期(YYYY-MM-DD)')
    parser.add_argument('--detailed', action='store_true', help='显示详细信息')
    parser.add_argument('--json', action='store_true', help='以JSON格式输出')
    parser.add_argument('--frontend', action='store_true', help='输出前端友好结构')
    
    args = parser.parse_args()
    
    # 日期格式转换：支持YYYYMMDD和YYYY-MM-DD两种格式
    report_date = args.report_date
    if report_date and len(report_date) == 8 and report_date.isdigit():
        # 转换YYYYMMDD为YYYY-MM-DD格式
        report_date = f"{report_date[:4]}-{report_date[4:6]}-{report_date[6:8]}"
        print(f"日期格式转换: {args.report_date} -> {report_date}")
    
    # 创建查询器
    query_tool = EPSStockQuery()
    
    if args.stock_code:
        # 查询单只股票
        stock_data = query_tool.query_stock_eps_data(
            stock_code=args.stock_code,
            report_date=report_date,
            detailed=args.detailed
        )
        
        if stock_data:
            if args.json:
                # JSON输出模式
                if args.frontend:
                    result = normalize_for_frontend(stock_data)
                    print(json.dumps(result, ensure_ascii=False, default=json_serial))
                else:
                    print(json.dumps(stock_data, ensure_ascii=False, default=json_serial))
            else:
                # 原有的文本显示模式
                result = query_tool.format_stock_display(stock_data, detailed=args.detailed)
                print(result)
        else:
            if args.json:
                print(json.dumps({}))
            else:
                print(f"未找到股票 {args.stock_code} 的数据")
    else:
        print("请提供股票代码参数: --stock_code")

if __name__ == "__main__":
    main()
