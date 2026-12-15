"""客户端 2 HTTP API 契约测试。"""
from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from client2 import main as client2_main
from qrtrans import credentials
from qrtrans.protocol import SCHEMA, QrTransferError, encode_frames, pack_json_bytes
from qrtrans.qrcode_gen import generate_qr_image

app = client2_main.app


@pytest.fixture()
def client():
    app.state.results.clear()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.state.results.clear()


def _png_bytes(text: str) -> bytes:
    image = generate_qr_image(text)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _blank_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), "white").save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="session")
def sample_pngs(sample_frames):
    return [
        (f"frame_{i:04d}.png", _png_bytes(frame))
        for i, frame in enumerate(sample_frames, start=1)
    ]


def _upload(client, entries):
    files = [("files", (name, data, "image/png")) for name, data in entries]
    return client.post("/api/decode", files=files)


def _assert_error(resp, status: int, code: str, details: dict | None = None):
    assert resp.status_code == status, resp.text
    payload = resp.json()
    assert set(payload.keys()) == {"error"}
    error = payload["error"]
    assert set(error.keys()) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], dict)
    if details is not None:
        assert error["details"] == details
    text = resp.text
    assert "Traceback" not in text
    assert "password" not in text.lower()
    return error


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_index_page_and_static_assets(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    html = resp.text
    assert "二维码传数据 - 客户端 2（教学演示，仅虚构数据）" in html
    assert 'webkitdirectory' in html
    assert 'id="folderInput"' in html
    assert "开始识别" in html
    assert "下载" not in html
    assert "cdn" not in html.lower()
    assert "http://" not in html and "https://" not in html

    css = client.get("/static/style.css")
    assert css.status_code == 200
    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "http://" not in js.text and "https://" not in js.text


def test_decode_all_frames_success(client, sample_pngs, sample_frames, sample_model):
    resp = _upload(client, sample_pngs)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data["result_id"]) == 32
    assert data["uploaded_files"] == len(sample_frames) == 11
    assert data["valid_frames"] == 11
    assert data["total_frames"] == 11
    assert data["duplicate_frames"] == 0
    assert data["ignored_files"] == []
    assert data["rows"] == 300
    assert data["columns"] == 5
    assert data["headers"] == sample_model["headers"]
    assert data["sheet_name"] == "订单数据"
    assert len(data["checksum16"]) == 16

    cached = app.state.results.get(data["result_id"])
    assert cached is not None
    assert cached["payload"] == sample_model


def test_decode_out_of_order_and_duplicate_frames(client, sample_pngs, sample_frames):
    reordered = list(reversed(sample_pngs)) + [sample_pngs[3]]
    resp = _upload(client, reordered)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["uploaded_files"] == 12
    assert data["valid_frames"] == 11
    assert data["total_frames"] == 11
    assert data["duplicate_frames"] == 1
    assert data["ignored_files"] == []
    assert data["rows"] == 300


def test_decode_missing_frames(client, sample_pngs):
    subset = [
        entry for entry in sample_pngs if entry[0] not in ("frame_0002.png", "frame_0003.png")
    ]
    resp = _upload(client, subset)
    error = _assert_error(resp, 422, "MISSING_FRAMES", {"missing": [2, 3]})
    assert "result_id" not in resp.json()
    assert "实现细节" not in error["message"]
    assert len(app.state.results) == 0


def test_decode_mixed_dataset(client, sample_pngs, sample_frames):
    frames = list(sample_frames)
    parts = frames[1].split("|")
    parts[3] = "0123456789abcdef" if parts[3] != "0123456789abcdef" else "fedcba9876543210"
    entries = list(sample_pngs)
    entries[1] = ("frame_0002.png", _png_bytes("|".join(parts)))
    resp = _upload(client, entries)
    _assert_error(resp, 422, "MIXED_DATASET", {})
    assert len(app.state.results) == 0


