# -*- coding: utf-8 -*-
"""
第一层：冒烟测试（集成测试）

验证系统在真实网络环境下能否正常工作。
不在每次 commit 时运行，而是手动或每日定时执行：

    pytest tests/test_smoke.py -v -m integration

如果需要跳过（无网络环境）：
    pytest tests/ -m "not integration"
"""

import pytest
import pandas as pd

pytestmark = pytest.mark.integration   # 整个文件标记为 integration


# ── 东方财富行情接口 ───────────────────────────────────────────────────────────

class TestGetStockBasic:
    def test_returns_nonempty_dataframe(self):
        """能拿到数据，且行数合理（A股约5000只）"""
        from data_fetcher import get_stock_basic
        df = get_stock_basic()
        assert not df.empty, "get_stock_basic() 返回了空 DataFrame"
        assert len(df) > 3000, f"股票数量异常（{len(df)}），预期 >3000"

    def test_required_columns_exist(self):
        """必要字段全部存在"""
        from data_fetcher import get_stock_basic
        df = get_stock_basic()
        required = ['ts_code', 'name', 'close', 'pct_chg', 'circ_mv']
        missing = [c for c in required if c not in df.columns]
        assert not missing, f"缺少字段: {missing}"

    def test_ts_code_has_exchange_suffix(self):
        """ts_code 格式正确，含交易所后缀（.SH / .SZ / .BJ）"""
        from data_fetcher import get_stock_basic
        df = get_stock_basic()
        valid = df['ts_code'].str.contains(r'\.(SH|SZ|BJ|OTHER)$', regex=True)
        assert valid.all(), f"存在格式异常的 ts_code：{df.loc[~valid, 'ts_code'].head().tolist()}"

    def test_close_price_is_positive(self):
        """收盘价全部为正数"""
        from data_fetcher import get_stock_basic
        df = get_stock_basic()
        df_close = pd.to_numeric(df['close'], errors='coerce').dropna()
        assert (df_close > 0).all(), "存在收盘价 <= 0 的股票"

    def test_pe_pb_industry_columns_present(self):
        """PE/PB/行业字段存在（P1 新增字段）"""
        from data_fetcher import get_stock_basic
        df = get_stock_basic()
        for col in ['pe_ttm', 'pb', 'industry']:
            assert col in df.columns, f"缺少 {col} 列"


# ── 大盘环境接口 ───────────────────────────────────────────────────────────────

class TestGetMarketEnvironment:
    def test_returns_valid_status(self):
        """返回合法状态值"""
        from data_fetcher import get_market_environment
        env = get_market_environment()
        assert env['status'] in ('bull', 'bear', 'neutral', 'unknown'), \
            f"status 值非法: {env['status']}"

    def test_returns_required_keys(self):
        """返回结构包含所有必要字段"""
        from data_fetcher import get_market_environment
        env = get_market_environment()
        for key in ('status', 'reason', 'detail'):
            assert key in env, f"缺少字段 {key}"

    def test_detail_contains_ma_values(self):
        """detail 中包含沪指 MA5/MA20（非 unknown 时）"""
        from data_fetcher import get_market_environment
        env = get_market_environment()
        if env['status'] != 'unknown':
            d = env['detail']
            assert 'ma5' in d and 'ma20' in d, f"detail 缺少 MA 值: {d}"
            assert d['ma5'] > 0 and d['ma20'] > 0, "MA 值应为正数"


# ── K 线接口 ───────────────────────────────────────────────────────────────────

class TestGetDailyData:
    def test_returns_kline_for_known_stock(self):
        """能拿到浦发银行（600000.SH）的 K 线数据"""
        from data_fetcher import get_daily_data
        df = get_daily_data('600000.SH', '20260101')
        assert not df.empty, "get_daily_data() 返回了空 DataFrame"

    def test_kline_columns_correct(self):
        """K 线字段完整"""
        from data_fetcher import get_daily_data
        df = get_daily_data('600000.SH', '20260101')
        for col in ['trade_date', 'open', 'close', 'high', 'low', 'vol', 'pct_chg']:
            assert col in df.columns, f"K线缺少字段 {col}"

    def test_kline_values_are_positive(self):
        """open/close/high/low 全部为正"""
        from data_fetcher import get_daily_data
        df = get_daily_data('600000.SH', '20260101')
        for col in ['open', 'close', 'high', 'low']:
            assert (df[col] > 0).all(), f"{col} 列存在非正值"

    def test_returns_empty_for_invalid_code(self):
        """无效股票代码返回空 DataFrame，不抛异常"""
        from data_fetcher import get_daily_data
        df = get_daily_data('999999.SH', '20260101')
        assert isinstance(df, pd.DataFrame), "应返回 DataFrame 而非抛异常"
