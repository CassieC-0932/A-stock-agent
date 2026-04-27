# -*- coding: utf-8 -*-
"""
pytest 全局配置

- 注册自定义 marker
- 设置 sys.path，确保 a_stock_agent 包可导入
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'a_stock_agent'))


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "integration: 需要真实网络的集成测试，默认不在 CI 中运行。"
        "手动运行：pytest -m integration"
    )