def test_decode_frame_error_variants(client, sample_pngs, sample_frames):
    # 帧头格式非法
    entries = list(sample_pngs)
    entries[0] = ("frame_0001.png", _png_bytes("QRT1|broken"))
    _assert_error(_upload(client, entries), 422, "INVALID_FRAME", {})
    assert len(app.state.results) == 0

    # total 不一致
    entries = list(sample_pngs)
    parts = sample_frames[1].split("|")
    parts[2] = str(int(parts[2]) + 1)
    entries[1] = ("frame_0002.png", _png_bytes("|".join(parts)))
    _assert_error(_upload(client, entries), 422, "INVALID_FRAME", {})

    # 同 index 不同片段冲突
    conflict_parts = sample_frames[0].split("|")
    conflict_parts[4] = "AAAA"
    conflict_entry = ("conflict.png", _png_bytes("|".join(conflict_parts)))
    _assert_error(_upload(client, list(sample_pngs) + [conflict_entry]), 422, "INVALID_FRAME", {})

    # 非法 Base64
    bad_b64 = ("bad_b64.png", _png_bytes("QRT1|1|1|0123456789abcdef|!!!!"))
    _assert_error(_upload(client, [bad_b64]), 422, "INVALID_BASE64", {})

    # 不支持的 schema
    bad_payload = {"schema": "qr-transfer/v2", "sheet_name": "s", "headers": ["a"], "rows": [["x"]]}
    frames = pack_json_bytes(json.dumps(bad_payload, ensure_ascii=False).encode("utf-8"))
    entries = [(f"frame_{i:04d}.png", _png_bytes(frame)) for i, frame in enumerate(frames, start=1)]
    _assert_error(_upload(client, entries), 422, "UNSUPPORTED_SCHEMA", {})


def test_decode_no_qr_found(client):
    resp = _upload(client, [("blank.png", _blank_png())])
    _assert_error(resp, 422, "NO_QR_FOUND", {})
    unrelated = _png_bytes("https://example.invalid/not-protocol")
    resp = _upload(client, [("unrelated.png", unrelated)])
    _assert_error(resp, 422, "NO_QR_FOUND", {})
    assert len(app.state.results) == 0


def test_decode_ignored_warnings_succeed(client, sample_pngs):
    entries = list(sample_pngs) + [
        ("blank.png", _blank_png()),
        ("unrelated.png", _png_bytes("https://example.invalid/unrelated")),
    ]
    resp = _upload(client, entries)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["uploaded_files"] == 13
    assert data["valid_frames"] == 11
    assert data["total_frames"] == 11
    assert data["duplicate_frames"] == 0
    ignored = data["ignored_files"]
    assert len(ignored) == 2
    assert {item["filename"] for item in ignored} == {"blank.png", "unrelated.png"}
    for item in ignored:
        assert set(item.keys()) == {"filename", "reason"}
        assert item["reason"]


def test_decode_invalid_file_cases(client):
    # 缺少 files 字段
    resp = client.post("/api/decode")
    _assert_error(resp, 400, "INVALID_FILE", {})
    # 请求体格式错误
    resp = client.post("/api/decode", data={"files": "abc"})
    _assert_error(resp, 400, "INVALID_FILE", {})

    # 类型不支持
    resp = _upload(client, [("frame.gif", _blank_png())])
    _assert_error(resp, 400, "INVALID_FILE", {})
    # 空文件
    resp = _upload(client, [("empty.png", b"")])
    _assert_error(resp, 400, "INVALID_FILE", {})
    # 无法读取/损坏
    resp = _upload(client, [("broken.png", b"not a png image")])
    _assert_error(resp, 400, "INVALID_FILE", {})
    # 单文件超过 10MB
    huge = b"0" * (client2_main.MAX_FILE_SIZE + 1)
    resp = _upload(client, [("huge.png", huge)])
    _assert_error(resp, 400, "INVALID_FILE", {})
    # 文件数量超过 200
    many = [(f"frame_{i:04d}.png", b"x") for i in range(client2_main.MAX_FILES + 1)]
    resp = _upload(client, many)
    _assert_error(resp, 400, "INVALID_FILE", {})


def test_decode_total_size_limit(client, monkeypatch):
    monkeypatch.setattr(client2_main, "MAX_TOTAL_SIZE", 10)
    resp = _upload(client, [("frame_0001.png", _blank_png())])
    _assert_error(resp, 400, "INVALID_FILE", {})


