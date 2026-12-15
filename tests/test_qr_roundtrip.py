"""二维码图片生成与识别往返测试。"""
from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from PIL import Image

from qrtrans.protocol import decode_frame_texts, encode_frames
from qrtrans.qrcode_decode import ImageReadError, decode_image_texts
from qrtrans.qrcode_gen import create_export_directory, export_frames, generate_qr_image


def test_all_sample_frames_export_and_recognize(sample_frames, sample_model, tmp_path: Path):
    target, count = export_frames(sample_frames, tmp_path)
    assert count == len(sample_frames) == 11
    assert target.parent == tmp_path
    assert target.name.startswith("qr_frames_")

    expected_names = [f"frame_{i:04d}.png" for i in range(1, count + 1)]
    assert sorted(p.name for p in target.iterdir()) == expected_names

    recognized: list[str] = []
    started = time.perf_counter()
    for name in expected_names:
        data = (target / name).read_bytes()
        with Image.open(io.BytesIO(data)) as img:
            assert img.format == "PNG"
            assert img.mode == "RGB"
        texts = decode_image_texts(data)
        assert len(texts) == 1
        recognized.extend(texts)
    elapsed = time.perf_counter() - started
    assert len(recognized) == len(sample_frames)
    assert elapsed <= 10.0

    decoded = decode_frame_texts(recognized)
    assert decoded.payload == sample_model
    assert decoded.total_frames == len(sample_frames)
    assert decoded.valid_frames == len(sample_frames)
    assert decoded.duplicate_frames == 0


def test_each_frame_recognized_100_percent(sample_frames):
    for frame in sample_frames:
        image = generate_qr_image(frame)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        texts = decode_image_texts(buf.getvalue())
        assert frame in texts


def test_create_export_directory_unique_on_conflict(tmp_path: Path):
    first = create_export_directory(tmp_path, timestamp="20261215_120000")
    second = create_export_directory(tmp_path, timestamp="20261215_120000")
    third = create_export_directory(tmp_path, timestamp="20261215_120000")
    assert first.name == "qr_frames_20261215_120000"
    assert second.name == "qr_frames_20261215_120000_2"
    assert third.name == "qr_frames_20261215_120000_3"
    assert len({first, second, third}) == 3


def test_decode_unreadable_and_blank_images():
    with pytest.raises(ImageReadError):
        decode_image_texts(b"")
    with pytest.raises(ImageReadError):
        decode_image_texts(b"not an image at all")

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buf, format="PNG")
    assert decode_image_texts(buf.getvalue()) == []


def test_export_frames_rejects_empty_frames(tmp_path: Path):
    from qrtrans.protocol import QrTransferError

    with pytest.raises(QrTransferError) as excinfo:
        export_frames([], tmp_path)
    assert excinfo.value.code == "INVALID_PAYLOAD"
