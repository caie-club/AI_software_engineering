"""真实本机 MySQL 集成测试（隔离测试库）与凭据模块单元测试。"""
from __future__ import annotations

import copy
import os
from decimal import Decimal
from types import SimpleNamespace

import pymysql
import pytest

from qrtrans import credentials, mysql_import
from qrtrans.credentials import read_mysql_credentials
from qrtrans.mysql_import import import_payload, validate_for_import
from qrtrans.protocol import QrTransferError


def _error_code(fn, *args, **kwargs) -> QrTransferError:
    with pytest.raises(QrTransferError) as excinfo:
        fn(*args, **kwargs)
    return excinfo.value


@pytest.fixture()
def mysql_env(mysql_test_db_name, monkeypatch):
    """连接参数与隔离测试库；不可用时显式 skip 并说明原因。"""
    try:
        username, password = read_mysql_credentials()
    except QrTransferError as exc:
        pytest.skip(f"真实 MySQL 集成测试跳过：keyring 凭据不可用（{exc.code}），未执行任何清理。")

    host = os.environ.get("QR_MYSQL_HOST") or "127.0.0.1"
    port = int(os.environ.get("QR_MYSQL_PORT") or "3306")
    try:
        admin = pymysql.connect(
            host=host,
            port=port,
            user=username,
            password=password,
            charset="utf8mb4",
            connect_timeout=5,
            autocommit=True,
        )
    except Exception as exc:
        pytest.skip(f"真实 MySQL 集成测试跳过：无法连接本机 MySQL（{type(exc).__name__}），未执行任何清理。")

    database = mysql_test_db_name
    try:
        with admin.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{database}`")
        admin.commit()
    except Exception as exc:
        admin.close()
        pytest.skip(f"真实 MySQL 集成测试跳过：无法准备隔离测试库（{type(exc).__name__}）。")

    env = {"database": database, "host": host, "port": port, "admin": admin}
    monkeypatch.setenv("QR_MYSQL_HOST", host)
    monkeypatch.setenv("QR_MYSQL_PORT", str(port))
    monkeypatch.setenv("QR_MYSQL_DATABASE", database)
    monkeypatch.setenv("QR_MYSQL_TABLE", "orders")
    try:
        yield env
    finally:
        try:
            with admin.cursor() as cursor:
                cursor.execute(f"DROP DATABASE IF EXISTS `{database}`")
            admin.commit()
        finally:
            admin.close()


def _db_exists(mysql_env) -> bool:
    with mysql_env["admin"].cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
            (mysql_env["database"],),
        )
        return cursor.fetchone()[0] > 0


def _table_exists(mysql_env, table: str = "orders") -> bool:
    with mysql_env["admin"].cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s",
            (mysql_env["database"], table),
        )
        return cursor.fetchone()[0] > 0


def _fetch_all(mysql_env, sql: str, params=None):
    conn = pymysql.connect(
        host=mysql_env["host"],
        port=mysql_env["port"],
        user=read_mysql_credentials()[0],
        password=read_mysql_credentials()[1],
        database=mysql_env["database"],
        charset="utf8mb4",
        connect_timeout=5,
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()
    finally:
        conn.close()


def test_first_import_creates_db_table_and_is_idempotent(mysql_env, sample_model):
    assert not _db_exists(mysql_env)
    report = import_payload(sample_model)
    assert report["database"] == mysql_env["database"]
    assert report["table"] == "orders"
    assert report["imported_rows"] == 300
    assert report["verified_rows"] == 300
    expected_qty = sum(row[3] for row in sample_model["rows"])
    expected_amount = sum(Decimal(str(row[4])) for row in sample_model["rows"])
    assert report["sum_quantity"] == expected_qty
    assert Decimal(str(report["sum_amount"])) == expected_amount
    assert report["verified"] is True

    tables = _fetch_all(mysql_env, "SHOW TABLES")
    assert [row[0] for row in tables] == ["orders"]
    db_charset = _fetch_all(
        mysql_env,
        "SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME "
        "FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
        (mysql_env["database"],),
    )
    assert db_charset[0][0] == "utf8mb4"
    columns = _fetch_all(
        mysql_env,
        "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE "
        "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'orders' "
        "ORDER BY ORDINAL_POSITION",
        (mysql_env["database"],),
    )
    assert [c[0] for c in columns] == [
        "order_id",
        "customer_name",
        "product_name",
        "quantity",
        "amount",
    ]
    assert columns[0][1] == "varchar" and columns[0][2] == 20
    assert columns[4][1] == "decimal" and columns[4][3] == 12 and columns[4][4] == 2

    rows = _fetch_all(
        mysql_env,
        "SELECT order_id, customer_name, product_name, quantity, amount "
        "FROM orders ORDER BY order_id",
    )
    assert len(rows) == 300
    for db_row, src_row in zip(rows, sample_model["rows"]):
        assert db_row[0] == src_row[0]
        assert db_row[1] == src_row[1]
        assert db_row[2] == src_row[2]
        assert db_row[3] == src_row[3]
        assert db_row[4] == Decimal(str(src_row[4]))

    # 幂等覆盖：再次导入仍为 300 行
    report2 = import_payload(sample_model)
    assert report2 == report
    rows2 = _fetch_all(mysql_env, "SELECT COUNT(*) FROM orders")
    assert rows2[0][0] == 300


def test_import_header_order_independent(mysql_env, sample_model):
    order = [4, 0, 3, 2, 1]
    payload = {
        "schema": sample_model["schema"],
        "sheet_name": sample_model["sheet_name"],
        "headers": [sample_model["headers"][i] for i in order],
        "rows": [[row[i] for i in order] for row in sample_model["rows"]],
    }
    report = import_payload(payload)
    assert report["imported_rows"] == 300
    row = _fetch_all(
        mysql_env,
        "SELECT order_id, customer_name, product_name, quantity, amount "
        "FROM orders WHERE order_id = %s",
        ("ORD0001",),
    )[0]
    src = sample_model["rows"][0]
    assert row[0] == src[0]
    assert row[1] == src[1]
    assert row[2] == src[2]
    assert row[3] == src[3]
    assert row[4] == Decimal(str(src[4]))


def test_validation_errors_do_not_read_credentials_or_touch_database(mysql_env, sample_model, monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("校验失败时不应读取凭据或连接数据库")

    monkeypatch.setattr(credentials, "read_mysql_credentials", forbidden)
    monkeypatch.setattr(mysql_import.pymysql, "connect", forbidden)

    cases = []

    missing = copy.deepcopy(sample_model)
    idx = missing["headers"].index("金额")
    missing["headers"].pop(idx)
    for row in missing["rows"]:
        row.pop(idx)
    cases.append((missing, None, "金额"))

    extra = copy.deepcopy(sample_model)
    extra["headers"].append("备注")
    for row in extra["rows"]:
        row.append("多余")
    cases.append((extra, None, "备注"))

    dup = copy.deepcopy(sample_model)
    dup["rows"][1][0] = dup["rows"][0][0]
    cases.append((dup, 2, "订单编号"))

    bad_qty_bool = copy.deepcopy(sample_model)
    bad_qty_bool["rows"][4][3] = True
    cases.append((bad_qty_bool, 5, "数量"))

    bad_qty_negative = copy.deepcopy(sample_model)
    bad_qty_negative["rows"][6][3] = -1
    cases.append((bad_qty_negative, 7, "数量"))

    bad_amount_negative = copy.deepcopy(sample_model)
    bad_amount_negative["rows"][9][4] = -0.01
    cases.append((bad_amount_negative, 10, "金额"))

    bad_amount_scale = copy.deepcopy(sample_model)
    bad_amount_scale["rows"][10][4] = 12.345
    cases.append((bad_amount_scale, 11, "金额"))

    bad_amount_text = copy.deepcopy(sample_model)
    bad_amount_text["rows"][11][4] = "abc"
    cases.append((bad_amount_text, 12, "金额"))

    bad_customer = copy.deepcopy(sample_model)
    bad_customer["rows"][12][1] = ""
    cases.append((bad_customer, 13, "客户名称"))

    long_order_id = copy.deepcopy(sample_model)
    long_order_id["rows"][13][0] = "X" * 21
    cases.append((long_order_id, 14, "订单编号"))

    for payload, expected_row, expected_field in cases:
        err = _error_code(import_payload, payload)
        assert err.code == "VALIDATION_ERROR"
        assert set(err.details.keys()) == {"row", "field", "reason"}
        assert err.details["row"] == expected_row
        assert err.details["field"] == expected_field
        assert isinstance(err.details["reason"], str) and err.details["reason"]

    assert not _db_exists(mysql_env)
    assert not _table_exists(mysql_env)


def test_ddl_success_then_verification_failure_rolls_back(mysql_env, sample_model, monkeypatch):
    assert not _db_exists(mysql_env)

    def failing_verify(cursor, table, normalized):
        raise QrTransferError("DB_IMPORT_FAILED", "注入核对失败")

    monkeypatch.setattr(mysql_import, "_verify_imported", failing_verify)
    err = _error_code(import_payload, sample_model)
    assert err.code == "DB_IMPORT_FAILED"
    assert err.details == {}
    # 建库建表在事务前执行，失败后允许保留新建且无数据的空库/空表
    assert _db_exists(mysql_env)
    assert _table_exists(mysql_env)
    count = _fetch_all(mysql_env, "SELECT COUNT(*) FROM orders")[0][0]
    assert count == 0


def test_rollback_preserves_existing_data_on_verification_failure(mysql_env, sample_model, monkeypatch):
    import_payload(sample_model)
    before_rows = _fetch_all(
        mysql_env,
        "SELECT order_id, customer_name, product_name, quantity, amount "
        "FROM orders ORDER BY order_id",
    )
    assert len(before_rows) == 300

    new_payload = {
        "schema": sample_model["schema"],
        "sheet_name": sample_model["sheet_name"],
        "headers": list(sample_model["headers"]),
        "rows": [["TMP0001", "临时客户", "临时产品", 1, 1.0]],
    }

    def failing_verify(cursor, table, normalized):
        raise QrTransferError("DB_IMPORT_FAILED", "注入核对失败")

    monkeypatch.setattr(mysql_import, "_verify_imported", failing_verify)
    err = _error_code(import_payload, new_payload)
    assert err.code == "DB_IMPORT_FAILED"
    after_rows = _fetch_all(
        mysql_env,
        "SELECT order_id, customer_name, product_name, quantity, amount "
        "FROM orders ORDER BY order_id",
    )
    assert after_rows == before_rows
    assert len(after_rows) == 300


def test_incompatible_existing_table_fails_without_dropping_or_losing_data(mysql_env, sample_model):
    database = mysql_env["database"]
    with mysql_env["admin"].cursor() as cursor:
        cursor.execute(f"CREATE DATABASE `{database}`")
        cursor.execute(
            f"CREATE TABLE `{database}`.`orders` ("
            "order_id VARCHAR(20) NOT NULL PRIMARY KEY, "
            "note VARCHAR(50) NOT NULL) ENGINE=InnoDB"
        )
        cursor.execute(f"INSERT INTO `{database}`.`orders` (order_id, note) VALUES (%s, %s)", ("KEEP1", "保留"))
    mysql_env["admin"].commit()

    err = _error_code(import_payload, sample_model)
    assert err.code == "DB_IMPORT_FAILED"
    assert err.details == {}

    assert _table_exists(mysql_env)
    rows = _fetch_all(mysql_env, "SELECT order_id, note FROM orders")
    assert rows == (("KEEP1", "保留"),)


def test_invalid_identifier_rejected(mysql_env, sample_model, monkeypatch):
    monkeypatch.setenv("QR_MYSQL_DATABASE", "qr_transfer; DROP DATABASE qr_transfer")
    called = {"cred": False}

    def forbidden(*_args, **_kwargs):
        called["cred"] = True
        raise AssertionError("不应读取凭据")

    monkeypatch.setattr(credentials, "read_mysql_credentials", forbidden)
    err = _error_code(import_payload, sample_model)
    assert err.code == "DB_IMPORT_FAILED"
    assert not called["cred"]

    monkeypatch.setenv("QR_MYSQL_DATABASE", mysql_env["database"])
    monkeypatch.setenv("QR_MYSQL_TABLE", "orders; DROP TABLE orders")
    err = _error_code(import_payload, sample_model)
    assert err.code == "DB_IMPORT_FAILED"
    assert not called["cred"]


def test_table_env_override(mysql_env, sample_model, monkeypatch):
    monkeypatch.setenv("QR_MYSQL_TABLE", "orders_custom")
    report = import_payload(sample_model)
    assert report["table"] == "orders_custom"
    assert _table_exists(mysql_env, "orders_custom")
    count = _fetch_all(mysql_env, "SELECT COUNT(*) FROM orders_custom")[0][0]
    assert count == 300


def test_validate_for_import_accepts_valid_amount_formats():
    payload = {
        "schema": "qr-transfer/v1",
        "sheet_name": "s",
        "headers": ["订单编号", "客户名称", "产品名称", "数量", "金额"],
        "rows": [
            ["A1", "客户", "产品", 0, "0"],
            ["A2", "客户", "产品", 1, "12.3"],
            ["A3", "客户", "产品", 2, 12],
            ["A4", "客户", "产品", 3, "12.340"],
            ["A5", "客户", "产品", 4, 12.34],
        ],
    }
    normalized = validate_for_import(payload)
    assert [item["amount"] for item in normalized] == [
        Decimal("0.00"),
        Decimal("12.30"),
        Decimal("12.00"),
        Decimal("12.34"),
        Decimal("12.34"),
    ]


def test_credentials_module_mock(monkeypatch):
    monkeypatch.setattr(
        credentials.keyring,
        "get_credential",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("backend error")),
    )
    err = _error_code(read_mysql_credentials)
    assert err.code == "CREDENTIAL_NOT_FOUND"
    assert err.details == {}

    monkeypatch.setattr(credentials.keyring, "get_credential", lambda *_a, **_k: None)
    assert _error_code(read_mysql_credentials).code == "CREDENTIAL_NOT_FOUND"

    monkeypatch.setattr(
        credentials.keyring,
        "get_credential",
        lambda *_a, **_k: SimpleNamespace(username="", password="x"),
    )
    assert _error_code(read_mysql_credentials).code == "CREDENTIAL_NOT_FOUND"

    monkeypatch.setattr(
        credentials.keyring,
        "get_credential",
        lambda *_a, **_k: SimpleNamespace(username="u", password=""),
    )
    assert _error_code(read_mysql_credentials).code == "CREDENTIAL_NOT_FOUND"

    monkeypatch.setattr(
        credentials.keyring,
        "get_credential",
        lambda *_a, **_k: SimpleNamespace(username="u", password="p"),
    )
    assert read_mysql_credentials() == ("u", "p")
