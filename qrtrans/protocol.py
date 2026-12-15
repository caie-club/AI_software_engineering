"""二维码传数据协议核心：序列化、分片编码、解析重组与负载校验。"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
import zlib
from dataclasses import dataclass
from typing import Any, Iterable

SCHEMA = "qr-transfer/v1"
PROTOCOL_MAGIC = "QRT1"
CHUNK_SIZE = 300

ERROR_MESSAGES: dict[str, str] = {
    "INVALID_FILE": "上传文件不合法：请选择支持格式且未损坏的图片文件，并确保未超过数量或大小限制。",
    "EMPTY_WORKBOOK": "Excel 工作簿为空或没有有效数据行。",
    "INVALID_HEADERS": "表头为空、包含非文本列名或存在重复列名。",
    "INVALID_CELL_VALUE": "单元格值类型不支持或数值非法。",
    "NO_QR_FOUND": "上传图片中未识别到任何以 QRT1 开头的协议二维码帧。",
    "INVALID_FRAME": "二维码帧格式或帧头字段不合法。",
    "MIXED_DATASET": "上传图片中混入了不同数据集（校验值不一致）的二维码帧。",
    "MISSING_FRAMES": "缺少二维码帧，请补导出缺失帧后重试。",
    "INVALID_BASE64": "二维码数据负载 Base64 解码失败。",
    "DECOMPRESS_FAILED": "二维码数据负载解压失败。",
    "CHECKSUM_MISMATCH": "二维码数据整包校验不一致。",
    "INVALID_JSON": "二维码数据负载 UTF-8 解码或 JSON 解析失败。",
    "UNSUPPORTED_SCHEMA": "不支持的数据结构版本（schema）。",
    "INVALID_PAYLOAD": "二维码数据负载结构校验失败。",
    "RESULT_NOT_FOUND": "识别结果不存在、已被淘汰或已失效，请重新上传二维码图片。",
    "VALIDATION_ERROR": "数据库导入前数据校验失败。",
    "CREDENTIAL_NOT_FOUND": "未能在 Windows 凭据管理器中读取到数据库凭据。",
    "DB_CONNECTION_FAILED": "连接本机 MySQL 数据库失败。",
    "DB_IMPORT_FAILED": "写入或核对 MySQL 数据库失败，已回滚。",
    "INTERNAL_ERROR": "服务器内部错误，请稍后重试。",
}


class QrTransferError(Exception):
    """带错误码与结构化 details 的业务异常。"""

    def __init__(
        self,
        code: str,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message if message is not None else ERROR_MESSAGES.get(code, "发生未知错误。")
        self.details: dict[str, Any] = dict(details) if details else {}
        super().__init__(self.message)

    def to_error_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}

    def to_response_dict(self) -> dict[str, Any]:
        return {"error": self.to_error_dict()}


@dataclass(frozen=True)
class ParsedFrame:
    index: int
    total: int
    checksum16: str
    chunk: str


@dataclass(frozen=True)
class DecodedResult:
    payload: dict[str, Any]
    checksum16: str
    total_frames: int
    valid_frames: int
    duplicate_frames: int


_POSITIVE_INT_RE = re.compile(r"^[1-9][0-9]*$")
_CHECKSUM_RE = re.compile(r"^[0-9a-fA-F]{16}$")


def _validate_cell(value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, str):
        return True
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


def validate_payload(payload: Any) -> None:
    """校验解码后的 TransferPayload 结构；不合法时抛出业务异常。"""
    if not isinstance(payload, dict):
        raise QrTransferError("INVALID_PAYLOAD")
    if payload.get("schema") != SCHEMA:
        raise QrTransferError("UNSUPPORTED_SCHEMA")

    sheet_name = payload.get("sheet_name")
    if not isinstance(sheet_name, str) or not sheet_name.strip():
        raise QrTransferError("INVALID_PAYLOAD")

    headers = payload.get("headers")
    if (
        not isinstance(headers, list)
        or not headers
        or any(not isinstance(h, str) or not h.strip() for h in headers)
        or len(set(headers)) != len(headers)
    ):
        raise QrTransferError("INVALID_PAYLOAD")

    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise QrTransferError("INVALID_PAYLOAD")
    width = len(headers)
    for row in rows:
        if not isinstance(row, list) or len(row) != width:
            raise QrTransferError("INVALID_PAYLOAD")
        for cell in row:
            if not _validate_cell(cell):
                raise QrTransferError("INVALID_PAYLOAD")


def checksum16_for(json_bytes: bytes) -> str:
    return hashlib.sha256(json_bytes).hexdigest()[:16]


def pack_json_bytes(json_bytes: bytes) -> list[str]:
    """将已序列化的 UTF-8 JSON 字节按协议分帧（不做负载结构校验）。"""
    checksum16 = checksum16_for(json_bytes)
    compressed = zlib.compress(json_bytes, level=9)
    b64 = base64.b64encode(compressed).decode("ascii")
    total = max(1, (len(b64) + CHUNK_SIZE - 1) // CHUNK_SIZE)
    frames: list[str] = []
    for i in range(1, total + 1):
        chunk = b64[(i - 1) * CHUNK_SIZE : i * CHUNK_SIZE]
        frames.append(f"{PROTOCOL_MAGIC}|{i}|{total}|{checksum16}|{chunk}")
    return frames


def encode_frames(payload: dict[str, Any]) -> list[str]:
    """校验负载并按协议生成全部帧文本。"""
    validate_payload(payload)
    try:
        json_bytes = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise QrTransferError("INVALID_PAYLOAD") from exc
    return pack_json_bytes(json_bytes)


def parse_frame(text: str) -> ParsedFrame:
    """解析单条 QRT1 帧文本；不合法抛出 INVALID_FRAME。"""
    if not isinstance(text, str):
        raise QrTransferError("INVALID_FRAME")
    parts = text.split("|")
    if len(parts) != 5 or parts[0] != PROTOCOL_MAGIC:
        raise QrTransferError("INVALID_FRAME")
    index_s, total_s, checksum16, chunk = parts[1], parts[2], parts[3], parts[4]
    if not _POSITIVE_INT_RE.match(index_s) or not _POSITIVE_INT_RE.match(total_s):
        raise QrTransferError("INVALID_FRAME")
    index = int(index_s)
    total = int(total_s)
    if index < 1 or index > total:
        raise QrTransferError("INVALID_FRAME")
    if not _CHECKSUM_RE.match(checksum16):
        raise QrTransferError("INVALID_FRAME")
    if not chunk:
        raise QrTransferError("INVALID_FRAME")
    return ParsedFrame(index=index, total=total, checksum16=checksum16.lower(), chunk=chunk)


def _reject_json_constant(_value: str) -> Any:
    raise ValueError("不允许 NaN/Infinity")


def decode_frame_texts(texts: Iterable[str]) -> DecodedResult:
    """从识别文本集合中筛选 QRT1 帧并重组、校验。"""
    protocol_texts = [t for t in texts if isinstance(t, str) and t.startswith("QRT1|")]
    if not protocol_texts:
        raise QrTransferError("NO_QR_FOUND")

    parsed = [parse_frame(t) for t in protocol_texts]

    total = parsed[0].total
    if any(f.total != total for f in parsed):
        raise QrTransferError("INVALID_FRAME")

    checksum16 = parsed[0].checksum16
    if any(f.checksum16 != checksum16 for f in parsed):
        raise QrTransferError("MIXED_DATASET")

    chunks: dict[int, str] = {}
    for frame in parsed:
        existing = chunks.get(frame.index)
        if existing is not None and existing != frame.chunk:
            raise QrTransferError("INVALID_FRAME")
        chunks[frame.index] = frame.chunk

    valid_frames = len(chunks)
    duplicate_frames = len(parsed) - valid_frames

    missing = [i for i in range(1, total + 1) if i not in chunks]
    if missing:
        raise QrTransferError("MISSING_FRAMES", details={"missing": missing})

    joined = "".join(chunks[i] for i in range(1, total + 1))
    try:
        compressed = base64.b64decode(joined, validate=True)
    except (binascii.Error, ValueError):
        raise QrTransferError("INVALID_BASE64") from None

    try:
        json_bytes = zlib.decompress(compressed)
    except zlib.error:
        raise QrTransferError("DECOMPRESS_FAILED") from None

    if checksum16_for(json_bytes) != checksum16:
        raise QrTransferError("CHECKSUM_MISMATCH")

    try:
        json_text = json_bytes.decode("utf-8")
        payload = json.loads(json_text, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, ValueError, TypeError):
        raise QrTransferError("INVALID_JSON") from None

    validate_payload(payload)

    return DecodedResult(
        payload=payload,
        checksum16=checksum16,
        total_frames=total,
        valid_frames=valid_frames,
        duplicate_frames=duplicate_frames,
    )
