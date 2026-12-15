"""协议核心单元测试。"""
from __future__ import annotations

import base64
import hashlib
import json
import zlib

import pytest

from qrtrans.protocol import (
    CHUNK_SIZE,
    SCHEMA,
    QrTransferError,
    checksum16_for,
    decode_frame_texts,
    encode_frames,
    pack_json_bytes,
)


def _make_payload(headers, rows, sheet_name="测试表"):
    return {"schema": SCHEMA, "sheet_name": sheet_name, "headers": headers, "rows": rows}


def _big_payload() -> dict:
    rows = [
        [f"ROW{i:05d}", hashlib.sha256(f"row-{i}".encode("ascii")).hexdigest()]
        for i in range(220)
    ]
    return _make_payload(["编号", "随机值"], rows)


def _err_code(fn, *args, **kwargs) -> QrTransferError:
    with pytest.raises(QrTransferError) as excinfo:
        fn(*args, **kwargs)
    return excinfo.value


def test_roundtrip_chinese_null_numbers_bool_and_large_field():
    long_text = "长文本内容" * 600
    payload = _make_payload(
        ["名称", "空值", "整数", "小数", "布尔", "长文本"],
        [
            ["中文内容", None, 42, 3.5, True, long_text],
            ["第二条", None, 0, 0.0, False, "短"],
        ],
    )
    frames = encode_frames(payload)
    assert len(frames) > 1
    assert all(f.startswith("QRT1|") for f in frames)

    expected_checksum = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()[:16]
    for i, frame in enumerate(frames, start=1):
        parts = frame.split("|")
        assert len(parts) == 5
        assert parts[0] == "QRT1"
        assert parts[1] == str(i)
        assert parts[2] == str(len(frames))
        assert parts[3] == expected_checksum
        assert 0 < len(parts[4]) <= CHUNK_SIZE

    result = decode_frame_texts(frames)
    assert result.payload == payload
    assert result.checksum16 == expected_checksum
    assert result.total_frames == len(frames)
    assert result.valid_frames == len(frames)
    assert result.duplicate_frames == 0


def test_duplicate_and_out_of_order_frames():
    payload = _big_payload()
    frames = encode_frames(payload)
    assert len(frames) >= 6
    mixed = list(reversed(frames)) + [frames[0], frames[-1], frames[0]]
    result = decode_frame_texts(mixed)
    assert result.payload == payload
    assert result.valid_frames == len(frames)
    assert result.duplicate_frames == 3


def test_missing_frames_details():
    payload = _big_payload()
    frames = encode_frames(payload)
    assert len(frames) >= 4
    subset = [f for i, f in enumerate(frames) if i not in (1, 2)]
    err = _err_code(decode_frame_texts, subset)
    assert err.code == "MISSING_FRAMES"
    assert err.details == {"missing": [2, 3]}


def test_no_qr_found():
    err = _err_code(decode_frame_texts, ["hello", "QRT2|1|1|0123456789abcdef|abc", ""])
    assert err.code == "NO_QR_FOUND"
    assert err.details == {}


@pytest.mark.parametrize(
    "bad_frame",
    [
        "QRT1|1|2|0123456789abcdef",
        "QRT1|0|1|0123456789abcdef|abc",
        "QRT1|2|1|0123456789abcdef|abc",
        "QRT1|a|2|0123456789abcdef|abc",
        "QRT1|-1|2|0123456789abcdef|abc",
        "QRT1|1|2|0123456789abcde|abc",
        "QRT1|1|2|zzzzzzzzzzzzzzzz|abc",
        "QRT1|1|2|0123456789abcdef|",
        "QRT1|1|2|0123456789abcdef|abc|def",
    ],
)
def test_invalid_frame_header(bad_frame):
    err = _err_code(decode_frame_texts, [bad_frame])
    assert err.code == "INVALID_FRAME"
    assert err.details == {}


def test_parse_frame_rejects_wrong_magic():
    from qrtrans.protocol import parse_frame

    err = _err_code(parse_frame, "QRT2|1|1|0123456789abcdef|abc")
    assert err.code == "INVALID_FRAME"


def test_total_mismatch_is_invalid_frame():
    payload = _big_payload()
    frames = encode_frames(payload)
    assert len(frames) >= 2
    parts = frames[1].split("|")
    parts[2] = str(int(parts[2]) + 1)
    altered = "|".join(parts)
    err = _err_code(decode_frame_texts, [frames[0], altered])
    assert err.code == "INVALID_FRAME"


def test_same_index_conflicting_chunk_is_invalid_frame():
    payload = _big_payload()
    frames = encode_frames(payload)
    assert len(frames) >= 3
    parts = frames[0].split("|")
    conflict = "|".join([parts[0], parts[1], parts[2], parts[3], "AAAA"])
    err = _err_code(decode_frame_texts, list(frames) + [conflict])
    assert err.code == "INVALID_FRAME"


