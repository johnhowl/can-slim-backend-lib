#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAN SLIM 后端API服务器
支持小程序EPS基本面分析和RPS强度分析页面的所有接口需求

主要功能：
1. EPS基本面分析相关接口（已有功能）
2. RPS强度分析相关接口（新增功能）
3. 股票搜索接口（通用功能）
4. 综合排名接口（TOP20等）

技术特点：
- 使用Flask框架提供RESTful API
- 统一的数据库配置管理
- 完整的错误处理和日志记录
- 支持CORS跨域访问
- JSON响应格式标准化
"""

import sys
import os
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import json

from flask import Flask, request, jsonify, g
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error as MySQLError
from pypinyin import lazy_pinyin

# 添加项目路径
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir / 'api'))

from database.database_config_manager import DatabaseConfigManager
from stock_search import search_stocks_api

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('api_server.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 创建Flask应用
app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False  # 支持中文JSON输出
CORS(app)  # 启用CORS支持

# API配置
API_VERSION = "v1.0"
MAX_SEARCH_RESULTS = 50


class APIHelper:
    """API辅助类"""

    @staticmethod
    def get_db_connection():
        """获取数据库连接"""
        try:
            config_manager = DatabaseConfigManager()
            full_config = config_manager.get_current_config()

            # 只提取MySQL连接器支持的参数
            db_config = {
                'host': full_config['host'],
                'port': full_config['port'],
                'user': full_config['user'],
                'password': full_config['password'],
                'database': full_config['database']
            }

            # 可选参数
            if 'charset' in full_config:
                db_config['charset'] = full_config['charset']

            db_config['autocommit'] = True

            return mysql.connector.connect(**db_config)

        except Exception as e:
            logger.error(f"数据库连接失败: {e}")
            raise

    @staticmethod
    def format_response(success: bool, data: Any = None, message: str = "",
                       error_code: str = None, meta: Dict = None) -> Dict:
        """标准化API响应格式"""
        response = {
            'success': success,
            'timestamp': datetime.now().isoformat(),
            'api_version': API_VERSION
        }

        if success:
            response['data'] = data if data is not None else {}
            if meta:
                response['meta'] = meta
        else:
            response['message'] = message
            if error_code:
                response['error_code'] = error_code

        return response

    @staticmethod
    def safe_float(value, default=0.0) -> float:
        """安全转换为浮点数"""
        try:
            return float(value) if value is not None else default
        except (TypeError, ValueError):
            return default

    @staticmethod
    def safe_int(value, default=0) -> int:
        """安全转换为整数"""
        try:
            return int(value) if value is not None else default
        except (TypeError, ValueError):
            return default


# ===============================
# 通用接口
# ===============================

@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查接口"""
    try:
        conn = APIHelper.get_db_connection()
        conn.close()

        return jsonify(APIHelper.format_response(
            success=True,
            data={
                'status': 'healthy',
                'service': 'CAN SLIM API Server',
                'database': 'connected'
            }
        ))
    except Exception as e:
        logger.error(f"健康检查失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="数据库连接失败",
            error_code="DATABASE_ERROR"
        )), 500


@app.route('/api/all_stocks', methods=['GET'])
def get_all_stocks():
    """获取所有股票基本信息（供前端缓存使用）"""
    try:
        conn = APIHelper.get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 查询所有正常交易的股票
        sql = """
            SELECT
                stock_code,
                stock_name,
                market,
                stock_status,
                pinyin_initials,
                pinyin_full
            FROM stock_basic_info
            WHERE (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
                AND delisting_date IS NULL
                AND market IN ('SH', 'SZ')
            ORDER BY stock_code
        """

        cursor.execute(sql)
        results = cursor.fetchall()
        cursor.close()
        conn.close()

        # 格式化结果，确保字段完整
        formatted_results = []
        for row in results:
            formatted_results.append({
                'stock_code': row['stock_code'],
                'stock_name': row['stock_name'],
                'market': row['market'],
                'stock_status': row.get('stock_status', 'normal'),
                'pinyin_initials': row.get('pinyin_initials', ''),
                'pinyin_full': row.get('pinyin_full', ''),
                # 前端兼容字段
                'code': row['stock_code'],
                'name': row['stock_name']
            })

        logger.info(f"返回{len(formatted_results)}条股票数据")

        return jsonify(APIHelper.format_response(
            success=True,
            data=formatted_results,
            meta={'total_count': len(formatted_results)}
        ))

    except Exception as e:
        logger.error(f"获取所有股票失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="获取股票列表失败",
            error_code="GET_ALL_STOCKS_ERROR"
        )), 500


