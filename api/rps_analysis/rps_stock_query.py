#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RPS股票查询工具
用于查询单只股票的RPS涨幅、排名、分数以及行业排名信息

功能特性：
1. 查询指定股票在指定周期的RPS数据
2. 支持查询股票在所属申万二级行业中的排名
3. 支持查询综合排名信息
4. 灵活的参数配置

作者：Claude Code
创建日期：2025-09-28
"""

import sys
import argparse
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import pandas as pd

# Windows终端UTF-8编码支持
if sys.platform == 'win32':
    try:
        import codecs
        if hasattr(sys.stdout, 'buffer'):
            sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
            sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
        elif hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass  # 忽略编码设置错误

# 添加项目路径
current_dir = Path(__file__).parent  # api/rps_analysis/
api_dir = current_dir.parent  # api/
project_root = api_dir.parent  # project root
database_path = project_root / 'src' / 'database'

sys.path.insert(0, str(project_root))
sys.path.insert(0, str(database_path))
sys.path.insert(0, str(api_dir / 'database'))

from database_config_manager import DatabaseConfigManager

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# RPS计算周期
AVAILABLE_PERIODS = [5, 10, 24, 40, 60, 120, 240]

class RPSStockQuery:
    """RPS股票查询器"""

    def __init__(self, date: Optional[str] = None):
        """
        初始化查询器

        Args:
            date: 查询日期，格式YYYY-MM-DD，默认为最新日期
        """
        self.date = date
        self.db_config = self._get_db_config()

        # 如果未指定日期，查找最新日期
        if not self.date:
            self.date = self._get_latest_date()

        logger.info(f"📅 查询日期: {self.date}")

    def _get_db_config(self) -> Dict[str, Any]:
        """获取数据库配置"""
        config_manager = DatabaseConfigManager()
        return config_manager.get_current_config()

    def _get_latest_date(self) -> str:
        """获取最新的RPS计算日期"""
        import pymysql

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT MAX(calculation_date) as latest_date
                FROM rps_rankings
                WHERE record_type = 'stock'
            """)
            result = cursor.fetchone()
            latest_date = result[0]

            if not latest_date:
                raise ValueError("数据库中没有RPS数据")

            return latest_date.strftime('%Y-%m-%d')

        finally:
            conn.close()

    def get_stock_basic_info(self, stock_code: str, market: Optional[str] = None) -> Optional[Dict]:
        """获取股票基本信息"""
        import pymysql

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            if market:
                # 指定了市场
                sql = """
                    SELECT stock_code, stock_name, market, sw_level2
                    FROM stock_basic_info
                    WHERE stock_code = %s AND market = %s
                """
                cursor.execute(sql, (stock_code, market))
            else:
                # 未指定市场，自动查找
                sql = """
                    SELECT stock_code, stock_name, market, sw_level2
                    FROM stock_basic_info
                    WHERE stock_code = %s
                """
                cursor.execute(sql, (stock_code,))

            result = cursor.fetchone()
            return result

        finally:
            conn.close()

    def get_stock_rps_data(self, stock_code: str, market: str, periods: Optional[List[int]] = None) -> Optional[Dict]:
        """获取股票RPS数据"""
        import pymysql

        if periods is None:
            periods = AVAILABLE_PERIODS

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            sql = """
                SELECT stock_code, market, calculation_date,
                       rps_5d, rps_10d, rps_24d, rps_40d, rps_60d, rps_120d, rps_240d,
                       rank_5d, rank_10d, rank_24d, rank_40d, rank_60d, rank_120d, rank_240d,
                       score_5d, score_10d, score_24d, score_40d, score_60d, score_120d, score_240d,
                       rps_composite
                FROM rps_rankings
                WHERE stock_code = %s AND market = %s AND calculation_date = %s AND record_type = 'stock'
            """

            cursor.execute(sql, (stock_code, market, self.date))
            result = cursor.fetchone()
            return result

        finally:
            conn.close()

    def get_industry_rps_data(self, industry_name: str, periods: Optional[List[int]] = None) -> Optional[Dict]:
        """获取行业RPS数据"""
        import pymysql

        if periods is None:
            periods = AVAILABLE_PERIODS

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            sql = """
                SELECT stock_code, industry_name, calculation_date,
                       rps_5d, rps_10d, rps_24d, rps_40d, rps_60d, rps_120d, rps_240d,
                       rank_5d, rank_10d, rank_24d, rank_40d, rank_60d, rank_120d, rank_240d,
                       score_5d, score_10d, score_24d, score_40d, score_60d, score_120d, score_240d,
                       rps_composite, constituent_count
                FROM rps_rankings
                WHERE industry_name = %s AND calculation_date = %s AND record_type = 'industry'
            """

            cursor.execute(sql, (industry_name, self.date))
            result = cursor.fetchone()
            return result

        finally:
            conn.close()

    def _get_total_industries_count(self) -> int:
        """获取申万二级行业总数"""
        import pymysql

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor()

            # 统计申万二级行业总数（从stock_basic_info表中统计不重复的sw_level2）
            sql = """
                SELECT COUNT(DISTINCT sw_level2) as total_count
                FROM stock_basic_info
                WHERE sw_level2 IS NOT NULL AND sw_level2 != ''
            """

            cursor.execute(sql)
            result = cursor.fetchone()
            return result[0] if result else 0

        finally:
            conn.close()

    def get_industry_stock_ranking(self, stock_code: str, market: str, industry_name: str,
                                 periods: Optional[List[int]] = None) -> Dict[int, Dict]:
        """获取股票在所属行业中的排名"""
        import pymysql

        if periods is None:
            periods = AVAILABLE_PERIODS

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            industry_rankings = {}

            for period in periods:
                # 获取同行业所有股票的RPS数据
                sql = f"""
                    SELECT r.stock_code, r.rps_{period}d, r.rank_{period}d, r.score_{period}d, s.stock_name
                    FROM rps_rankings r
                    INNER JOIN stock_basic_info s ON r.stock_code = s.stock_code AND r.market = s.market
                    WHERE s.sw_level2 = %s AND r.calculation_date = %s AND r.record_type = 'stock'
                      AND r.rps_{period}d IS NOT NULL
                    ORDER BY r.rps_{period}d DESC
                """

                cursor.execute(sql, (industry_name, self.date))
                industry_stocks = cursor.fetchall()

                # 找到目标股票的行业排名
                industry_rank = None
                total_industry_stocks = len(industry_stocks)

                for idx, stock in enumerate(industry_stocks, 1):
                    if stock['stock_code'] == stock_code:
                        industry_rank = idx
                        break

                industry_rankings[period] = {
                    'industry_rank': industry_rank,
                    'total_industry_stocks': total_industry_stocks,
                    'industry_percentile': round((1 - (industry_rank - 1) / total_industry_stocks) * 100, 1) if industry_rank else None
                }

            return industry_rankings

        finally:
            conn.close()

    def format_output(self, stock_info: Dict, stock_rps: Dict, industry_rps: Optional[Dict],
                     industry_rankings: Optional[Dict], periods: List[int],
                     show_composite: bool) -> str:
        """格式化输出结果"""
        output_lines = []

        # 股票基本信息
        output_lines.append("=" * 80)
        output_lines.append(f"📊 股票RPS查询结果")
        output_lines.append("=" * 80)
        output_lines.append(f"🏷️  股票信息: {stock_info['stock_code']}.{stock_info['market']} - {stock_info['stock_name']}")
        output_lines.append(f"🏭 所属行业: {stock_info.get('sw_level2', '未知')}")
        output_lines.append(f"📅 数据日期: {self.date}")
        output_lines.append("")

        # RPS数据表格
        output_lines.append("📈 股票RPS数据:")
        output_lines.append("-" * 80)
        output_lines.append(f"{'周期':<8} {'RPS涨幅':<12} {'全市场排名':<12} {'全市场评分':<12} {'行业排名':<12} {'行业评分':<12}")
        output_lines.append("-" * 80)

        for period in periods:
            rps_val = stock_rps.get(f'rps_{period}d')
            rank_val = stock_rps.get(f'rank_{period}d')
            score_val = stock_rps.get(f'score_{period}d')

            # 格式化RPS涨幅
            rps_str = f"{rps_val:+.2f}%" if rps_val is not None else "N/A"
            rank_str = f"{rank_val}" if rank_val is not None else "N/A"
            score_str = f"{score_val:.1f}" if score_val is not None else "N/A"

            # 行业排名信息
            if industry_rankings and period in industry_rankings:
                industry_rank = industry_rankings[period]['industry_rank']
                total_industry = industry_rankings[period]['total_industry_stocks']
                industry_percentile = industry_rankings[period]['industry_percentile']

                industry_rank_str = f"{industry_rank}/{total_industry}" if industry_rank else "N/A"
                industry_score_str = f"{industry_percentile:.1f}" if industry_percentile else "N/A"
            else:
                industry_rank_str = "N/A"
                industry_score_str = "N/A"

            output_lines.append(f"{period}日{'':<4} {rps_str:<12} {rank_str:<12} {score_str:<12} {industry_rank_str:<12} {industry_score_str:<12}")

        # 综合评分
        if show_composite:
            composite = stock_rps.get('rps_composite')
            if composite is not None:
                output_lines.append("-" * 80)
                output_lines.append(f"🎯 综合评分: {composite:.1f}")

        # 行业RPS信息
        if industry_rps:
            output_lines.append("")
            output_lines.append("🏭 所属行业RPS表现:")
            output_lines.append("-" * 60)
            output_lines.append(f"行业名称: {industry_rps['industry_name']}")
            output_lines.append(f"成分股数: {industry_rps['constituent_count']}只")
            output_lines.append("")

            output_lines.append(f"{'周期':<8} {'行业RPS':<12} {'行业排名':<12} {'行业评分':<12}")
            output_lines.append("-" * 45)

            for period in periods:
                industry_rps_val = industry_rps.get(f'rps_{period}d')
                industry_rank_val = industry_rps.get(f'rank_{period}d')
                industry_score_val = industry_rps.get(f'score_{period}d')

                industry_rps_str = f"{industry_rps_val:+.2f}%" if industry_rps_val is not None else "N/A"
                industry_rank_str = f"{industry_rank_val}" if industry_rank_val is not None else "N/A"
                industry_score_str = f"{industry_score_val:.1f}" if industry_score_val is not None else "N/A"

                output_lines.append(f"{period}日{'':<4} {industry_rps_str:<12} {industry_rank_str:<12} {industry_score_str:<12}")

            if show_composite:
                industry_composite = industry_rps.get('rps_composite')
                if industry_composite is not None:
                    output_lines.append("-" * 45)
                    output_lines.append(f"行业综合评分: {industry_composite:.1f}")

        output_lines.append("")
        output_lines.append("=" * 80)

        return "\n".join(output_lines)

    def query_stock_rps(self, stock_code: str, market: Optional[str] = None,
                       periods: Optional[List[int]] = None, show_industry: bool = False,
                       show_composite: bool = False) -> str:
        """
        查询股票RPS信息

        Args:
            stock_code: 股票代码
            market: 市场（SH/SZ），可选，不指定则自动查找
            periods: 查询的周期列表，默认查询所有周期
            show_industry: 是否显示行业排名信息
            show_composite: 是否显示综合评分

        Returns:
            格式化的查询结果字符串
        """
        # 获取股票基本信息
        stock_info = self.get_stock_basic_info(stock_code, market)
        if not stock_info:
            if market:
                return f"❌ 未找到股票: {stock_code}.{market}"
            else:
                return f"❌ 未找到股票: {stock_code}，请指定市场(SH/SZ)"

        # 获取股票RPS数据
        stock_rps = self.get_stock_rps_data(stock_info['stock_code'], stock_info['market'], periods)
        if not stock_rps:
            return f"❌ 未找到股票 {stock_info['stock_code']}.{stock_info['market']} 在 {self.date} 的RPS数据"

        # 设置查询周期
        if periods is None:
            periods = AVAILABLE_PERIODS

        # 获取行业信息
        industry_rps = None
        industry_rankings = None

        if show_industry and stock_info.get('sw_level2'):
            industry_name = stock_info['sw_level2']

            # 获取行业RPS数据
            industry_rps = self.get_industry_rps_data(industry_name, periods)

            # 获取行业内排名
            industry_rankings = self.get_industry_stock_ranking(
                stock_info['stock_code'], stock_info['market'], industry_name, periods
            )

        # 格式化输出
        return self.format_output(
            stock_info, stock_rps, industry_rps, industry_rankings,
            periods, show_composite
        )

    def get_stock_kline_history(self, stock_code: str, market: str,
                                period: int = 120, limit: int = 250) -> List[Dict]:
        """
        获取股票K线历史数据

        Args:
            stock_code: 股票代码
            market: 市场（SH/SZ）
            period: RPS周期（用于计算起始日期）
            limit: 返回的数据条数，默认250条

        Returns:
            K线数据列表，每条包含：trade_date, close_price, high_price, low_price
        """
        import pymysql

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            # 获取K线数据，按日期倒序，取最近limit条
            sql = """
                SELECT
                    trade_date,
                    close_price,
                    high_price,
                    low_price,
                    open_price,
                    volume
                FROM market_data
                WHERE stock_code = %s AND market = %s
                    AND close_price IS NOT NULL
                ORDER BY trade_date DESC
                LIMIT %s
            """

            cursor.execute(sql, (stock_code, market, limit))
            results = cursor.fetchall()

            # 反转顺序，使其按日期正序
            kline_data = []
            for row in reversed(results):
                kline_data.append({
                    'trade_date': row['trade_date'].strftime('%Y-%m-%d'),
                    'close_price': float(row['close_price']) if row['close_price'] else None,
                    'high_price': float(row['high_price']) if row['high_price'] else None,
                    'low_price': float(row['low_price']) if row['low_price'] else None,
                    'open_price': float(row['open_price']) if row['open_price'] else None,
                    'volume': float(row['volume']) if row['volume'] else None
                })

            return kline_data

        finally:
            conn.close()

    def get_stock_rps_history(self, stock_code: str, market: str,
                             period: int, limit: int = 250) -> List[Dict]:
        """
        获取股票RPS历史趋势数据

        Args:
            stock_code: 股票代码
            market: 市场（SH/SZ）
            period: RPS周期（5/10/24/40/60/120/240）
            limit: 返回的数据条数，默认250条

        Returns:
            RPS历史数据列表，每条包含：calculation_date, rps_value, rank_position, rps_score
        """
        import pymysql

        if period not in AVAILABLE_PERIODS:
            raise ValueError(f"无效的RPS周期: {period}，可用周期: {AVAILABLE_PERIODS}")

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            # 获取RPS历史数据
            sql = f"""
                SELECT
                    calculation_date,
                    rps_{period}d as rps_value,
                    rank_{period}d as rank_position,
                    score_{period}d as rps_score
                FROM rps_rankings
                WHERE stock_code = %s AND market = %s
                    AND record_type = 'stock'
                    AND rps_{period}d IS NOT NULL
                ORDER BY calculation_date DESC
                LIMIT %s
            """

            cursor.execute(sql, (stock_code, market, limit))
            results = cursor.fetchall()

            # 反转顺序，使其按日期正序
            rps_history = []
            for row in reversed(results):
                rps_history.append({
                    'calculation_date': row['calculation_date'].strftime('%Y-%m-%d'),
                    'rps_value': float(row['rps_value']) if row['rps_value'] else None,
                    'rank_position': int(row['rank_position']) if row['rank_position'] else None,
                    'rps_score': float(row['rps_score']) if row['rps_score'] else None
                })

            return rps_history

        finally:
            conn.close()

    def get_industry_rps_history(self, industry_name: str,
                                 period: int, limit: int = 250) -> List[Dict]:
        """
        获取行业RPS历史趋势数据

        Args:
            industry_name: 行业名称（申万二级行业）
            period: RPS周期（5/10/24/40/60/120/240）
            limit: 返回的数据条数，默认250条

        Returns:
            行业RPS历史数据列表，每条包含：calculation_date, rps_value, rank_position, rps_score
        """
        import pymysql

        if period not in AVAILABLE_PERIODS:
            raise ValueError(f"无效的RPS周期: {period}，可用周期: {AVAILABLE_PERIODS}")

        conn = pymysql.connect(
            host=self.db_config['host'],
            port=int(self.db_config['port']),
            user=self.db_config['user'],
            password=self.db_config['password'],
            database=self.db_config['database'],
            charset='utf8mb4'
        )

        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)

            # 获取行业RPS历史数据
            sql = f"""
                SELECT
                    calculation_date,
                    rps_{period}d as rps_value,
                    rank_{period}d as rank_position,
                    score_{period}d as rps_score,
                    constituent_count
                FROM rps_rankings
                WHERE industry_name = %s
                    AND record_type = 'industry'
                    AND rps_{period}d IS NOT NULL
                ORDER BY calculation_date DESC
                LIMIT %s
            """

            cursor.execute(sql, (industry_name, limit))
            results = cursor.fetchall()

            # 反转顺序，使其按日期正序
            industry_rps_history = []
            for row in reversed(results):
                industry_rps_history.append({
                    'calculation_date': row['calculation_date'].strftime('%Y-%m-%d'),
                    'rps_value': float(row['rps_value']) if row['rps_value'] else None,
                    'rank_position': int(row['rank_position']) if row['rank_position'] else None,
                    'rps_score': float(row['rps_score']) if row['rps_score'] else None,
                    'constituent_count': int(row['constituent_count']) if row['constituent_count'] else None
                })

            return industry_rps_history

        finally:
            conn.close()

    def query_stock_rps_analysis(self, stock_code: str, market: str,
                                 period: Optional[str] = None,
                                 calculation_date: Optional[str] = None) -> Optional[Dict]:
        """
        综合RPS分析查询 - 供API调用
        返回小程序强度分析页面所需的所有数据

        Args:
            stock_code: 股票代码
            market: 市场（SH/SZ）
            period: 指定周期字段名（如'rps_120'），不指定则返回所有周期
            calculation_date: 计算日期，不指定则使用最新日期

        Returns:
            包含以下数据的字典：
            - stock_info: 股票基本信息
            - current_rps: 当前RPS数据（单周期或所有周期）
            - industry_info: 行业信息
            - industry_current_rps: 行业当前RPS数据
            - industry_rank_in_stocks: 股票在行业内的排名
            - kline_history: K线历史数据
            - rps_history: RPS历史趋势
            - industry_rps_history: 行业RPS历史趋势
        """
        # 设置查询日期
        if calculation_date:
            self.date = calculation_date

        # 获取股票基本信息
        stock_info = self.get_stock_basic_info(stock_code, market)
        if not stock_info:
            return None

        # 解析周期参数
        period_num = None
        if period:
            # 从字段名提取周期数字，如 'rps_120' -> 120
            if period == 'rps_composite':
                period_num = None  # 综合评分
            else:
                try:
                    period_num = int(period.replace('rps_', '').replace('d', ''))
                except:
                    period_num = 120  # 默认120日
        else:
            period_num = 120  # 默认120日

        # 获取股票当前RPS数据
        stock_rps = self.get_stock_rps_data(stock_info['stock_code'], stock_info['market'])
        if not stock_rps:
            return None

        # 构建当前RPS数据（单周期或综合评分）
        if period_num:
            current_rps = {
                'period': period_num,
                'period_label': f'{period_num}日RPS',
                'rps_value': float(stock_rps.get(f'rps_{period_num}d') or 0),
                'rank_position': int(stock_rps.get(f'rank_{period_num}d') or 0),
                'rps_score': float(stock_rps.get(f'score_{period_num}d') or 0)
            }
        else:
            # 综合评分：使用120日数据作为排名和评分，但rps_value设为None
            current_rps = {
                'period': 'composite',
                'period_label': 'RPS综合加权',
                'rps_value': None,  # 综合评分不显示涨幅
                'rank_position': int(stock_rps.get('rank_120d') or 0),  # 使用120日排名作为参考
                'rps_score': float(stock_rps.get('rps_composite') or 0)  # 使用综合评分
            }

        # 获取行业信息
        industry_name = stock_info.get('sw_level2')
        industry_rps = None
        industry_rankings = None

        if industry_name:
            # 获取行业当前RPS数据
            industry_rps = self.get_industry_rps_data(industry_name)

            # 获取股票在行业内的排名
            if period_num:
                industry_rankings = self.get_industry_stock_ranking(
                    stock_info['stock_code'], stock_info['market'],
                    industry_name, [period_num]
                )
            else:
                # 综合评分时使用120日排名作为参考
                industry_rankings = self.get_industry_stock_ranking(
                    stock_info['stock_code'], stock_info['market'],
                    industry_name, [120]
                )

        # 获取K线历史数据
        kline_history = self.get_stock_kline_history(
            stock_info['stock_code'], stock_info['market'],
            period_num if period_num else 120, limit=250
        )

        # 获取RPS历史趋势
        rps_history = None
        if period_num:
            rps_history = self.get_stock_rps_history(
                stock_info['stock_code'], stock_info['market'],
                period_num, limit=250
            )

        # 获取行业RPS历史趋势
        industry_rps_history = None
        if industry_name and period_num:
            industry_rps_history = self.get_industry_rps_history(
                industry_name, period_num, limit=250
            )

        # 组装返回数据
        result = {
            'stock_info': {
                'stock_code': stock_info['stock_code'],
                'stock_name': stock_info['stock_name'],
                'market': stock_info['market'],
                'sw_level2': industry_name
            },
            'calculation_date': self.date,
            'current_rps': current_rps,
            'kline_history': kline_history
        }

        # 添加行业相关数据
        if industry_rps:
            # 获取总行业数（申万二级行业总数）
            total_industries = self._get_total_industries_count()

            if period_num:
                result['industry_info'] = {
                    'industry_name': industry_name,
                    'constituent_count': industry_rps.get('constituent_count'),
                    'rps_value': float(industry_rps.get(f'rps_{period_num}d') or 0),
                    'rank_position': int(industry_rps.get(f'rank_{period_num}d') or 0) if industry_rps.get(f'rank_{period_num}d') else None,
                    'rps_score': float(industry_rps.get(f'score_{period_num}d') or 0),
                    'total_industries': total_industries
                }
            else:
                # 综合评分：使用120日排名，综合评分作为分数，不显示涨幅
                result['industry_info'] = {
                    'industry_name': industry_name,
                    'constituent_count': industry_rps.get('constituent_count'),
                    'rps_value': None,  # 综合评分不显示涨幅
                    'rank_position': int(industry_rps.get('rank_120d') or 0) if industry_rps.get('rank_120d') else None,
                    'rps_score': float(industry_rps.get('rps_composite') or 0),  # 使用综合评分
                    'total_industries': total_industries
                }

        if industry_rankings:
            if period_num:
                result['industry_rank_info'] = industry_rankings.get(period_num, {})
            else:
                # 综合评分时使用120日排名
                result['industry_rank_info'] = industry_rankings.get(120, {})

        if rps_history:
            result['rps_history'] = rps_history

        if industry_rps_history:
            result['industry_rps_history'] = industry_rps_history

        return result


