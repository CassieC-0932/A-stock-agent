# -*- coding: utf-8 -*-
"""
第三层：文件 I/O 单元测试

使用 tmp_path + monkeypatch 隔离文件系统操作，
验证持仓管理和记忆模块的读写逻辑。

    pytest tests/test_io.py -v
"""

import json
import pytest
import pandas as pd
from pathlib import Path


def _make_stock_df(ts_code, name, close, score=5, signals='量能放大'):
    return pd.DataFrame([{
        'ts_code': ts_code, 'name': name, 'close': close,
        'score': score, 'signals': signals,
    }])


def _write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f)


# ── save_positions ─────────────────────────────────────────────────────────────

class TestSavePositions:
    def test_creates_file_and_returns_count(self, tmp_path, monkeypatch):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")

        count = pt.save_positions(_make_stock_df('600000.SH', '浦发银行', 10.5), date='2026-04-24')

        assert count == 1
        assert (tmp_path / "positions.json").exists()

    def test_file_content_is_correct(self, tmp_path, monkeypatch):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")

        pt.save_positions(_make_stock_df('600000.SH', '浦发银行', 10.5), date='2026-04-24')

        with open(tmp_path / "positions.json", 'r', encoding='utf-8') as f:
            data = json.load(f)
        assert isinstance(data, list) and len(data) == 1
        pos = data[0]
        assert pos['ts_code'] == '600000.SH'
        assert pos['entry_price'] == 10.5
        assert pos['status'] == 'open'
        assert pos['entry_date'] == '2026-04-24'

    def test_deduplication_same_code(self, tmp_path, monkeypatch):
        """相同股票第二次调用时不重复写入。"""
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")

        df = _make_stock_df('600000.SH', '浦发银行', 10.5)
        pt.save_positions(df, date='2026-04-24')
        count2 = pt.save_positions(df, date='2026-04-25')

        assert count2 == 0, "已持仓股票不应重复记录"
        with open(tmp_path / "positions.json", 'r') as f:
            assert len(json.load(f)) == 1

    def test_multiple_stocks_saved(self, tmp_path, monkeypatch):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")

        df = pd.DataFrame([
            {'ts_code': '600000.SH', 'name': '浦发银行', 'close': 10.5, 'score': 5, 'signals': 'A'},
            {'ts_code': '000001.SZ', 'name': '平安银行', 'close': 12.3, 'score': 6, 'signals': 'B'},
        ])
        count = pt.save_positions(df, date='2026-04-24')
        assert count == 2

    def test_empty_dataframe_returns_zero(self, tmp_path, monkeypatch):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")

        assert pt.save_positions(pd.DataFrame()) == 0


# ── check_positions ─────────────────────────────────────────────────────────────

class TestCheckPositions:
    def _setup(self, tmp_path, monkeypatch, entry_price=10.0):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")
        pt.save_positions(_make_stock_df('600000.SH', '浦发银行', entry_price), date='2026-04-24')
        return pt

    def test_empty_returns_no_position_message(self, tmp_path, monkeypatch):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")

        result = pt.check_positions(current_prices=pd.DataFrame())
        assert result == "暂无持仓记录"

    def test_stop_loss_signal_shown(self, tmp_path, monkeypatch):
        """盈亏 <= -5% 时应出现止损提示符。"""
        pt = self._setup(tmp_path, monkeypatch, entry_price=10.0)
        prices = pd.DataFrame([{'ts_code': '600000.SH', 'close': 9.4}])  # -6%
        assert '⛔' in pt.check_positions(current_prices=prices)

    def test_take_profit_signal_shown(self, tmp_path, monkeypatch):
        """盈亏 >= +10% 时应出现止盈提示符。"""
        pt = self._setup(tmp_path, monkeypatch, entry_price=10.0)
        prices = pd.DataFrame([{'ts_code': '600000.SH', 'close': 11.5}])  # +15%
        assert '✅' in pt.check_positions(current_prices=prices)

    def test_no_signal_in_normal_range(self, tmp_path, monkeypatch):
        """盈亏在 -5%~+10% 区间内，不出现提示符。"""
        pt = self._setup(tmp_path, monkeypatch, entry_price=10.0)
        prices = pd.DataFrame([{'ts_code': '600000.SH', 'close': 10.3}])  # +3%
        result = pt.check_positions(current_prices=prices)
        assert '⛔' not in result and '✅' not in result

    def test_missing_price_shows_na(self, tmp_path, monkeypatch):
        """price_map 中不存在该股票时，报告中显示 N/A。"""
        pt = self._setup(tmp_path, monkeypatch, entry_price=10.0)
        result = pt.check_positions(current_prices=pd.DataFrame(columns=['ts_code', 'close']))
        assert 'N/A' in result

    def test_boundary_stop_loss_exact(self, tmp_path, monkeypatch):
        """-5% 恰好触线（= _STOP_LOSS_PCT）应触发止损。"""
        pt = self._setup(tmp_path, monkeypatch, entry_price=10.0)
        prices = pd.DataFrame([{'ts_code': '600000.SH', 'close': 9.5}])  # exactly -5%
        assert '⛔' in pt.check_positions(current_prices=prices)