def test_decode_result_cache_lru_eviction(client):
    tiny = {
        "schema": SCHEMA,
        "sheet_name": "s",
        "headers": ["a"],
        "rows": [["x"]],
    }
    tiny_png = _png_bytes(encode_frames(tiny)[0])
    result_ids = []
    for _ in range(9):
        resp = _upload(client, [("frame_0001.png", tiny_png)])
        assert resp.status_code == 200, resp.text
        result_ids.append(resp.json()["result_id"])
    assert len(set(result_ids)) == 9
    assert len(app.state.results) == 8
    assert app.state.results.get(result_ids[0]) is None
    assert app.state.results.get(result_ids[1]) is not None
    assert app.state.results.get(result_ids[-1]) is not None
    resp = client.post(f"/api/results/{result_ids[0]}/import-mysql")
    _assert_error(resp, 404, "RESULT_NOT_FOUND", {})


def test_framework_error_response_format(client):
    resp = client.get("/api/not-exist")
    _assert_error(resp, 404, "INTERNAL_ERROR", {})
    resp = client.put("/api/health")
    _assert_error(resp, 405, "INTERNAL_ERROR", {})
    resp = client.get("/api/results/abc/excel")
    _assert_error(resp, 404, "INTERNAL_ERROR", {})


def test_unexpected_exception_handler(client, sample_frames, monkeypatch):
    tiny = {
        "schema": SCHEMA,
        "sheet_name": "s",
        "headers": ["a"],
        "rows": [["x"]],
    }
    tiny_png = _png_bytes(encode_frames(tiny)[0])

    def boom(*_args, **_kwargs):
        raise RuntimeError("boom-secret-detail")

    monkeypatch.setattr(app.state.results, "put", boom)
    resp = _upload(client, [("frame_0001.png", tiny_png)])
    error = _assert_error(resp, 500, "INTERNAL_ERROR", {})
    assert "boom-secret-detail" not in error["message"]
    assert "boom-secret-detail" not in resp.text


def _valid_import_payload(headers=None, rows=None):
    return {
        "schema": SCHEMA,
        "sheet_name": "订单数据",
        "headers": headers or ["订单编号", "客户名称", "产品名称", "数量", "金额"],
        "rows": rows or [["ORD0001", "虚构客户01", "标准版软件许可", 2, 2560.0]],
    }


def _decode_and_get_result_id(client, payload):
    images = [
        (f"frame_{i:04d}.png", _png_bytes(frame))
        for i, frame in enumerate(encode_frames(payload), start=1)
    ]
    resp = _upload(client, images)
    assert resp.status_code == 200, resp.text
    return resp.json()["result_id"]


def test_import_result_not_found(client):
    for result_id in ("deadbeef", "0" * 32):
        resp = client.post(f"/api/results/{result_id}/import-mysql")
        _assert_error(resp, 404, "RESULT_NOT_FOUND", {})