@app.route('/api/search_stocks', methods=['POST'])
def search_stocks():
    """股票搜索接口"""
    try:
        # 处理编码问题
        if request.is_json:
            data = request.get_json(force=True) or {}
        else:
            # 如果不是JSON，尝试从原始数据解析
            raw_data = request.get_data(as_text=True)
            if raw_data:
                import json
                data = json.loads(raw_data)
            else:
                data = {}

        keyword = data.get('keyword', '').strip()
        limit = min(data.get('limit', 10), MAX_SEARCH_RESULTS)

        if not keyword:
            return jsonify(APIHelper.format_response(
                success=False,
                message="搜索关键词不能为空",
                error_code="MISSING_KEYWORD"
            )), 400

        # 使用新的股票搜索模块
        result = search_stocks_api(keyword, limit)

        if result['success']:
            return jsonify(APIHelper.format_response(
                success=True,
                data=result['data'],
                meta={'result_count': result['total']}
            ))
        else:
            return jsonify(APIHelper.format_response(
                success=False,
                message="股票搜索服务异常",
                error_code="SEARCH_ERROR"
            )), 500

        # 下面的代码被新模块替换，保留作为备用
        conn = APIHelper.get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 搜索股票：支持代码、名称搜索
        sql = """
            SELECT stock_code, stock_name, market
            FROM stock_basic_info
            WHERE (stock_code LIKE %s
                   OR stock_name LIKE %s)
                  AND (market = 'SH' OR market = 'SZ')
                  AND (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
                  AND delisting_date IS NULL
            ORDER BY
                CASE
                    WHEN stock_code = %s THEN 1
                    WHEN stock_code LIKE %s THEN 2
                    WHEN stock_name LIKE %s THEN 3
                    ELSE 4
                END,
                stock_code
            LIMIT %s
        """

        search_pattern = f"%{keyword}%"
        exact_match = keyword
        prefix_match = f"{keyword}%"

        cursor.execute(sql, (
            search_pattern, search_pattern,
            exact_match, prefix_match, prefix_match,
            limit
        ))

        results = cursor.fetchall()

        # 如果直接搜索没有结果，尝试拼音匹配
        if not results and len(keyword) >= 2:
            # 获取更多股票进行拼音匹配
            cursor = conn.cursor(dictionary=True)
            sql_all = """
                SELECT stock_code, stock_name, market
                FROM stock_basic_info
                WHERE (market = 'SH' OR market = 'SZ')
                  AND (stock_status IN ('normal', 'ST', '*ST') OR stock_status IS NULL)
                  AND delisting_date IS NULL
                ORDER BY stock_code
            """
            cursor.execute(sql_all)
            all_stocks = cursor.fetchall()
            cursor.close()

            # 精确拼音匹配
            pinyin_matches = []
            keyword_lower = keyword.lower()

            for stock in all_stocks:
                stock_name = stock['stock_name']
                # 跳过英文字母和数字
                clean_name = ''.join([c for c in stock_name if '\u4e00' <= c <= '\u9fff'])

                if not clean_name:
                    continue

                # 生成每个汉字的拼音
                pinyin_list = lazy_pinyin(clean_name)

                # 生成拼音首字母序列
                pinyin_abbr = ''.join([py[0] for py in pinyin_list])

                # 生成完整拼音序列
                full_pinyin = ''.join(pinyin_list)

                match_found = False

                # 精确匹配逻辑
                if len(keyword_lower) == 1:
                    # 单字母：匹配第一个汉字的拼音首字母
                    if len(pinyin_list) > 0 and pinyin_list[0][0].lower() == keyword_lower:
                        match_found = True
                elif len(keyword_lower) == 2:
                    # 双字母：匹配前两个汉字的拼音首字母
                    if (len(pinyin_list) >= 2 and
                        pinyin_list[0][0].lower() + pinyin_list[1][0].lower() == keyword_lower):
                        match_found = True
                elif len(keyword_lower) >= 3:
                    # 三字母及以上：
                    # 1. 优先匹配拼音首字母序列开头
                    if pinyin_abbr.lower().startswith(keyword_lower):
                        match_found = True
                    # 2. 其次匹配完整拼音开头
                    elif full_pinyin.lower().startswith(keyword_lower):
                        match_found = True

                # 始终检查股票名称直接包含（处理中文输入）
                if not match_found and keyword_lower in stock_name.lower():
                    match_found = True

                if match_found:
                    pinyin_matches.append(stock)
                    # 移除限制，返回所有匹配结果

            # 按匹配相关性排序
            def sort_key(stock):
                name = stock['stock_name']
                clean_name = ''.join([c for c in name if '\u4e00' <= c <= '\u9fff'])
                if not clean_name:
                    return (999, stock['stock_code'])

                pinyin_list = lazy_pinyin(clean_name)
                if len(keyword_lower) == 1:
                    # 单字母：优先显示第一个字拼音完全匹配的
                    if len(pinyin_list) > 0 and pinyin_list[0].lower() == keyword_lower:
                        return (0, stock['stock_code'])
                    elif len(pinyin_list) > 0 and pinyin_list[0][0].lower() == keyword_lower:
                        return (1, stock['stock_code'])
                elif len(keyword_lower) == 2:
                    # 双字母：完全匹配优先
                    if (len(pinyin_list) >= 2 and
                        pinyin_list[0][0].lower() + pinyin_list[1][0].lower() == keyword_lower):
                        return (0, stock['stock_code'])

                return (2, stock['stock_code'])

            pinyin_matches.sort(key=sort_key)
            results = pinyin_matches

        cursor.close()
        conn.close()

        # 格式化结果
        formatted_results = []
        for row in results:
            formatted_results.append({
                'stock_code': row['stock_code'],  # 小程序期望的字段名
                'stock_name': row['stock_name'],   # 小程序期望的字段名
                'code': row['stock_code'],         # 保持兼容性
                'name': row['stock_name'],         # 保持兼容性
                'market': row['market'],
                'display_name': f"{row['stock_code']} {row['stock_name']}"
            })

        return jsonify(APIHelper.format_response(
            success=True,
            data=formatted_results,
            meta={'result_count': len(formatted_results)}
        ))

    except Exception as e:
        logger.error(f"股票搜索失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="股票搜索服务异常",
            error_code="SEARCH_ERROR"
        )), 500