def parse_periods(periods_str: str) -> List[int]:
    """解析周期参数"""
    if not periods_str:
        return AVAILABLE_PERIODS

    try:
        periods = [int(p.strip()) for p in periods_str.split(',')]

        # 验证周期有效性
        invalid_periods = [p for p in periods if p not in AVAILABLE_PERIODS]
        if invalid_periods:
            raise ValueError(f"无效的周期: {invalid_periods}，可用周期: {AVAILABLE_PERIODS}")

        return periods
    except ValueError as e:
        raise ValueError(f"周期参数格式错误: {e}")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='RPS股票查询工具')
    parser.add_argument('stock_code', help='股票代码 (例如: 000001)')
    parser.add_argument('-m', '--market', choices=['SH', 'SZ'], help='市场 (SH/SZ)，不指定则自动查找')
    parser.add_argument('-p', '--periods', type=str,
                       help=f'查询周期，用逗号分隔 (例如: 120,240)，可选值: {AVAILABLE_PERIODS}，默认查询所有周期')
    parser.add_argument('-i', '--industry', action='store_true',
                       help='显示所属行业排名信息')
    parser.add_argument('-c', '--composite', action='store_true',
                       help='显示综合排名评分')
    parser.add_argument('-d', '--date', type=str,
                       help='查询日期 (YYYY-MM-DD)，默认为最新日期')

    args = parser.parse_args()

    try:
        # 解析周期参数
        periods = parse_periods(args.periods) if args.periods else None

        # 创建查询器
        query = RPSStockQuery(date=args.date)

        # 执行查询
        result = query.query_stock_rps(
            stock_code=args.stock_code,
            market=args.market,
            periods=periods,
            show_industry=args.industry,
            show_composite=args.composite
        )

        # 输出结果
        print(result)

    except Exception as e:
        logger.error(f"❌ 查询失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()