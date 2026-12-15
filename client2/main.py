"""客户端 2：FastAPI 本地 Web 服务。"""
from __future__ import annotations

import uuid
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from qrtrans import mysql_import
from qrtrans.protocol import ERROR_MESSAGES, QrTransferError, decode_frame_texts
from qrtrans.qrcode_decode import ImageReadError, decode_image_texts

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_FILES = 200
MAX_TOTAL_SIZE = 50 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
RESULT_CACHE_SIZE = 8

ERROR_STATUS: dict[str, int] = {
    "INVALID_FILE": 400,
    "NO_QR_FOUND": 422,
    "INVALID_FRAME": 422,
    "MIXED_DATASET": 422,
    "MISSING_FRAMES": 422,
    "INVALID_BASE64": 422,
    "DECOMPRESS_FAILED": 422,
    "CHECKSUM_MISMATCH": 422,
    "INVALID_JSON": 422,
    "UNSUPPORTED_SCHEMA": 422,
    "INVALID_PAYLOAD": 422,
    "RESULT_NOT_FOUND": 404,
    "VALIDATION_ERROR": 422,
    "CREDENTIAL_NOT_FOUND": 500,
    "DB_CONNECTION_FAILED": 503,
    "DB_IMPORT_FAILED": 500,
    "INTERNAL_ERROR": 500,
}

STATIC_DIR = Path(__file__).resolve().parent / "static"


class ResultCache:
    """线程安全的内存 LRU 结果缓存。"""

    def __init__(self, max_size: int = RESULT_CACHE_SIZE) -> None:
        self._max_size = max_size
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = Lock()

    def put(self, result_id: str, value: dict[str, Any]) -> None:
        with self._lock:
            if result_id in self._items:
                del self._items[result_id]
            self._items[result_id] = value
            while len(self._items) > self._max_size:
                self._items.popitem(last=False)

    def get(self, result_id: str) -> dict[str, Any] | None:
        with self._lock:
            value = self._items.get(result_id)
            if value is not None:
                self._items.move_to_end(result_id)
            return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)


def error_response(
    code: str,
    status_code: int | None = None,
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    error = QrTransferError(code, message, details)
    status = status_code if status_code is not None else ERROR_STATUS.get(code, 500)
    return JSONResponse(status_code=status, content=error.to_response_dict())


app = FastAPI(title="二维码传数据 - 客户端 2", docs_url=None, redoc_url=None, openapi_url=None)
app.state.results = ResultCache(RESULT_CACHE_SIZE)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(QrTransferError)
async def qrtransfer_error_handler(_request: Request, exc: QrTransferError) -> JSONResponse:
    return error_response(exc.code, message=exc.message, details=exc.details)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, _exc: RequestValidationError) -> JSONResponse:
    return error_response("INVALID_FILE", 400)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if request.url.path == "/api/decode" and exc.status_code in (400, 404, 422):
        return error_response("INVALID_FILE", 400, "上传请求格式不合法，请使用 multipart/form-data 的 files 字段上传图片。")
    if exc.status_code == 404:
        return error_response("INTERNAL_ERROR", 404, "请求的接口不存在。")
    if exc.status_code == 405:
        return error_response("INTERNAL_ERROR", 405, "请求方法不允许。")
    return error_response("INTERNAL_ERROR", exc.status_code)


@app.exception_handler(Exception)
async def unexpected_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return error_response("INTERNAL_ERROR", 500)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html; charset=utf-8")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _read_upload(upload: UploadFile, limit: int) -> bytes:
    try:
        upload.file.seek(0)
        data = upload.file.read(limit + 1)
    except Exception:
        raise QrTransferError("INVALID_FILE", "无法读取上传的文件，请重新选择。") from None
    if not data or len(data) > limit:
        raise QrTransferError("INVALID_FILE", "上传文件为空或超过单文件大小限制（10MB）。")
    return data


@app.post("/api/decode")
def decode_files(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise QrTransferError("INVALID_FILE", "未选择任何图片文件。")
    if len(files) > MAX_FILES:
        raise QrTransferError("INVALID_FILE", "单次上传文件数量超过限制（最多 200 个）。")

    uploaded_count = len(files)
    total_size = 0
    frame_texts: list[str] = []
    ignored_files: list[dict[str, str]] = []

    for upload in files:
        filename = upload.filename or ""
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise QrTransferError("INVALID_FILE", "存在不支持的文件类型，仅支持 png、jpg、jpeg、bmp、webp 图片。")
        data = _read_upload(upload, MAX_FILE_SIZE)
        total_size += len(data)
        if total_size > MAX_TOTAL_SIZE:
            raise QrTransferError("INVALID_FILE", "单次上传文件总大小超过限制（50MB）。")

        try:
            texts = decode_image_texts(data)
        except ImageReadError:
            raise QrTransferError("INVALID_FILE", "上传的图片无法读取或已损坏。") from None

        qrt_texts = [text for text in texts if text.startswith("QRT1|")]
        if not qrt_texts:
            reason = (
                "未识别到二维码，已忽略。"
                if not texts
                else "识别到非 QRT1 协议二维码，已忽略。"
            )
            ignored_files.append({"filename": Path(filename).name or filename, "reason": reason})
            continue
        frame_texts.extend(qrt_texts)

    if not frame_texts:
        raise QrTransferError("NO_QR_FOUND")

    decoded = decode_frame_texts(frame_texts)
    payload = decoded.payload
    result_id = uuid.uuid4().hex
    summary: dict[str, Any] = {
        "result_id": result_id,
        "uploaded_files": uploaded_count,
        "valid_frames": decoded.valid_frames,
        "total_frames": decoded.total_frames,
        "duplicate_frames": decoded.duplicate_frames,
        "ignored_files": ignored_files,
        "rows": len(payload["rows"]),
        "columns": len(payload["headers"]),
        "headers": payload["headers"],
        "sheet_name": payload["sheet_name"],
        "checksum16": decoded.checksum16,
    }
    app.state.results.put(
        result_id,
        {
            "result_id": result_id,
            "payload": payload,
            "checksum16": decoded.checksum16,
            "summary": summary,
        },
    )
    return summary


@app.post("/api/results/{result_id}/import-mysql")
def import_mysql(result_id: str) -> dict[str, Any]:
    result = app.state.results.get(result_id)
    if result is None:
        raise QrTransferError("RESULT_NOT_FOUND")
    report = mysql_import.import_payload(result["payload"])
    result["last_import"] = report
    return report