# ===============================
# EPS基本面分析接口
# ===============================

@app.route('/api/eps_analysis', methods=['POST'])
def eps_analysis():
    """EPS基本面分析接口"""
    try:
        data = request.get_json() or {}
        stock_code = data.get('stock_code', '').strip()
        report_date = data.get('report_date', '').strip()

        if not stock_code or not report_date:
            return jsonify(APIHelper.format_response(
                success=False,
                message="股票代码和报告期不能为空",
                error_code="MISSING_PARAMETERS"
            )), 400

        # 调用EPS查询模块
        from eps_analysis.eps_stock_query import EPSStockQuery

        eps_query = EPSStockQuery()
        result = eps_query.query_stock_eps_data(
            stock_code=stock_code,
            report_date=report_date,
            detailed=True
        )

        if result:
            # 转换为前端友好格式
            growth_info = []
            rank_info = []
            score_info = []
            detail_raw = []

            # 处理增长率信息
            growth_fields = [
                'eps_growth_current', 'eps_growth_last',
                'eps_growth_current_year', 'eps_growth_last_year',
                'eps_growth_2year_ago',
                'revenue_growth_current', 'revenue_growth_last'
            ]

            for field in growth_fields:
                if field in result and result[field] is not None:
                    growth_info.append({
                        'key': field,
                        'name': eps_query.FIELD_NAME_MAP.get(field, field),
                        'value': APIHelper.safe_float(result[field])
                    })

            # 处理排名信息
            rank_fields = [
                'rank_eps_current', 'rank_eps_last',
                'rank_eps_current_year', 'rank_eps_last_year', 'rank_eps_2year_ago',
                'rank_revenue_current', 'rank_revenue_last'
            ]

            for field in rank_fields:
                if field in result and result[field] is not None:
                    rank_info.append({
                        'key': field,
                        'name': eps_query.FIELD_NAME_MAP.get(field, field),
                        'value': APIHelper.safe_int(result[field])
                    })

            # 为综合指标计算排名并添加到rank_info
            report_date = result.get('report_date')

            # 近三年EPS综合分排名
            if 'score_eps_3year' in result and result['score_eps_3year'] is not None:
                try:
                    eps_3year_rank = eps_query.get_score_rank('score_eps_3year', result['score_eps_3year'], report_date, stock_code)
                    if eps_3year_rank:
                        rank_info.append({
                            'key': 'rank_eps_3year',
                            'name': '近三年EPS综合分排名',
                            'value': eps_3year_rank
                        })
                except Exception as e:
                    print(f"获取近三年EPS综合分排名失败: {e}")

            # 营收综合分排名
            if 'score_revenue' in result and result['score_revenue'] is not None:
                try:
                    revenue_rank = eps_query.get_score_rank('score_revenue', result['score_revenue'], report_date, stock_code)
                    if revenue_rank:
                        rank_info.append({
                            'key': 'rank_revenue',
                            'name': '营收综合分排名',
                            'value': revenue_rank
                        })
                except Exception as e:
                    print(f"获取营收综合分排名失败: {e}")

            # EPS综合评分排名
            if 'score_rank_then_weight' in result and result['score_rank_then_weight'] is not None:
                try:
                    eps_total_rank = eps_query.get_score_rank('score_rank_then_weight', result['score_rank_then_weight'], report_date, stock_code)
                    if eps_total_rank:
                        rank_info.append({
                            'key': 'rank_eps_total',
                            'name': 'EPS综合评分排名',
                            'value': eps_total_rank
                        })
                except Exception as e:
                    print(f"获取EPS综合评分排名失败: {e}")

            # 处理评分信息
            score_fields = [
                'score_eps_current', 'score_eps_last',
                'score_eps_current_year', 'score_eps_last_year', 'score_eps_2year_ago',
                'score_revenue_current', 'score_revenue_last',
                'score_eps_3year', 'score_revenue', 'score_rank_then_weight'
            ]

            for field in score_fields:
                if field in result and result[field] is not None:
                    # 对于综合评分，使用特殊的key映射
                    display_key = 'eps_total_score' if field == 'score_rank_then_weight' else field
                    score_info.append({
                        'key': display_key,
                        'name': eps_query.FIELD_NAME_MAP.get(field, field),
                        'value': APIHelper.safe_float(result[field])
                    })

            # 原始详细数据
            for key, value in result.items():
                detail_raw.append({
                    'key': key,
                    'name': eps_query.FIELD_NAME_MAP.get(key, key),
                    'value': value
                })

            response_data = {
                'stock_code': stock_code,
                'report_date': report_date,
                'growth_info': growth_info,
                'rank_info': rank_info,
                'score_info': score_info,
                'detail_raw': detail_raw
            }

            return jsonify(APIHelper.format_response(
                success=True,
                data=response_data
            ))

        else:
            return jsonify(APIHelper.format_response(
                success=False,
                message="未找到该股票的EPS分析数据",
                error_code="DATA_NOT_FOUND"
            )), 404

    except Exception as e:
        logger.error(f"EPS分析失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="EPS分析服务异常",
            error_code="EPS_ANALYSIS_ERROR"
        )), 500




