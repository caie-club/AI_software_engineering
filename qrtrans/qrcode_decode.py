"""二维码图片识别封装（基于 zxing-cpp）。"""
from __future__ import annotations

import io

import zxingcpp
from PIL import Image


class ImageReadError(Exception):
    """图片无法读取或已损坏。"""


def decode_image_texts(data: bytes) -> list[str]:
    """识别图片中的二维码文本；无法读取/损坏抛 ImageReadError，无二维码返回空列表。"""
    if not data:
        raise ImageReadError("空文件")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            rgb = img.convert("RGB")
            results = zxingcpp.read_barcodes(
                rgb,
                formats=zxingcpp.BarcodeFormat.QRCode,
            )
    except Exception as exc:
        raise ImageReadError("图片无法读取或已损坏") from exc

    texts: list[str] = []
    for result in results:
        text = getattr(result, "text", None)
        if text:
            texts.append(text)
    return texts
