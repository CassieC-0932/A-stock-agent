# -*- coding: utf-8 -*-
"""
第二层：解析单元测试

使用夹具文件 + mock HTTP Session，验证数据解析逻辑。
不访问真实网络，运行速度快。

    pytest tests/test_parsers.py -v
"""

import json
import pytest
import pandas as pd
from pathlib import Path
from unittest.mock import patch, MagicMock

FIXTURES = Path(__file__).parent / "fixtures"


def _make_response(data: dict) -> MagicMock:
    mock_resp = MagicMock()
    mock_resp.json.return_value = data
    return mock_resp


def _load_fixture(name: str) -> dict:
    with open(FIXTURES / name, 'r', encoding='utf-8') as f:
        return json.load(f)


# ── 股票列表解析 ──────────────────────────────────────────────────────────────

class TestStockBasicParsing:
    """验证 get_stock_basic_with_mv() 的字段映射和类型转换。"""

    def _call_with_fixture(self):
        import data_fetcher as df_mod
        fixture = _load_fixture("eastmoney_stocks.json")
        resp = _make_response(fixture)
        # 清除进程内缓存，避免 get_stock_basic 5分钟缓存干扰
        df_mod._stock_basic_cache = pd.DataFrame()
        df_mod._stock_basic_cache_ts = None
        with patch.object(df_mod, '_session') as mock_session:
            mock_session.get.return_value = resp
            return df_mod.get_stock_basic_with_mv()

    def test_returns_nonempty_dataframe(self):
        df = self._call_with_fixture()
        assert not df.empty, "解析 fixture 后不应返回空 DataFrame"

    def test_field_mapping_columns_exist(self):
        df = self._call_with_fixture()
        expected = ['ts_code', 'name', 'close', 'pct_chg', 'vol', 'pe_ttm', 'pb', 'industry']
        missing = [c for c in expected if c not in df.columns]
        assert not missing, f"字段映射缺失: {missing}"

    def test_add_suffix_sh(self):
        """600xxx → .SH"""
        df = self._call_with_fixture()
        row = df[df['name'] == '浦发银行'].iloc[0]
        assert row['ts_code'] == '600000.SH'

    def test_add_suffix_sz_main(self):
        """000xxx → .SZ"""
        df = self._call_with_fixture()
        row = df[df['name'] == '平安银行'].iloc[0]
        assert row['ts_code'] == '000001.SZ'

    def test_add_suffix_sz_gem(self):
        """300xxx → .SZ（创业板）"""
        df = self._call_with_fixture()
        row = df[df['name'] == '特锐德'].iloc[0]
        assert row['ts_code'] == '300001.SZ'

    def test_add_suffix_bj(self):
        """830xxx → .BJ（北交所）"""
        df = self._call_with_fixture()
        row = df[df['name'] == '北交所示例'].iloc[0]
        assert row['ts_code'] == '830001.BJ'

    def test_add_suffix_688_goes_sh(self):
        """688xxx 以 '6' 开头，走 .SH 分支"""
        df = self._call_with_fixture()
        row = df[df['name'] == '科创板示例'].iloc[0]
        assert row['ts_code'] == '688001.SH'

    def test_close_is_numeric_and_positive(self):
        df = self._call_with_fixture()
        assert pd.api.types.is_numeric_dtype(df['close'])
        assert (df['close'] > 0).all()

    def test_market_cap_divided_by_1e8(self):
        """total_mv 和 circ_mv 原始单位为元，应除以 1e8 换算为亿元。"""
        df = self._call_with_fixture()
        row = df[df['name'] == '浦发银行'].iloc[0]
        expected_total_mv = 123456789000 / 1e8
        assert abs(row['total_mv'] - expected_total_mv) < 0.01, \
            f"total_mv 期望 {expected_total_mv:.2f}，实际 {row['total_mv']:.2f}"

    def test_pe_pb_are_numeric(self):
        df = self._call_with_fixture()
        assert pd.api.types.is_numeric_dtype(df['pe_ttm'])
        assert pd.api.types.is_numeric_dtype(df['pb'])

    def test_row_count_matches_fixture(self):
        df = self._call_with_fixture()
        assert len(df) == 5, f"fixture 有 5 条记录，实际解析 {len(df)} 条"


class TestPaginationFailureStopping:
    """连续 3 次空响应后应停止分页，避免无限请求。"""

    def test_stops_after_3_consecutive_empty_pages(self):
        import data_fetcher as df_mod

        call_count = 0

        def side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # 第一次请求：返回 total=2000
                return _make_response({"data": {"total": 2000, "diff": []}})
            # 后续所有分页请求：返回空 diff
            return _make_response({"data": {"total": 2000, "diff": []}})

        with patch.object(df_mod, '_session') as mock_session:
            mock_session.get.side_effect = side_effect
            result = df_mod.get_stock_basic_with_mv()

        # 1 次初始请求 + 连续 3 次空页 → 第 4 次空页时 break
        assert call_count <= 5, f"应在3次连续空页后停止，实际请求 {call_count} 次"
        assert result.empty, "全空响应应返回空 DataFrame"


# ── K 线解析 ──────────────────────────────────────────────────────────────────

class TestKlineParsing:
    """验证 get_daily_data() 的 K 线字段解析和边界情况。"""

    def _call_with_fixture(self, fixture_name="eastmoney_kline.json"):
        import data_fetcher as df_mod
        fixture = _load_fixture(fixture_name)
        resp = _make_response(fixture)
        with patch.object(df_mod, '_session') as mock_session, \
             patch.object(df_mod, '_kline_cache_valid', return_value=False):
            mock_session.get.return_value = resp
            return df_mod.get_daily_data('600000.SH', '20260101', '20260430')

    def test_returns_nonempty_dataframe(self):
        df = self._call_with_fixture()
        assert not df.empty

    def test_kline_columns_exist(self):
        df = self._call_with_fixture()
        for col in ['trade_date', 'open', 'close', 'high', 'low', 'vol', 'pct_chg']:
            assert col in df.columns, f"K线缺少字段: {col}"

    def test_row_count_matches_fixture(self):
        df = self._call_with_fixture()
        assert len(df) == 3, f"fixture 有3条K线，实际 {len(df)} 条"

    def test_first_row_ohlcv_values(self):
        """验证第一行 OHLCV 数值是否正确从逗号分隔字符串解析。"""
        df = self._call_with_fixture()
        row = df.iloc[0]
        assert row['trade_date'] == '2026-04-24'
        assert abs(row['open']  - 10.20) < 0.001
        assert abs(row['close'] - 10.50) < 0.001
        assert abs(row['high']  - 10.60) < 0.001
        assert abs(row['low']   - 10.15) < 0.001

    def test_pct_chg_from_index_8(self):
        """pct_chg 来自逗号分隔字符串的第9个字段（index=8）。"""
        df = self._call_with_fixture()
        assert abs(df.iloc[0]['pct_chg'] - 2.94) < 0.001

    def test_ts_code_column_set(self):
        df = self._call_with_fixture()
        assert (df['ts_code'] == '600000.SH').all()

    def test_empty_data_null_returns_empty_df(self):
        """`data: null` 响应应安全返回空 DataFrame，不抛异常。"""
        df = self._call_with_fixture("eastmoney_kline_empty.json")
        assert isinstance(df, pd.DataFrame)
        assert df.empty