@app.route('/api/roe_analysis', methods=['POST'])
def roe_analysis():
    """ROE分析接口 - 获取加权ROE及同比增长率"""
    try:
        data = request.get_json() or {}
        stock_code = data.get('stock_code', '').strip()
        start_date = data.get('start_date', '2020-03-31')
        end_date = data.get('end_date', '2025-12-31')

        if not stock_code:
            return jsonify(APIHelper.format_response(
                success=False,
                message="股票代码不能为空",
                error_code="MISSING_STOCK_CODE"
            )), 400

        # 调用EPS查询模块获取ROE值数据
        from eps_analysis.eps_stock_query import EPSStockQuery

        eps_query = EPSStockQuery()
        roe_values = eps_query.get_stock_roe_values(
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date
        )

        # 构建返回数据
        result = {
            'roe_values': roe_values,
            'stock_code': stock_code,
            'start_date': start_date,
            'end_date': end_date
        }

        if roe_values:
            return jsonify(APIHelper.format_response(
                success=True,
                data=result
            ))
        else:
            return jsonify(APIHelper.format_response(
                success=False,
                message="未找到该股票的ROE数据",
                error_code="ROE_DATA_NOT_FOUND"
            )), 404

    except Exception as e:
        logger.error(f"ROE分析失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="ROE分析服务异常",
            error_code="ROE_ANALYSIS_ERROR"
        )), 500