def test_import_validation_error_details_and_no_database_ops(client, monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("校验失败时不应读取凭据或连接数据库")

    monkeypatch.setattr(credentials, "read_mysql_credentials", forbidden)
    monkeypatch.setattr(client2_main.mysql_import.pymysql, "connect", forbidden)

    missing_payload = _valid_import_payload(
        headers=["订单编号", "客户名称", "产品名称", "数量"],
        rows=[["ORD0001", "虚构客户01", "标准版软件许可", 2]],
    )
    result_id = _decode_and_get_result_id(client, missing_payload)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    error = _assert_error(resp, 422, "VALIDATION_ERROR")
    assert set(error["details"].keys()) == {"row", "field", "reason"}
    assert error["details"]["row"] is None
    assert error["details"]["field"] == "金额"
    assert error["details"]["reason"]

    dup_payload = _valid_import_payload(
        rows=[
            ["ORD0001", "虚构客户01", "标准版软件许可", 2, 2560.0],
            ["ORD0001", "虚构客户02", "培训服务", 1, 1500.0],
        ]
    )
    result_id = _decode_and_get_result_id(client, dup_payload)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    error = _assert_error(resp, 422, "VALIDATION_ERROR")
    assert error["details"]["row"] == 2
    assert error["details"]["field"] == "订单编号"
    assert "重复" in error["details"]["reason"]

    bad_amount_payload = _valid_import_payload(
        rows=[["ORD0001", "虚构客户01", "标准版软件许可", 2, 12.345]]
    )
    result_id = _decode_and_get_result_id(client, bad_amount_payload)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    error = _assert_error(resp, 422, "VALIDATION_ERROR")
    assert error["details"]["row"] == 1
    assert error["details"]["field"] == "金额"
    assert error["details"]["reason"]

    bad_qty_payload = _valid_import_payload(
        rows=[["ORD0001", "虚构客户01", "标准版软件许可", True, 2560.0]]
    )
    result_id = _decode_and_get_result_id(client, bad_qty_payload)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    error = _assert_error(resp, 422, "VALIDATION_ERROR")
    assert error["details"]["row"] == 1
    assert error["details"]["field"] == "数量"


def test_import_credentials_missing_or_backend_error(client, monkeypatch):
    result_id = _decode_and_get_result_id(client, _valid_import_payload())

    def forbidden(*_args, **_kwargs):
        raise AssertionError("凭据缺失时不应连接数据库")

    monkeypatch.setattr(client2_main.mysql_import.pymysql, "connect", forbidden)

    monkeypatch.setattr(credentials.keyring, "get_credential", lambda *_a, **_k: None)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    _assert_error(resp, 500, "CREDENTIAL_NOT_FOUND", {})

    def raise_backend(*_args, **_kwargs):
        raise RuntimeError("keyring backend secret")

    monkeypatch.setattr(credentials.keyring, "get_credential", raise_backend)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    error = _assert_error(resp, 500, "CREDENTIAL_NOT_FOUND", {})
    assert "keyring backend secret" not in error["message"]
    assert "keyring backend secret" not in resp.text


def test_import_db_connection_failed_does_not_leak_password(client, monkeypatch):
    result_id = _decode_and_get_result_id(client, _valid_import_payload())
    monkeypatch.setattr(
        credentials.keyring,
        "get_credential",
        lambda *_a, **_k: SimpleNamespace(username="demo-user", password="demo-secret-password"),
    )

    def fail_connect(*_args, **kwargs):
        raise RuntimeError("connect failed for demo-secret-password")

    monkeypatch.setattr(client2_main.mysql_import.pymysql, "connect", fail_connect)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    error = _assert_error(resp, 503, "DB_CONNECTION_FAILED", {})
    assert "demo-secret-password" not in resp.text
    assert "demo-secret-password" not in error["message"]


def test_import_db_import_failed_mapping(client, monkeypatch):
    result_id = _decode_and_get_result_id(client, _valid_import_payload())

    def fail_import(_payload):
        raise QrTransferError("DB_IMPORT_FAILED")

    monkeypatch.setattr(client2_main.mysql_import, "import_payload", fail_import)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    _assert_error(resp, 500, "DB_IMPORT_FAILED", {})


def test_import_mock_success_response_fields(client, monkeypatch):
    payload = _valid_import_payload()
    result_id = _decode_and_get_result_id(client, payload)
    captured = {}

    def fake_import(model):
        captured["payload"] = model
        return {
            "database": "qr_transfer",
            "table": "orders",
            "imported_rows": 1,
            "verified_rows": 1,
            "sum_quantity": 2,
            "sum_amount": 2560.0,
            "verified": True,
        }

    monkeypatch.setattr(client2_main.mysql_import, "import_payload", fake_import)
    resp = client.post(f"/api/results/{result_id}/import-mysql")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert set(data.keys()) == {
        "database",
        "table",
        "imported_rows",
        "verified_rows",
        "sum_quantity",
        "sum_amount",
        "verified",
    }
    assert data["database"] == "qr_transfer"
    assert data["table"] == "orders"
    assert data["imported_rows"] == 1
    assert data["verified_rows"] == 1
    assert data["verified"] is True
    assert captured["payload"] == payload
