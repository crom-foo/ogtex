"""Minimal PNG writer for deterministic grayscale+alpha test assets."""
import struct
import zlib
from pathlib import Path

import numpy as np


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))


def _filter_row(current, previous, bytes_per_pixel, kind):
    row = np.frombuffer(current, dtype=np.uint8).astype(np.int16)
    up = np.frombuffer(previous, dtype=np.uint8).astype(np.int16)
    left = np.zeros_like(row)
    upper_left = np.zeros_like(row)
    left[bytes_per_pixel:] = row[:-bytes_per_pixel]
    upper_left[bytes_per_pixel:] = up[:-bytes_per_pixel]
    if kind == 0:
        predictor = np.zeros_like(row)
    elif kind == 1:
        predictor = left
    elif kind == 2:
        predictor = up
    elif kind == 3:
        predictor = (left + up) // 2
    else:
        p = left + up - upper_left
        left_distance = np.abs(p - left)
        up_distance = np.abs(p - up)
        diagonal_distance = np.abs(p - upper_left)
        predictor = np.where(
            (left_distance <= up_distance) & (left_distance <= diagonal_distance), left,
            np.where(up_distance <= diagonal_distance, up, upper_left),
        )
    residual = (row - predictor) & 255
    return residual.astype(np.uint8).tobytes()


def write_gray_alpha_png(path, pixels, compression=6):
    """Write HxWx2 UINT8/UINT16 pixels as PNG color type 4 (Gray+Alpha)."""
    pixels = np.asarray(pixels)
    if pixels.ndim != 3 or pixels.shape[2] != 2:
        raise ValueError("Expected an HxWx2 grayscale+alpha array")
    if pixels.dtype not in (np.dtype("uint8"), np.dtype("uint16")):
        raise ValueError("PNG samples must be UINT8 or UINT16")
    height, width, _ = pixels.shape
    bit_depth = pixels.dtype.itemsize * 8
    samples = pixels.astype(">u2", copy=False).tobytes() if bit_depth == 16 else pixels.tobytes()
    row_bytes = width * 2 * pixels.dtype.itemsize
    bytes_per_pixel = 2 * pixels.dtype.itemsize
    scanlines = []
    previous = bytes(row_bytes)
    for y in range(height):
        current = samples[y * row_bytes:(y + 1) * row_bytes]
        options = [_filter_row(current, previous, bytes_per_pixel, kind) for kind in range(5)]
        def score(filtered):
            values = np.frombuffer(filtered, dtype=np.uint8).astype(np.int16)
            signed = np.where(values >= 128, values - 256, values)
            return int(np.abs(signed).sum())
        best = min(range(5), key=lambda kind: score(options[kind]))
        scanlines.append(bytes((best,)) + options[best])
        previous = current
    scanlines = b"".join(scanlines)
    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, 4, 0, 0, 0)
    encoded = (PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
               + _chunk(b"IDAT", zlib.compress(scanlines, compression))
               + _chunk(b"IEND", b""))
    Path(path).write_bytes(encoded)
    return encoded
