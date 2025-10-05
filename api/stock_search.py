"""
优化版股票搜索模块
使用预计算的拼音字段提升搜索性能
"""

import mysql.connector
from mysql.connector import pooling
from pathlib import Path
import sys
from typing import Dict, List, Optional, Any

# 添加数据库配置路径
sys.path.insert(0, str(Path(__file__).parent))

from database.database_config_manager import DatabaseConfigManager

class StockSearcher:
    """优化版股票搜索器"""

    def __init__(self, pool_size: int = 5):
        """初始化搜索器"""
        self.pool_size = pool_size
        self.connection_pool = None
        self._init_connection_pool()

    def _init_connection_pool(self):
        """初始化数据库连接池"""
        try:
            config = self._read_config()

            self.connection_pool = pooling.MySQLConnectionPool(
                pool_name="stock_search_pool",
                pool_size=self.pool_size,
                host=config['host'],
                port=config['port'],
                user=config['user'],
                password=config['password'],
                database=config['database'],
                charset=config['charset']
            )
            print(f"股票搜索连接池创建成功，池大小: {self.pool_size}")
        except Exception as e:
            print(f"创建股票搜索连接池失败: {e}")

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

    def search_stocks(self, keyword: str, limit: int = 50) -> List[Dict[str, Any]]:
        """
        优化版股票搜索

        Args:
            keyword: 搜索关键词（股票代码、名称或拼音首字母）
            limit: 返回结果数量限制

        Returns:
            匹配的股票列表
        """
        if not keyword or not keyword.strip():
            return []

        keyword = keyword.strip().upper()

        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            # 检查是否存在拼音字段
            has_pinyin_fields = self._check_pinyin_fields(cursor)

            if has_pinyin_fields:
                # 使用优化版搜索（拼音字段存在）
                return self._search_with_pinyin_fields(cursor, keyword, limit)
            else:
                # 回退到原始搜索逻辑
                print("拼音字段不存在，使用原始搜索逻辑")
                return self._search_original(cursor, keyword, limit)

        except Exception as e:
            print(f"搜索股票失败: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    def _check_pinyin_fields(self, cursor) -> bool:
        """检查拼音字段是否存在"""
        try:
            cursor.execute("SHOW COLUMNS FROM stock_basic_info LIKE 'pinyin_initials'")
            return cursor.fetchone() is not None
        except:
            return False

    def _search_with_pinyin_fields(self, cursor, keyword: str, limit: int) -> List[Dict[str, Any]]:
        """使用拼音字段的优化搜索"""
        keyword_lower = keyword.lower()

        # 策略：优先用单一索引查询，而不是OR条件
        results = []

        # 1. 优先：股票代码匹配（最快）
        if keyword.isdigit():
            sql = """
            SELECT stock_code, stock_name, market, stock_status, pinyin_initials, pinyin_full
            FROM stock_basic_info
            WHERE stock_code LIKE %s
            AND (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
            AND delisting_date IS NULL
            ORDER BY stock_code
            LIMIT %s
            """
            cursor.execute(sql, (f"{keyword}%", limit))
            results = cursor.fetchall()
            if len(results) >= limit:
                return self._format_results(results)

        # 2. 其次：拼音首字母匹配（最常用）
        if keyword.isalpha():
            sql = """
            SELECT stock_code, stock_name, market, stock_status, pinyin_initials, pinyin_full
            FROM stock_basic_info
            WHERE pinyin_initials LIKE %s
            AND (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
            AND delisting_date IS NULL
            ORDER BY stock_code
            LIMIT %s
            """
            cursor.execute(sql, (f"{keyword_lower}%", limit))
            results = cursor.fetchall()
            if len(results) >= limit:
                return self._format_results(results)

        # 3. 补充：股票名称匹配
        remaining = limit - len(results)
        if remaining > 0:
            sql = """
            SELECT stock_code, stock_name, market, stock_status, pinyin_initials, pinyin_full
            FROM stock_basic_info
            WHERE stock_name LIKE %s
            AND stock_code NOT IN ({})
            AND (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
            AND delisting_date IS NULL
            ORDER BY stock_code
            LIMIT %s
            """.format(','.join(['%s'] * len(results)) if results else 'NULL')

            params = [f"%{keyword}%"]
            if results:
                params.extend([r['stock_code'] for r in results])
            params.append(remaining)

            cursor.execute(sql, params)
            results.extend(cursor.fetchall())

        return self._format_results(results)

    def _search_original(self, cursor, keyword: str, limit: int) -> List[Dict[str, Any]]:
        """原始搜索逻辑（无拼音字段时的回退方案）"""
        from pypinyin import lazy_pinyin

        # 构建搜索SQL
        sql_conditions = []
        sql_params = []

        # 1. 直接匹配股票代码（优先级最高）
        if keyword.isdigit():
            sql_conditions.append("stock_code LIKE %s")
            sql_params.append(f"{keyword}%")

        # 2. 匹配股票名称
        sql_conditions.append("stock_name LIKE %s")
        sql_params.append(f"%{keyword}%")

        sql = f"""
        SELECT stock_code, stock_name, market, stock_status
        FROM stock_basic_info
        WHERE ({' OR '.join(sql_conditions)})
        AND (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
        AND delisting_date IS NULL
        ORDER BY
            CASE
                WHEN stock_code LIKE %s THEN 1
                WHEN stock_name LIKE %s THEN 2
                ELSE 3
            END,
            stock_code
        LIMIT %s
        """

        # 添加排序参数
        sql_params.extend([f"{keyword}%", f"{keyword}%", limit])

        cursor.execute(sql, sql_params)
        results = cursor.fetchall()

        # 如果没有结果且输入的是字母，尝试拼音匹配
        if not results and keyword.isalpha():
            return self._search_by_pinyin_original(keyword, limit, cursor)

        return self._format_results(results)

    def _search_by_pinyin_original(self, keyword: str, limit: int, cursor) -> List[Dict[str, Any]]:
        """原始拼音搜索逻辑"""
        from pypinyin import lazy_pinyin

        # 获取所有股票名称
        cursor.execute("""
        SELECT stock_code, stock_name, market, stock_status
        FROM stock_basic_info
        WHERE (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
        AND delisting_date IS NULL
        ORDER BY stock_code
        """)

        all_stocks = cursor.fetchall()
        matched_stocks = []
        keyword_lower = keyword.lower()

        for stock in all_stocks:
            stock_name = stock['stock_name']
            if not stock_name:
                continue

            # 生成拼音首字母
            pinyin_initials = ''.join([py[0].lower() for py in lazy_pinyin(stock_name)])

            # 匹配规则
            if len(keyword_lower) == 1:
                if pinyin_initials.startswith(keyword_lower):
                    matched_stocks.append(stock)
            elif len(keyword_lower) == 2:
                if pinyin_initials.startswith(keyword_lower):
                    matched_stocks.append(stock)
            else:
                if keyword_lower in pinyin_initials:
                    matched_stocks.append(stock)

            if len(matched_stocks) >= limit:
                break

        return matched_stocks

    def _format_results(self, results: List[Dict]) -> List[Dict[str, Any]]:
        """格式化搜索结果"""
        formatted_results = []
        for row in results:
            formatted_results.append({
                'stock_code': row['stock_code'],
                'stock_name': row['stock_name'],
                'market': row['market'],
                'stock_status': row['stock_status'],
                # 兼容前端的字段名
                'code': row['stock_code'],
                'name': row['stock_name'],
                'display_name': f"{row['stock_code']} {row['stock_name']}"
            })
        return formatted_results

    def get_top_eps_stocks(self, limit: int = 20) -> List[Dict[str, Any]]:
        """获取EPS评分TOP股票"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            sql = """
            SELECT
                f.stock_code,
                s.stock_name,
                s.market,
                f.report_date,
                f.score_rank_then_weight as eps_score
            FROM financial_data f
            JOIN stock_basic_info s ON f.stock_code = s.stock_code
            WHERE f.report_date = (
                SELECT MAX(report_date) FROM financial_data
                WHERE score_rank_then_weight IS NOT NULL
            )
            AND f.score_rank_then_weight IS NOT NULL
            AND (s.stock_status IN ('normal', 'ST', '*ST') OR s.stock_status IS NULL)
            AND s.delisting_date IS NULL
            ORDER BY f.score_rank_then_weight DESC
            LIMIT %s
            """

            cursor.execute(sql, (limit,))
            results = cursor.fetchall()

            formatted_results = []
            for i, row in enumerate(results, 1):
                formatted_results.append({
                    'rank': i,
                    'stock_code': row['stock_code'],
                    'stock_name': row['stock_name'],
                    'market': row['market'],
                    'report_date': row['report_date'].strftime('%Y-%m-%d') if row['report_date'] else None,
                    'eps_score': round(float(row['eps_score']), 3) if row['eps_score'] else 0,
                    # 兼容前端字段
                    'code': row['stock_code'],
                    'name': row['stock_name'],
                    'score': round(float(row['eps_score']), 3) if row['eps_score'] else 0
                })

            cursor.close()
            conn.close()

            return formatted_results

        except Exception as e:
            print(f"获取EPS TOP股票失败: {e}")
            return []

def search_stocks_api(keyword: str, limit: int = 50) -> Dict[str, Any]:
    """
    供API调用的股票搜索函数

    Args:
        keyword: 搜索关键词
        limit: 结果限制

    Returns:
        搜索结果
    """
    try:
        searcher = StockSearcher()
        results = searcher.search_stocks(keyword, limit)

        return {
            'success': True,
            'data': results,
            'total': len(results),
            'keyword': keyword
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'data': [],
            'total': 0,
            'keyword': keyword
        }

def get_eps_top20_api(limit: int = 20) -> Dict[str, Any]:
    """
    供API调用的EPS TOP20获取函数
    """
    try:
        searcher = StockSearcher()
        results = searcher.get_top_eps_stocks(limit)

        return {
            'success': True,
            'data': results,
            'total': len(results)
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'data': [],
            'total': 0
        }