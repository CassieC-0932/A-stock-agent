# -*- coding: utf-8 -*-
"""
A-Stock Agent
~~~~~~~~~~~~~
A股智能选股 Agent：感知-推理-行动-记录闭环系统

基本用法::

    from a_stock_agent import run_daily
    run_daily()

持仓管理::

    from a_stock_agent import close_position
    close_position("600000.SH", exit_price=12.50, reason="止盈")

手动推送::

    from a_stock_agent import notify
    notify("标题", "内容")
"""

import os as _os
import sys as _sys

_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from run_daily import main as run_daily                          # noqa: F401
from portfolio_tracker import (                                  # noqa: F401
    check_positions,
    save_positions,
    close_position,
    get_open_positions,
)
from agent_memory import load_memory, update_memory             # noqa: F401
from agent_brain import decide_params                           # noqa: F401
from data_fetcher import (                                      # noqa: F401
    get_stock_basic,
    get_market_environment,
    get_daily_data,
)
from notifier import notify                                     # noqa: F401

__version__ = "2.0.0"
__all__ = [
    "run_daily",
    "check_positions",
    "save_positions",
    "close_position",
    "get_open_positions",
    "load_memory",
    "update_memory",
    "decide_params",
    "get_stock_basic",
    "get_market_environment",
    "get_daily_data",
    "notify",
]