@app.route('/api/growth_analysis', methods=['POST'])
def growth_analysis():
    """成长性分析接口 - 支持EPS值查询和市场对比"""
    try:
        data = request.get_json() or {}
        stock_code = data.get('stock_code', '').strip()
        start_date = data.get('start_date', '2020-03-31')
        end_date = data.get('end_date', '2025-12-31')
        growth_type = data.get('growth_type', 'quarter')
        eps_mode = data.get('eps_mode', 'quarter')  # 新增: quarter(单季) 或 accumulated(累计)

        if not stock_code:
            return jsonify(APIHelper.format_response(
                success=False,
                message="股票代码不能为空",
                error_code="MISSING_STOCK_CODE"
            )), 400

        # 调用EPS查询模块获取EPS值数据
        from eps_analysis.eps_stock_query import EPSStockQuery

        eps_query = EPSStockQuery()

        # 根据eps_mode获取单季或累计EPS值
        if eps_mode == 'accumulated':
            eps_values = eps_query.get_stock_accumulated_eps_values(
                stock_code=stock_code,
                start_date=start_date,
                end_date=end_date
            )
        else:
            eps_values = eps_query.get_stock_quarter_eps_values(
                stock_code=stock_code,
                start_date=start_date,
                end_date=end_date
            )

        # 构建返回数据（不再调用market_growth_analyzer，避免耗时计算）
        result = {
            'eps_values': eps_values,
            'eps_mode': eps_mode,
            'stock_code': stock_code,
            'start_date': start_date,
            'end_date': end_date
        }

        if eps_values:
            return jsonify(APIHelper.format_response(
                success=True,
                data=result
            ))
        else:
            return jsonify(APIHelper.format_response(
                success=False,
                message="未找到该股票的EPS数据",
                error_code="EPS_DATA_NOT_FOUND"
            )), 404

    except Exception as e:
        logger.error(f"成长性分析失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="成长性分析服务异常",
            error_code="GROWTH_ANALYSIS_ERROR"
        )), 500


# ===============================
# RPS强度分析接口
# ===============================

