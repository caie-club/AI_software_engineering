"""读取 Excel 工作簿第一个工作表的值语义。"""
from __future__ import annotations

import datetime as _dt
import math
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .protocol import SCHEMA, QrTransferError


def _convert_cell(value: Any, number_format: str = "") -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise QrTransferError(
                "INVALID_CELL_VALUE",
                "单元格值类型不支持：不允许 NaN 或 Infinity。",
            )
        return value
    if isinstance(value, _dt.datetime):
        fmt = (number_format or "").lower()
        is_midnight = (
            value.hour == 0
            and value.minute == 0
            and value.second == 0
            and value.microsecond == 0
        )
        has_time_format = "h" in fmt or "s" in fmt
        if is_midnight and not has_time_format:
            return value.strftime("%Y-%m-%d")
        return value.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(value, _dt.date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, _dt.time):
        return value.strftime("%H:%M:%S")
    raise QrTransferError("INVALID_CELL_VALUE", "单元格值类型不支持。")


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def read_workbook(path: str | Path) -> dict[str, Any]:
    """读取 .xlsx 第一个工作表，返回 TransferPayload 字典。"""
    path = Path(path)
    try:
        wb = load_workbook(filename=path, data_only=True)
    except Exception as exc:
        raise QrTransferError(
            "INVALID_FILE",
            "无法读取 Excel 文件，文件可能已损坏或不是有效的 .xlsx 文件。",
        ) from exc

    try:
        worksheets = list(wb.worksheets)
        if not worksheets:
            raise QrTransferError("EMPTY_WORKBOOK", "Excel 工作簿中没有有效工作表。")
        ws = worksheets[0]
        sheet_name = ws.title or ""
        if not sheet_name.strip():
            raise QrTransferError("EMPTY_WORKBOOK", "Excel 工作表名称为空。")

        cell_rows = [list(row) for row in ws.iter_rows()]
        raw_rows = [[cell.value for cell in row] for row in cell_rows]
        format_rows = [[getattr(cell, "number_format", "") for cell in row] for row in cell_rows]
        if not raw_rows or all(
            _is_blank(cell) for row in raw_rows for cell in row
        ):
            raise QrTransferError("EMPTY_WORKBOOK", "Excel 工作簿为空。")

        header_row = list(raw_rows[0])
        while header_row and header_row[-1] is None:
            header_row.pop()
        if not header_row:
            raise QrTransferError("INVALID_HEADERS", "表头为空，第一行必须为非空表头。")

        headers: list[str] = []
        for cell in header_row:
            if not isinstance(cell, str):
                raise QrTransferError("INVALID_HEADERS", "表头必须为非空文本且不能有空白列。")
            name = cell.strip()
            if not name:
                raise QrTransferError("INVALID_HEADERS", "表头中存在空列名。")
            headers.append(name)
        if len(set(headers)) != len(headers):
            raise QrTransferError("INVALID_HEADERS", "表头存在重复列名。")

        width = len(headers)
        rows: list[list[Any]] = []
        for row_index, raw_row in enumerate(raw_rows[1:], start=1):
            raw_formats = format_rows[row_index] if row_index < len(format_rows) else []
            formats = raw_formats + [""] * (len(raw_row) - len(raw_formats))
            normalized = raw_row + [None] * (width - len(raw_row))
            extra = normalized[width:]
            if any(not _is_blank(cell) for cell in extra):
                raise QrTransferError(
                    "INVALID_CELL_VALUE",
                    "数据行包含超出表头列数的非空单元格。",
                )
            row = normalized[:width]
            if all(_is_blank(cell) for cell in row):
                continue
            rows.append(
                [_convert_cell(cell, formats[col_index]) for col_index, cell in enumerate(row)]
            )

        if not rows:
            raise QrTransferError("EMPTY_WORKBOOK", "Excel 工作簿没有有效数据行。")

        return {
            "schema": SCHEMA,
            "sheet_name": sheet_name,
            "headers": headers,
            "rows": rows,
        }
    finally:
        wb.close()
