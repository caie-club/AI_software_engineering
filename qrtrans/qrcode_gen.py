"""二维码图片生成与 PNG 导出。"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

import qrcode
from PIL import Image

from .protocol import QrTransferError

BOX_SIZE = 8
BORDER = 4


def generate_qr_image(frame_text: str) -> Image.Image:
    """按约定参数为单帧文本生成 RGB 二维码图片。"""
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=BOX_SIZE,
        border=BORDER,
    )
    qr.add_data(frame_text)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    pil_image = image.get_image() if hasattr(image, "get_image") else image
    return pil_image.convert("RGB")


def generate_frame_images(frames: list[str]) -> list[Image.Image]:
    return [generate_qr_image(frame) for frame in frames]


def create_export_directory(base_dir: str | Path, timestamp: str | None = None) -> Path:
    """在所选基础目录下创建唯一子目录 qr_frames_<YYYYMMDD_HHMMSS>。"""
    base = Path(base_dir)
    if base.exists() and not base.is_dir():
        raise NotADirectoryError(f"所选路径不是目录：{base}")
    base.mkdir(parents=True, exist_ok=True)
    ts = timestamp or _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"qr_frames_{ts}"
    suffix = 1
    while True:
        name = stem if suffix == 1 else f"{stem}_{suffix}"
        candidate = base / name
        try:
            candidate.mkdir(exist_ok=False)
            return candidate
        except FileExistsError:
            suffix += 1


def export_frames(
    frames: list[str],
    base_dir: str | Path,
    timestamp: str | None = None,
) -> tuple[Path, int]:
    """导出全部二维码帧为 frame_0001.png 等 PNG 文件。"""
    if not frames:
        raise QrTransferError("INVALID_PAYLOAD", "没有可导出的二维码帧。")
    images = generate_frame_images(frames)
    try:
        target = create_export_directory(base_dir, timestamp=timestamp)
        for index, image in enumerate(images, start=1):
            image.save(target / f"frame_{index:04d}.png", format="PNG")
    except PermissionError as exc:
        raise QrTransferError("INVALID_FILE", "导出失败：没有权限写入所选目录。") from exc
    except OSError as exc:
        reason = exc.strerror or "无法写入所选目录"
        raise QrTransferError("INVALID_FILE", f"导出失败：{reason}。") from exc
    return target, len(images)