# ── close_position ─────────────────────────────────────────────────────────────

class TestClosePosition:
    def _setup(self, tmp_path, monkeypatch, entry_price=10.0):
        import portfolio_tracker as pt
        monkeypatch.setattr(pt, '_POSITIONS_FILE', tmp_path / "positions.json")
        pt.save_positions(_make_stock_df('600000.SH', '浦发银行', entry_price), date='2026-04-24')
        return pt

    def test_returns_true_on_success(self, tmp_path, monkeypatch):
        pt = self._setup(tmp_path, monkeypatch)
        assert pt.close_position('600000.SH', exit_price=11.0) is True

    def test_status_set_to_closed(self, tmp_path, monkeypatch):
        pt = self._setup(tmp_path, monkeypatch)
        pt.close_position('600000.SH', exit_price=11.0)
        with open(tmp_path / "positions.json", 'r') as f:
            data = json.load(f)
        assert data[0]['status'] == 'closed'

    def test_saves_close_price_and_pnl_pct(self, tmp_path, monkeypatch):
        pt = self._setup(tmp_path, monkeypatch, entry_price=10.0)
        pt.close_position('600000.SH', exit_price=11.0)
        with open(tmp_path / "positions.json", 'r') as f:
            pos = json.load(f)[0]
        assert pos['close_price'] == 11.0
        assert abs(pos['pnl_pct'] - 10.0) < 0.01  # (11-10)/10*100 = 10%

    def test_close_without_exit_price_no_pnl_stored(self, tmp_path, monkeypatch):
        pt = self._setup(tmp_path, monkeypatch)
        pt.close_position('600000.SH')
        with open(tmp_path / "positions.json", 'r') as f:
            pos = json.load(f)[0]
        assert pos['status'] == 'closed'
        assert 'close_price' not in pos

    def test_unknown_code_returns_false(self, tmp_path, monkeypatch):
        pt = self._setup(tmp_path, monkeypatch)
        assert pt.close_position('999999.SH') is False

    def test_already_closed_not_re_closed(self, tmp_path, monkeypatch):
        """已平仓的记录不应被再次平仓。"""
        pt = self._setup(tmp_path, monkeypatch)
        pt.close_position('600000.SH', exit_price=11.0)
        result = pt.close_position('600000.SH', exit_price=12.0)
        assert result is False


# ── update_memory ─────────────────────────────────────────────────────────────