@app.route('/api/rps_analysis', methods=['POST'])
def rps_analysis():
    """
    RPS强度分析接口

    请求参数：
    - stock_code: 股票代码（必填）
    - market: 市场 SH/SZ（可选，自动推断）
    - period: RPS周期字段名，如'rps_120'（可选，默认120日）
    - date: 查询日期（可选，默认最新日期）

    返回数据：
    - stock_info: 股票基本信息
    - current_rps: 当前RPS数据
    - industry_info: 行业信息及RPS数据
    - industry_rank_info: 股票在行业内的排名
    - kline_history: K线历史数据（250条）
    - rps_history: RPS历史趋势（250条）
    - industry_rps_history: 行业RPS历史趋势（250条）
    """
    try:
        data = request.get_json() or {}
        stock_code = data.get('stock_code', '').strip()
        market = data.get('market', '').strip().upper()
        period = data.get('period', '').strip()
        date = data.get('date', '').strip()

        if not stock_code:
            return jsonify(APIHelper.format_response(
                success=False,
                message="股票代码不能为空",
                error_code="MISSING_STOCK_CODE"
            )), 400

        # 如果没有指定market，尝试从股票代码推断
        if not market:
            if stock_code.startswith(('60', '68', '51')):
                market = 'SH'
            elif stock_code.startswith(('00', '30', '20')):
                market = 'SZ'
            else:
                return jsonify(APIHelper.format_response(
                    success=False,
                    message="无法识别股票市场，请指定market参数",
                    error_code="UNKNOWN_MARKET"
                )), 400

        # 调用RPS查询模块
        from rps_analysis.rps_stock_query import RPSStockQuery

        rps_query = RPSStockQuery()
        result = rps_query.query_stock_rps_analysis(
            stock_code=stock_code,
            market=market,
            period=period if period else None,
            calculation_date=date if date else None
        )

        if result:
            return jsonify(APIHelper.format_response(
                success=True,
                data=result
            ))
        else:
            return jsonify(APIHelper.format_response(
                success=False,
                message="未找到该股票的RPS分析数据",
                error_code="RPS_DATA_NOT_FOUND"
            )), 404

    except Exception as e:
        logger.error(f"RPS分析失败: {e}", exc_info=True)
        return jsonify(APIHelper.format_response(
            success=False,
            message=f"RPS分析服务异常: {str(e)}",
            error_code="RPS_ANALYSIS_ERROR"
        )), 500


@app.route('/api/rps_rankings', methods=['GET'])
def rps_rankings():
    """RPS排名接口"""
    try:
        period = int(request.args.get('period', 120))
        top_n = min(int(request.args.get('top_n', 20)), 100)
        market = request.args.get('market', 'ALL').upper()

        # 验证period参数
        valid_periods = [5, 10, 24, 40, 60, 120, 240]
        if period not in valid_periods:
            return jsonify(APIHelper.format_response(
                success=False,
                message=f"无效的RPS周期，支持的周期: {valid_periods}",
                error_code="INVALID_PERIOD"
            )), 400

        conn = APIHelper.get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 构建查询SQL
        market_condition = ""
        params = [period, top_n]

        if market in ['SH', 'SZ']:
            market_condition = "AND r.market = %s"
            params.insert(-1, market)

        sql = f"""
            SELECT
                r.stock_code,
                r.market,
                s.stock_name,
                r.calculation_date,
                r.rps_{period}d as rps_value,
                r.rank_{period}d as rank_position,
                r.score_{period}d as rps_score,
                r.rps_composite,
                r.rps_trend
            FROM rps_rankings r
            LEFT JOIN stock_basic_info s ON r.stock_code = s.stock_code AND r.market = s.market
            WHERE r.record_type = 'stock'
                AND r.rank_{period}d IS NOT NULL
                {market_condition}
            ORDER BY r.rank_{period}d ASC
            LIMIT %s
        """

        cursor.execute(sql, params)
        results = cursor.fetchall()
        cursor.close()
        conn.close()

        # 格式化结果
        formatted_results = []
        for row in results:
            formatted_results.append({
                'stock_code': row['stock_code'],
                'market': row['market'],
                'stock_name': row['stock_name'],
                'rps_value': APIHelper.safe_float(row['rps_value']),
                'rank_position': APIHelper.safe_int(row['rank_position']),
                'rps_score': APIHelper.safe_float(row['rps_score']),
                'rps_composite': APIHelper.safe_float(row['rps_composite']),
                'rps_trend': row['rps_trend'],
                'calculation_date': row['calculation_date'].strftime('%Y-%m-%d') if row['calculation_date'] else None
            })

        return jsonify(APIHelper.format_response(
            success=True,
            data=formatted_results,
            meta={
                'period': period,
                'market': market,
                'result_count': len(formatted_results)
            }
        ))

    except Exception as e:
        logger.error(f"RPS排名查询失败: {e}")
        return jsonify(APIHelper.format_response(
            success=False,
            message="RPS排名查询服务异常",
            error_code="RPS_RANKINGS_ERROR"
        )), 500


