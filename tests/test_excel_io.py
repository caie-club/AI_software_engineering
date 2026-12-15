"""Excel 读取与固定样例测试。"""
from __future__ import annotations

import datetime as dt
import math
from pathlib import Path

import pytest
from openpyxl import Workbook

from qrtrans import excel_io
from qrtrans.excel_io import read_workbook
from qrtrans.protocol import QrTransferError
from scripts.generate_sample_data import (
    CUSTOMERS,
    HEADERS,
    PRODUCTS,
    ROW_COUNT,
    SHEET_NAME,
    generate_rows,
)


def _save_single_sheet(tmp_path: Path, rows: list[list[object]], name: str = "sheet1") -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = name
    for row in rows:
        ws.append(row)
    path = tmp_path / "test.xlsx"
    wb.save(path)
    wb.close()
    return path


def _err_code(path: Path) -> QrTransferError:
    with pytest.raises(QrTransferError) as excinfo:
        read_workbook(path)
    return excinfo.value


def test_sample_workbook_logical_data(sample_workbook: Path):
    model = read_workbook(sample_workbook)
    assert model["schema"] == "qr-transfer/v1"
    assert model["sheet_name"] == SHEET_NAME
    assert model["headers"] == HEADERS == ["订单编号", "客户名称", "产品名称", "数量", "金额"]
    assert len(model["rows"]) == ROW_COUNT == 300
    assert all(len(row) == 5 for row in model["rows"])
    assert model["rows"] == generate_rows()
    assert [row[0] for row in model["rows"]] == [f"ORD{i:04d}" for i in range(1, 301)]

    prices = dict(PRODUCTS)
    for row in model["rows"]:
        order_id, customer, product, quantity, amount = row
        assert customer in CUSTOMERS
        assert product in prices
        assert isinstance(quantity, int) and not isinstance(quantity, bool)
        assert 1 <= quantity <= 20
        assert amount == pytest.approx(float(prices[product] * quantity), abs=1e-9)
        assert round(amount, 2) == amount


def test_sample_generation_deterministic():
    assert generate_rows() == generate_rows()
    assert len(generate_rows()) == 300


def test_blank_workbook_is_empty_workbook(tmp_path: Path):
    path = _save_single_sheet(tmp_path, [])
    assert _err_code(path).code == "EMPTY_WORKBOOK"


def test_header_only_is_empty_workbook(tmp_path: Path):
    path = _save_single_sheet(tmp_path, [["a", "b"]])
    assert _err_code(path).code == "EMPTY_WORKBOOK"


def test_empty_header_row_is_invalid_headers(tmp_path: Path):
    wb = Workbook()
    ws = wb.active
    ws.cell(row=2, column=1, value="数据")
    path = tmp_path / "empty_header.xlsx"
    wb.save(path)
    wb.close()
    assert _err_code(path).code == "INVALID_HEADERS"


def test_empty_header_cell_is_invalid_headers(tmp_path: Path):
    path = _save_single_sheet(tmp_path, [["a", "  "], [1, 2]])
    assert _err_code(path).code == "INVALID_HEADERS"


def test_duplicate_header_after_trim_is_invalid_headers(tmp_path: Path):
    path = _save_single_sheet(tmp_path, [[" 名称 ", "名称"], ["x", "y"]])
    assert _err_code(path).code == "INVALID_HEADERS"


def test_non_text_header_is_invalid_headers(tmp_path: Path):
    path = _save_single_sheet(tmp_path, [[123, "b"], ["x", "y"]])
    assert _err_code(path).code == "INVALID_HEADERS"


def test_invalid_suffix_headers_are_trimmed_and_blank_rows_skipped(tmp_path: Path):
    path = _save_single_sheet(
        tmp_path,
        [
            [" 列一 ", "列二"],
            [None, None],
            ["值1", "值2"],
            ["", "   "],
            ["值3", None],
        ],
    )
    model = read_workbook(path)
    assert model["headers"] == ["列一", "列二"]
    assert model["rows"] == [["值1", "值2"], ["值3", None]]


def test_supported_cell_types_and_dates(tmp_path: Path):
    path = _save_single_sheet(
        tmp_path,
        [
            ["文本", "整数", "小数", "布尔", "空", "日期", "日期时间", "时间"],
            [
                "中文",
                7,
                1.25,
                True,
                None,
                dt.date(2026, 12, 15),
                dt.datetime(2026, 12, 15, 8, 30, 0),
                dt.time(9, 45, 30),
            ],
        ],
    )
    model = read_workbook(path)
    assert model["rows"][0] == [
        "中文",
        7,
        1.25,
        True,
        None,
        "2026-12-15",
        "2026-12-15T08:30:00",
        "09:45:30",
    ]


def test_invalid_cell_value_types_raise(tmp_path: Path):
    with pytest.raises(QrTransferError) as excinfo:
        excel_io._convert_cell(math.nan)
    assert excinfo.value.code == "INVALID_CELL_VALUE"
    with pytest.raises(QrTransferError) as excinfo:
        excel_io._convert_cell(float("inf"))
    assert excinfo.value.code == "INVALID_CELL_VALUE"
    with pytest.raises(QrTransferError) as excinfo:
        excel_io._convert_cell(dt.timedelta(days=1))
    assert excinfo.value.code == "INVALID_CELL_VALUE"
    with pytest.raises(QrTransferError) as excinfo:
        excel_io._convert_cell({"x": 1})
    assert excinfo.value.code == "INVALID_CELL_VALUE"


def test_extra_data_columns_beyond_headers_rejected(tmp_path: Path):
    wb = Workbook()
    ws = wb.active
    ws.append(["a", "b"])
    ws.append([1, 2, 3])
    path = tmp_path / "extra.xlsx"
    wb.save(path)
    wb.close()
    assert _err_code(path).code == "INVALID_CELL_VALUE"


def test_corrupt_xlsx_is_invalid_file(tmp_path: Path):
    path = tmp_path / "broken.xlsx"
    path.write_bytes(b"this is not an xlsx file")
    assert _err_code(path).code == "INVALID_FILE"
