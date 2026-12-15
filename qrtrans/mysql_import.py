"""MySQL 导入前校验、建库建表与事务覆盖写入。"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

import pymysql

from . import credentials
from .protocol import QrTransferError

REQUIRED_FIELDS = ("订单编号", "客户名称", "产品名称", "数量", "金额")
IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3306
DEFAULT_DATABASE = "qr_transfer"
DEFAULT_TABLE = "orders"


@dataclass(frozen=True)
class MysqlConfig:
    host: str
    port: int
    database: str
    table: str


def get_mysql_config() -> MysqlConfig:
    host = os.environ.get("QR_MYSQL_HOST") or DEFAULT_HOST
    port_text = os.environ.get("QR_MYSQL_PORT")
    if port_text:
        try:
            port = int(port_text)
        except ValueError:
            raise QrTransferError("DB_CONNECTION_FAILED", "MySQL 端口配置不合法。") from None
    else:
        port = DEFAULT_PORT
    if not 1 <= port <= 65535:
        raise QrTransferError("DB_CONNECTION_FAILED", "MySQL 端口配置不合法。")
    database = os.environ.get("QR_MYSQL_DATABASE") or DEFAULT_DATABASE
    table = os.environ.get("QR_MYSQL_TABLE") or DEFAULT_TABLE
    return MysqlConfig(host=host, port=port, database=database, table=table)


def _validate_identifier(name: str, label: str) -> None:
    if not isinstance(name, str) or not IDENTIFIER_RE.match(name):
        raise QrTransferError(
            "DB_IMPORT_FAILED",
            f"{label}不合法：仅允许字母、数字和下划线，且长度不超过 64。",
        )


def _validation_error(row: int | None, field: str | None, reason: str) -> QrTransferError:
    return QrTransferError(
        "VALIDATION_ERROR",
        details={"row": row, "field": field, "reason": reason},
    )


def _parse_amount(value: Any) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValueError("金额类型不合法")
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("金额不是有限数值")
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError("金额为空")
    else:
        raise ValueError("金额类型不合法")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise ValueError("金额无法解析") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError("金额必须为非负数")
    try:
        quantized = amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("金额超出范围") from None
    if quantized != amount:
        raise ValueError("金额最多保留两位小数")
    return quantized


def validate_for_import(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """表头与逐行校验；返回按目标列映射并规范化的数据行。"""
    headers = payload.get("headers") if isinstance(payload, dict) else None
    rows = payload.get("rows") if isinstance(payload, dict) else None
    if not isinstance(headers, list) or not all(isinstance(h, str) for h in headers):
        raise _validation_error(None, None, "表头结构不合法")
    if len(set(headers)) != len(headers):
        raise _validation_error(None, None, "表头存在重复字段")
    if not isinstance(rows, list):
        raise _validation_error(None, None, "数据行结构不合法")

    header_set = set(headers)
    required_set = set(REQUIRED_FIELDS)
    missing = [name for name in REQUIRED_FIELDS if name not in header_set]
    if missing:
        raise _validation_error(None, missing[0], f"缺少必要字段：{missing[0]}")
    extra = [name for name in headers if name not in required_set]
    if extra:
        raise _validation_error(None, extra[0], f"包含多余字段：{extra[0]}")

    index_of = {name: headers.index(name) for name in REQUIRED_FIELDS}
    normalized: list[dict[str, Any]] = []
    seen_order_ids: set[str] = set()

    for row_no, raw_row in enumerate(rows, start=1):
        if not isinstance(raw_row, list) or len(raw_row) != len(headers):
            raise _validation_error(row_no, None, "数据行长度与表头列数不一致")

        order_id = raw_row[index_of["订单编号"]]
        if not isinstance(order_id, str) or not order_id.strip() or len(order_id) > 20:
            raise _validation_error(row_no, "订单编号", "订单编号必须为非空字符串且长度不超过 20")
        if order_id in seen_order_ids:
            raise _validation_error(row_no, "订单编号", "订单编号重复")
        seen_order_ids.add(order_id)

        customer_name = raw_row[index_of["客户名称"]]
        if (
            not isinstance(customer_name, str)
            or not customer_name.strip()
            or len(customer_name) > 100
        ):
            raise _validation_error(row_no, "客户名称", "客户名称必须为非空字符串且长度不超过 100")

        product_name = raw_row[index_of["产品名称"]]
        if (
            not isinstance(product_name, str)
            or not product_name.strip()
            or len(product_name) > 100
        ):
            raise _validation_error(row_no, "产品名称", "产品名称必须为非空字符串且长度不超过 100")

        quantity = raw_row[index_of["数量"]]
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
            raise _validation_error(row_no, "数量", "数量必须为非负整数（不接受布尔值）")

        amount_raw = raw_row[index_of["金额"]]
        try:
            amount = _parse_amount(amount_raw)
        except ValueError as exc:
            raise _validation_error(row_no, "金额", str(exc)) from None

        normalized.append(
            {
                "order_id": order_id,
                "customer_name": customer_name,
                "product_name": product_name,
                "quantity": quantity,
                "amount": amount,
            }
        )

    return normalized


def _create_table_sql(table: str) -> str:
    return (
        f"CREATE TABLE IF NOT EXISTS `{table}` (\n"
        "  order_id       VARCHAR(20)  NOT NULL PRIMARY KEY,\n"
        "  customer_name  VARCHAR(100) NOT NULL,\n"
        "  product_name   VARCHAR(100) NOT NULL,\n"
        "  quantity       INT          NOT NULL,\n"
        "  amount         DECIMAL(12,2) NOT NULL\n"
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
    )


def _verify_imported(
    cursor: Any,
    table: str,
    normalized: list[dict[str, Any]],
) -> tuple[int, int, Decimal]:
    cursor.execute(
        f"SELECT COUNT(*), COALESCE(SUM(quantity), 0), COALESCE(SUM(amount), 0) "
        f"FROM `{table}`"
    )
    row = cursor.fetchone()
    verified_rows = int(row[0]) if row is not None else 0
    sum_quantity = int(row[1]) if row is not None else 0
    raw_amount = row[2] if row is not None else 0
    sum_amount = Decimal(str(raw_amount))
    expected_quantity = sum(item["quantity"] for item in normalized)
    expected_amount = sum((item["amount"] for item in normalized), Decimal("0.00"))
    if (
        verified_rows != len(normalized)
        or sum_quantity != expected_quantity
        or sum_amount != expected_amount
    ):
        raise QrTransferError("DB_IMPORT_FAILED", "导入后数据核对失败，已回滚。")
    return verified_rows, sum_quantity, sum_amount


def _safe_rollback(conn: Any) -> None:
    try:
        conn.rollback()
    except Exception as exc:
        _ = exc


def _safe_close(conn: Any) -> None:
    try:
        conn.close()
    except Exception as exc:
        _ = exc


def import_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """校验负载并覆盖式写入目标 MySQL 表，提交前核对并返回导入结果。"""
    normalized = validate_for_import(payload)
    config = get_mysql_config()
    _validate_identifier(config.database, "数据库名")
    _validate_identifier(config.table, "表名")

    username, password = credentials.read_mysql_credentials()
    try:
        conn = pymysql.connect(
            host=config.host,
            port=config.port,
            user=username,
            password=password,
            charset="utf8mb4",
            connect_timeout=5,
            read_timeout=15,
            write_timeout=15,
        )
    except Exception:
        raise QrTransferError("DB_CONNECTION_FAILED") from None

    try:
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{config.database}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                conn.select_db(config.database)
                cursor.execute(_create_table_sql(config.table))
            conn.commit()
        except Exception:
            raise QrTransferError("DB_IMPORT_FAILED", "创建数据库或数据表失败。") from None

        try:
            conn.begin()
            with conn.cursor() as cursor:
                cursor.execute(f"DELETE FROM `{config.table}`")
                if normalized:
                    cursor.executemany(
                        f"INSERT INTO `{config.table}` "
                        "(order_id, customer_name, product_name, quantity, amount) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        [
                            (
                                item["order_id"],
                                item["customer_name"],
                                item["product_name"],
                                item["quantity"],
                                item["amount"],
                            )
                            for item in normalized
                        ],
                    )
                verified_rows, sum_quantity, sum_amount = _verify_imported(
                    cursor, config.table, normalized
                )
            conn.commit()
        except QrTransferError:
            _safe_rollback(conn)
            raise
        except Exception:
            _safe_rollback(conn)
            raise QrTransferError("DB_IMPORT_FAILED", "写入 MySQL 失败，已回滚。") from None

        return {
            "database": config.database,
            "table": config.table,
            "imported_rows": len(normalized),
            "verified_rows": verified_rows,
            "sum_quantity": sum_quantity,
            "sum_amount": float(sum_amount),
            "verified": True,
        }
    finally:
        _safe_close(conn)
