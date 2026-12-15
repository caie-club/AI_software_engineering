"""pytest 共享固件。"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qrtrans.excel_io import read_workbook
from qrtrans.protocol import encode_frames

TEST_DATABASE_RE = re.compile(r"^[A-Za-z0-9_]+_test$")


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def sample_workbook(project_root: Path) -> Path:
    return project_root / "data" / "订单数据_300行.xlsx"


@pytest.fixture(scope="session")
def sample_model(sample_workbook: Path) -> dict:
    return read_workbook(sample_workbook)


@pytest.fixture(scope="session")
def sample_frames(sample_model: dict) -> list[str]:
    return encode_frames(sample_model)


@pytest.fixture(scope="session")
def mysql_test_db_name() -> str:
    """隔离测试库名护栏：仅允许 *_test 且非演示库/业务库。"""
    name = os.environ.get("QR_MYSQL_TEST_DATABASE", "qr_transfer_test")
    if name == "qr_transfer" or not TEST_DATABASE_RE.match(name):
        pytest.skip(
            f"测试库名 {name!r} 不符合安全护栏（须匹配 ^[A-Za-z0-9_]+_test$ 且不是 qr_transfer），"
            "已跳过真实 MySQL 集成测试，不执行任何清理。"
        )
    return name