# ===============================
# 错误处理
# ===============================

@app.errorhandler(404)
def not_found(error):
    return jsonify(APIHelper.format_response(
        success=False,
        message="请求的接口不存在",
        error_code="API_NOT_FOUND"
    )), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify(APIHelper.format_response(
        success=False,
        message="请求方法不允许",
        error_code="METHOD_NOT_ALLOWED"
    )), 405


@app.errorhandler(500)
def internal_error(error):
    logger.error(f"服务器内部错误: {error}")
    return jsonify(APIHelper.format_response(
        success=False,
        message="服务器内部错误",
        error_code="INTERNAL_SERVER_ERROR"
    )), 500


# ===============================
# 应用启动
# ===============================

def run_development():
    """开发环境启动（使用Flask内置服务器）"""
    print("🚧 开发模式启动")
    print("⚠️  警告：Flask内置服务器仅用于开发测试，请勿用于生产环境！")
    print()
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True,
        threaded=True
    )


def run_production():
    """生产环境启动（使用Waitress）"""
    try:
        from waitress import serve
        print("CAN SLIM 后端API服务器启动（生产模式）")
        print("=" * 60)
        print("支持的接口:")
        print("   - GET  /api/health                    # 健康检查")
        print("   - POST /api/search_stocks             # 股票搜索")
        print()
        print("EPS基本面分析接口:")
        print("   - POST /api/eps_analysis              # 个股EPS分析")
        print("   - POST /api/growth_analysis           # 成长性分析")
        print("   - POST /api/roe_analysis              # ROE分析")
        print()
        print("RPS强度分析接口:")
        print("   - POST /api/rps_analysis              # RPS分析")
        print("   - GET  /api/rps_rankings              # RPS排名")
        print("=" * 60)
        print("服务地址: http://0.0.0.0:5000")
        print("日志文件: api_server.log")
        print("环境模式: 生产环境")
        print("WSGI服务器: Waitress")
        print()
        print("✅ 服务器已启动，按 Ctrl+C 停止...")
        print("=" * 60)

        # 使用Waitress启动（生产级WSGI服务器）
        serve(
            app,
            host='0.0.0.0',
            port=5000,
            threads=8,  # 线程数，根据CPU核心数调整
            channel_timeout=60,
            cleanup_interval=30,
            url_scheme='http'
        )
    except ImportError:
        print("❌ 错误：未安装 Waitress")
        print("请运行：pip install waitress")
        print("或使用生产环境依赖安装：pip install -r requirements-prod.txt")
        sys.exit(1)


if __name__ == '__main__':
    import sys

    # 检查命令行参数，决定运行模式
    if len(sys.argv) > 1 and sys.argv[1] == '--dev':
        # 开发模式
        run_development()
    else:
        # 生产模式（默认）
        run_production()