def test_mixed_dataset_checksum_mismatch_between_frames():
    payload = _big_payload()
    frames = encode_frames(payload)
    assert len(frames) >= 3
    parts = frames[1].split("|")
    other = "0000000000000000" if parts[3] != "0000000000000000" else "1111111111111111"
    parts[3] = other
    err = _err_code(decode_frame_texts, [frames[0], "|".join(parts)])
    assert err.code == "MIXED_DATASET"
    assert err.details == {}


def _raw_frames_from_json_bytes(data: bytes, checksum_override: str | None = None, b64_override: str | None = None):
    checksum = checksum_override or checksum16_for(data)
    compressed = zlib.compress(data, level=9)
    b64 = b64_override if b64_override is not None else base64.b64encode(compressed).decode("ascii")
    total = max(1, (len(b64) + CHUNK_SIZE - 1) // CHUNK_SIZE)
    return [
        f"QRT1|{i}|{total}|{checksum}|{b64[(i - 1) * CHUNK_SIZE : i * CHUNK_SIZE]}"
        for i in range(1, total + 1)
    ]


def test_invalid_base64():
    err = _err_code(
        decode_frame_texts,
        ["QRT1|1|1|0123456789abcdef|!!!!"],
    )
    assert err.code == "INVALID_BASE64"


def test_decompress_failed():
    b64 = base64.b64encode(b"this is not zlib data").decode("ascii")
    err = _err_code(decode_frame_texts, _raw_frames_from_json_bytes(b"", b64_override=b64, checksum_override="0123456789abcdef"))
    assert err.code == "DECOMPRESS_FAILED"


def test_checksum_mismatch():
    data = json.dumps(_make_payload(["a"], [["x"]]), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    wrong = "0123456789abcdef" if checksum16_for(data) != "0123456789abcdef" else "fedcba9876543210"
    err = _err_code(decode_frame_texts, _raw_frames_from_json_bytes(data, checksum_override=wrong))
    assert err.code == "CHECKSUM_MISMATCH"


def test_invalid_json_variants():
    # 非法 UTF-8
    err = _err_code(decode_frame_texts, _raw_frames_from_json_bytes(b"\xff\xfe\xfd"))
    assert err.code == "INVALID_JSON"
    # 非法 JSON 文本
    err = _err_code(decode_frame_texts, _raw_frames_from_json_bytes(b"{not json"))
    assert err.code == "INVALID_JSON"
    # 拒绝 NaN/Infinity
    nan_json = b'{"schema":"qr-transfer/v1","sheet_name":"s","headers":["a"],"rows":[[NaN]]}'
    err = _err_code(decode_frame_texts, _raw_frames_from_json_bytes(nan_json))
    assert err.code == "INVALID_JSON"
    inf_json = b'{"schema":"qr-transfer/v1","sheet_name":"s","headers":["a"],"rows":[[Infinity]]}'
    err = _err_code(decode_frame_texts, _raw_frames_from_json_bytes(inf_json))
    assert err.code == "INVALID_JSON"


def test_unsupported_schema():
    data = json.dumps(_make_payload(["a"], [["x"]]), ensure_ascii=False).encode("utf-8")
    bad = json.loads(data)
    bad["schema"] = "qr-transfer/v2"
    frames = pack_json_bytes(json.dumps(bad, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    err = _err_code(decode_frame_texts, frames)
    assert err.code == "UNSUPPORTED_SCHEMA"


@pytest.mark.parametrize(
    "bad_payload",
    [
        [],
        {"schema": SCHEMA, "sheet_name": "", "headers": ["a"], "rows": []},
        {"schema": SCHEMA, "sheet_name": "s", "headers": [], "rows": []},
        {"schema": SCHEMA, "sheet_name": "s", "headers": ["a", "a"], "rows": []},
        {"schema": SCHEMA, "sheet_name": "s", "headers": ["a", " "], "rows": []},
        {"schema": SCHEMA, "sheet_name": "s", "headers": ["a"], "rows": [["x", "y"]]},
        {"schema": SCHEMA, "sheet_name": "s", "headers": ["a"], "rows": [["x"], []]},
        {"schema": SCHEMA, "sheet_name": "s", "headers": ["a"], "rows": [["x"], "not-row"]},
        {"schema": SCHEMA, "sheet_name": "s", "headers": ["a"], "rows": [{"x": 1}]},
    ],
)
def test_invalid_payload_structure(bad_payload):
    frames = pack_json_bytes(json.dumps(bad_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    err = _err_code(decode_frame_texts, frames)
    assert err.code == "INVALID_PAYLOAD"


def test_encode_rejects_invalid_payload():
    err = _err_code(encode_frames, _make_payload(["a"], [["x"], ["y", "z"]]))
    assert err.code == "INVALID_PAYLOAD"
    err = _err_code(encode_frames, _make_payload(["a"], [[float("nan")]]))
    assert err.code == "INVALID_PAYLOAD"
    err = _err_code(encode_frames, {"schema": "other", "sheet_name": "s", "headers": ["a"], "rows": [["x"]]})
    assert err.code == "UNSUPPORTED_SCHEMA"