class TestUpdateMemory:
    def _setup(self, tmp_path, monkeypatch):
        import agent_memory as am
        monkeypatch.setattr(am, '_MEMORY_FILE', tmp_path / "agent_memory.json")
        monkeypatch.setattr(am, '_POSITIONS_FILE', tmp_path / "positions.json")
        return am

    def _write_positions(self, tmp_path, positions: list):
        _write_json(tmp_path / "positions.json", positions)

    def test_version_is_2(self, tmp_path, monkeypatch):
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [{
            'ts_code': '600000.SH', 'entry_price': 10.0, 'status': 'closed',
            'close_price': 11.0, 'signals': '量能放大', 'category': '银行',
        }])
        mem = am.update_memory()
        assert mem['version'] == 2

    def test_realized_count_for_closed_positions(self, tmp_path, monkeypatch):
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [
            {'ts_code': '600000.SH', 'entry_price': 10.0, 'status': 'closed',
             'close_price': 11.0, 'signals': 'A', 'category': '银行'},
            {'ts_code': '000001.SZ', 'entry_price': 12.0, 'status': 'closed',
             'close_price': 11.0, 'signals': 'B', 'category': '银行'},
        ])
        mem = am.update_memory()
        assert mem['realized_count'] == 2

    def test_win_rate_calculation(self, tmp_path, monkeypatch):
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [
            {'ts_code': '600000.SH', 'entry_price': 10.0, 'status': 'closed',
             'close_price': 11.0, 'signals': 'A', 'category': '银行'},  # win
            {'ts_code': '000001.SZ', 'entry_price': 12.0, 'status': 'closed',
             'close_price': 11.0, 'signals': 'B', 'category': '银行'},  # loss
        ])
        mem = am.update_memory()
        assert abs(mem['win_rate'] - 0.5) < 0.001

    def test_signal_performance_parsed_from_comma_separated(self, tmp_path, monkeypatch):
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [{
            'ts_code': '600000.SH', 'entry_price': 10.0, 'status': 'closed',
            'close_price': 11.0, 'signals': '量能放大,突破新高', 'category': '银行',
        }])
        mem = am.update_memory()
        assert '量能放大' in mem['signal_performance']
        assert '突破新高' in mem['signal_performance']

    def test_floating_pnl_via_price_map(self, tmp_path, monkeypatch):
        """传入 price_map 时，未平仓持仓也参与统计，但不计入 realized_count。"""
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [{
            'ts_code': '600000.SH', 'entry_price': 10.0, 'status': 'open',
            'signals': '量能放大', 'category': '银行',
        }])
        mem = am.update_memory(price_map={'600000.SH': 11.0})
        assert mem['total_evaluated'] == 1
        assert mem['realized_count'] == 0

    def test_no_positions_returns_blank_memory(self, tmp_path, monkeypatch):
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [])
        mem = am.update_memory()
        assert mem['total_evaluated'] == 0

    def test_avg_return_computed_correctly(self, tmp_path, monkeypatch):
        am = self._setup(tmp_path, monkeypatch)
        self._write_positions(tmp_path, [
            {'ts_code': '600000.SH', 'entry_price': 10.0, 'status': 'closed',
             'close_price': 12.0, 'signals': 'A', 'category': '银行'},  # +20%
            {'ts_code': '000001.SZ', 'entry_price': 10.0, 'status': 'closed',
             'close_price': 9.0, 'signals': 'B', 'category': '银行'},   # -10%
        ])
        mem = am.update_memory()
        assert abs(mem['avg_return'] - 5.0) < 0.01  # (20 + (-10)) / 2 = 5%


# ── load_memory 版本迁移 ───────────────────────────────────────────────────────

class TestLoadMemoryMigration:
    def test_v1_format_migrates_to_v2(self, tmp_path, monkeypatch):
        import agent_memory as am
        monkeypatch.setattr(am, '_MEMORY_FILE', tmp_path / "agent_memory.json")

        v1_data = {
            "version": 1,
            "win_rate": 0.6,
            "avg_return": 2.5,
            "total_evaluated": 10,
            "signal_performance": {
                "量能放大": {"avg_return": 3.0, "win_rate": 0.7, "count": 5}
            },
            "category_performance": {},
            "updated_at": "2026-04-01 10:00",
        }
        _write_json(tmp_path / "agent_memory.json", v1_data)

        mem = am.load_memory()
        assert mem['version'] == 2, "迁移后版本号应为 2"
        assert mem['win_rate'] == 0.6, "历史 win_rate 应被保留"
        assert '量能放大' in mem['signal_performance'], "信号绩效数据应被保留"
        assert 'realized_count' in mem, "v2 新增字段应存在"

    def test_v2_format_loads_without_migration(self, tmp_path, monkeypatch):
        import agent_memory as am
        monkeypatch.setattr(am, '_MEMORY_FILE', tmp_path / "agent_memory.json")

        v2_data = {
            "version": 2,
            "updated_at": "2026-04-24 15:00",
            "total_evaluated": 5,
            "realized_count": 3,
            "win_rate": 0.6,
            "avg_return": 1.5,
            "signal_performance": {},
            "category_performance": {},
        }
        _write_json(tmp_path / "agent_memory.json", v2_data)

        mem = am.load_memory()
        assert mem['realized_count'] == 3
        assert mem['total_evaluated'] == 5

    def test_missing_file_returns_blank_memory(self, tmp_path, monkeypatch):
        import agent_memory as am
        monkeypatch.setattr(am, '_MEMORY_FILE', tmp_path / "nonexistent.json")

        mem = am.load_memory()
        assert mem['version'] == 2
        assert mem['total_evaluated'] == 0
        assert mem['win_rate'] == 0.5
        assert mem['realized_count'] == 0
