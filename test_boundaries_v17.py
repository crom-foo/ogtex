"""Deterministic bit-exact regression for dimensions, channels, and stripe tails."""
import csv
import hashlib
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

import core
import fast
import parallel
from png_test_utils import write_gray_alpha_png


STRIPES = (32, 64, 128, 256)
SMALL_SHAPES = ((1, 1), (17, 31), (257, 259))
LARGE_SHAPE = (2049, 2047)


def make_pixels(height, width, channels, dtype, seed):
    rng = np.random.default_rng(seed)
    max_value = np.iinfo(dtype).max
    pixels = rng.integers(0, max_value + 1, (height, width, channels), dtype=dtype)
    if channels == 4:
        # Include transparent, almost-transparent, mid-alpha, and opaque pixels.
        # Keep nonzero color values under alpha=0 to catch accidental alpha-based loss.
        positions = ((0, 0), (height - 1, width - 1), (height // 2, width // 2), (0, width - 1))
        alpha_values = (0, 1, max_value // 2, max_value)
        for (y, x), alpha in zip(positions, alpha_values):
            pixels[y, x, :3] = (max_value, max_value // 3, 1)
            pixels[y, x, 3] = alpha
    return np.ascontiguousarray(pixels)


def png_roundtrip(pixels, channels, dtype, path):
    if channels == 2:
        write_gray_alpha_png(path, pixels)
        decoded = core.load(str(path))
        return bool(decoded.dtype == np.dtype(dtype) and np.array_equal(decoded, pixels))
    if channels == 1:
        image = pixels[..., 0]
    elif channels == 3:
        image = np.ascontiguousarray(pixels[..., ::-1])
    else:
        image = np.ascontiguousarray(pixels[..., [2, 1, 0, 3]])
    if not cv2.imwrite(str(path), image):
        raise RuntimeError("Could not write synthetic PNG")
    decoded = core.load(str(path))
    return bool(decoded.dtype == np.dtype(dtype) and np.array_equal(decoded, pixels))


def run():
    cases = []
    for dtype in (np.uint8, np.uint16):
        for channels in (1, 2, 3, 4):
            for height, width in SMALL_SHAPES:
                cases.append((height, width, channels, dtype))
    for dtype, channels in (
        (np.uint8, 1), (np.uint8, 3), (np.uint8, 4),
        (np.uint16, 1), (np.uint16, 3), (np.uint16, 4),
    ):
        cases.append((LARGE_SHAPE[0], LARGE_SHAPE[1], channels, dtype))

    rows = []
    seed = 1700
    with tempfile.TemporaryDirectory(prefix="ogtex-v17-boundary-") as temp_dir:
        temp_path = Path(temp_dir)
        with ThreadPoolExecutor(max_workers=8) as pool:
            for height, width, channels, dtype in cases:
                seed += 1
                pixels = make_pixels(height, width, channels, dtype, seed)
                pixel_hash = hashlib.sha256(pixels.tobytes()).hexdigest()
                png_status = png_roundtrip(
                    pixels, channels, dtype, temp_path / "synthetic.png"
                )
                if png_status is False:
                    raise AssertionError(
                        "PNG load mismatch: {}x{} {}ch {}".format(
                            width, height, channels, np.dtype(dtype).name
                        )
                    )
                modes = ["raw", "shuffle", "delta-shuffle", "horizontal"]
                if channels >= 3:
                    modes += ["rgb-difference", "rgb-horizontal"]
                for mode in modes:
                    for stripe in STRIPES:
                        blob = fast.encode(pixels, mode, stripe)
                        for threads in (1, 8):
                            decoded = parallel.decode(blob, pool if threads == 8 else None)
                            exact = bool(np.array_equal(pixels, decoded))
                            if not exact:
                                raise AssertionError(
                                    "OG14 mismatch: {}x{} {}ch {} {} stripe={} threads={}".format(
                                        width, height, channels, np.dtype(dtype).name,
                                        mode, stripe, threads
                                    )
                                )
                            rows.append(dict(
                                width=width, height=height, channels=channels,
                                dtype=np.dtype(dtype).name, pattern="seeded random + alpha edge values",
                                pixel_sha256=pixel_hash, codec=mode, stripe_height=stripe,
                                threads=threads, encoded_bytes=len(blob),
                                png_roundtrip_exact=png_status, bit_exact=exact,
                            ))

    output = Path(__file__).with_name("ogtex-v17-boundary-regression.csv")
    with output.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("PASS: {} codec/stripe/thread cases across {} image cases".format(len(rows), len(cases)))
    print("PNG source-pixel checks: all 1 to 4 channel cases passed, including custom Gray+Alpha PNGs")
    print("CSV: {}".format(output.resolve()))


if __name__ == "__main__":
    run()
