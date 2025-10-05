"""
市场平均增长率统计分析器（API专用版本）
用于支持EPS基本面分析页面的成长性分析功能
"""

import mysql.connector
from mysql.connector import pooling
import pandas as pd
import numpy as np

from pathlib import Path
import sys

# 添加数据库配置路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from database.database_config_manager import DatabaseConfigManager
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
import warnings
import json

# 抑制警告
warnings.filterwarnings('ignore')

class MarketGrowthAnalyzer:
    """市场平均增长率分析器（API专用版本）"""

    def __init__(self, pool_size: int = 5):
        """初始化分析器"""
        self.pool_size = pool_size
        self.connection_pool = None
        self._init_connection_pool()

    def _init_connection_pool(self):
        """初始化数据库连接池"""
        try:
            config = self._read_config()

            self.connection_pool = pooling.MySQLConnectionPool(
                pool_name="market_growth_pool",
                pool_size=self.pool_size,
                host=config['host'],
                port=config['port'],
                user=config['user'],
                password=config['password'],
                database=config['database'],
                charset=config['charset']
            )
            print(f"市场分析连接池创建成功，池大小: {self.pool_size}")
        except Exception as e:
            print(f"创建市场分析连接池失败: {e}")

    def _read_config(self) -> Dict:
        """读取数据库配置"""
        config_manager = DatabaseConfigManager()
        config = config_manager.get_database_config()
        return config

    def get_connection(self):
        """从连接池获取数据库连接"""
        if self.connection_pool is None:
            raise Exception("数据库连接池未初始化")
        return self.connection_pool.get_connection()

    def _get_previous_quarter(self, report_date: str) -> Optional[str]:
        """获取前一季度日期"""
        try:
            dt = datetime.strptime(report_date, '%Y-%m-%d')

            if dt.month == 3:  # Q1 -> 前年Q4
                return f"{dt.year - 1}-12-31"
            elif dt.month == 6:  # Q2 -> Q1
                return f"{dt.year}-03-31"
            elif dt.month == 9:  # Q3 -> Q2
                return f"{dt.year}-06-30"
            elif dt.month == 12:  # Q4 -> Q3
                return f"{dt.year}-09-30"
            else:
                return None
        except:
            return None

    def _calculate_single_quarter(self, stock_code: str, report_date: str, field_name: str) -> float:
        """计算单季度数据（EPS、营收等）"""
        year = int(report_date[:4])
        month = int(report_date[5:7])

        conn = self.get_connection()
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

                if annual_val is not None and q3_val is not None:
                    value = annual_val - q3_val
                else:
                    value = None

        except Exception as e:
            print(f"计算 {stock_code} 单季度数据失败: {e}")
            value = None
        finally:
            cursor.close()
            conn.close()

        return float(value) if value is not None else None

    def _calculate_quarter_eps_growth(self, quarter_date: str) -> Tuple[float, int]:
        """计算单个季度的EPS平均增长率（当季单季同比）"""
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            # 获取去年同期日期
            report_dt = datetime.strptime(quarter_date, '%Y-%m-%d')
            last_year_date = report_dt.replace(year=report_dt.year - 1).strftime('%Y-%m-%d')

            # 获取所有有数据的股票
            cursor.execute("""
                SELECT DISTINCT stock_code
                FROM financial_data
                WHERE report_date IN (%s, %s) AND diluted_eps IS NOT NULL
            """, (quarter_date, last_year_date))

            stocks = [row[0] for row in cursor.fetchall()]

            if not stocks:
                return 0.0, 0

            # 计算每只股票的单季增长率
            growth_rates = []
            for stock_code in stocks:
                try:
                    # 计算当期单季EPS
                    current_single = self._calculate_single_quarter(stock_code, quarter_date, 'diluted_eps')

                    # 计算去年同期单季EPS
                    last_year_single = self._calculate_single_quarter(stock_code, last_year_date, 'diluted_eps')

                    if current_single is not None and last_year_single is not None and last_year_single != 0:
                        growth_rate = ((current_single - last_year_single) / abs(last_year_single)) * 100
                        growth_rates.append(growth_rate)

                except Exception as e:
                    continue

            median_growth = np.median(growth_rates) if growth_rates else 0.0
            stock_count = len(growth_rates)

            print(f"✅ {quarter_date} 单季EPS增长率中位数: {median_growth:.2f}% (股票数: {stock_count})")
            return (median_growth, stock_count)

        except Exception as e:
            print(f"❌ 计算 {quarter_date} 单季EPS增长率失败: {e}")
            return 0.0, 0
        finally:
            if conn:
                conn.close()

    def _calculate_quarter_revenue_growth(self, quarter_date: str) -> Tuple[float, int]:
        """计算季度营收平均增长率"""
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            # 获取去年同期日期
            report_dt = datetime.strptime(quarter_date, '%Y-%m-%d')
            last_year_date = report_dt.replace(year=report_dt.year - 1).strftime('%Y-%m-%d')

            # 获取所有有数据的股票
            cursor.execute("""
                SELECT DISTINCT stock_code
                FROM financial_data
                WHERE report_date IN (%s, %s) AND revenue IS NOT NULL
            """, (quarter_date, last_year_date))

            stocks = [row[0] for row in cursor.fetchall()]

            if not stocks:
                return 0.0, 0

            # 计算每只股票的单季增长率
            growth_rates = []
            for stock_code in stocks:
                try:
                    # 计算当期单季营收
                    current_single = self._calculate_single_quarter(stock_code, quarter_date, 'revenue')

                    # 计算去年同期单季营收
                    last_year_single = self._calculate_single_quarter(stock_code, last_year_date, 'revenue')

                    if current_single is not None and last_year_single is not None and last_year_single != 0:
                        growth_rate = ((current_single - last_year_single) / abs(last_year_single)) * 100
                        growth_rates.append(growth_rate)

                except Exception as e:
                    continue

            median_growth = np.median(growth_rates) if growth_rates else 0.0
            stock_count = len(growth_rates)

            print(f"✅ {quarter_date} 单季营收增长率中位数: {median_growth:.2f}% (股票数: {stock_count})")
            return (median_growth, stock_count)

        except Exception as e:
            print(f"❌ 计算 {quarter_date} 单季营收增长率失败: {e}")
            return 0.0, 0
        finally:
            if conn:
                conn.close()

    def get_market_data_from_db(self, start_date: str, end_date: str, growth_type: int = 1) -> List[Dict]:
        """
        从数据库获取市场数据

        Args:
            start_date: 开始日期
            end_date: 结束日期
            growth_type: 1=EPS增长率, 3=营收增长率

        Returns:
            市场数据列表
        """
        conn = None
        try:
            conn = self.get_connection()

            if growth_type == 1:  # EPS增长率
                field_name = 'eps_growth_median'
                count_field = 'eps_growth_stock_count'
            else:  # 营收增长率
                field_name = 'revenue_growth_median'
                count_field = 'revenue_growth_stock_count'

            sql = f"""
            SELECT report_date, {field_name} as median_growth, {count_field} as stock_count
            FROM market_analysis
            WHERE report_date BETWEEN %s AND %s
            AND {field_name} IS NOT NULL
            ORDER BY report_date
            """

            df = pd.read_sql(sql, conn, params=(start_date, end_date))

            if len(df) == 0:
                print(f"数据库中没有找到 {start_date} 到 {end_date} 的市场数据")
                return []

            # 转换为需要的格式
            result = []
            for _, row in df.iterrows():
                result.append({
                    'report_date': row['report_date'].strftime('%Y-%m-%d'),
                    'median_growth': float(row['median_growth']),
                    'stock_count': int(row['stock_count'])
                })

            print(f"✅ 从数据库获取到 {len(result)} 条市场数据")
            return result

        except Exception as e:
            print(f"❌ 从数据库获取市场数据失败: {e}")
            return []
        finally:
            if conn:
                conn.close()

    def analyze_stock_vs_market_growth(self, stock_code: str, start_date: str,
                                     end_date: str, growth_type: str = 'quarter') -> Dict[str, Any]:
        """
        分析股票相对于市场的增长表现（API专用方法）

        Args:
            stock_code: 股票代码
            start_date: 开始日期
            end_date: 结束日期
            growth_type: 增长类型 'quarter'=季度

        Returns:
            分析结果字典
        """
        try:
            # 获取市场数据
            market_data = self.get_market_data_from_db(start_date, end_date, growth_type=1)

            if not market_data:
                return {
                    'success': False,
                    'message': '没有找到市场数据',
                    'stock_growth_trend': [],
                    'market_growth_trend': []
                }

            # 获取股票的EPS数据
            stock_growth_trend = []
            conn = self.get_connection()

            for market_item in market_data:
                report_date = market_item['report_date']

                try:
                    # 获取股票当期和去年同期的EPS数据
                    current_eps = self._calculate_single_quarter(stock_code, report_date, 'diluted_eps')

                    # 获取去年同期
                    report_dt = datetime.strptime(report_date, '%Y-%m-%d')
                    last_year_date = report_dt.replace(year=report_dt.year - 1).strftime('%Y-%m-%d')
                    last_year_eps = self._calculate_single_quarter(stock_code, last_year_date, 'diluted_eps')

                    # 计算增长率
                    if current_eps is not None and last_year_eps is not None and last_year_eps != 0:
                        growth_rate = ((current_eps - last_year_eps) / abs(last_year_eps)) * 100
                        stock_growth_trend.append({
                            'date': report_date,
                            'growth': round(growth_rate, 2)
                        })

                except Exception as e:
                    print(f"计算股票 {stock_code} 在 {report_date} 的增长率失败: {e}")
                    continue

            conn.close()

            # 格式化市场数据
            market_growth_trend = [
                {
                    'date': item['report_date'],
                    'growth': round(item['median_growth'], 2)
                }
                for item in market_data
            ]

            return {
                'success': True,
                'stock_code': stock_code,
                'date_range': {'start': start_date, 'end': end_date},
                'stock_growth_trend': stock_growth_trend,
                'market_growth_trend': market_growth_trend
            }

        except Exception as e:
            print(f"分析股票vs市场增长失败: {e}")
            return {
                'success': False,
                'message': f'分析失败: {str(e)}',
                'stock_growth_trend': [],
                'market_growth_trend': []
            }