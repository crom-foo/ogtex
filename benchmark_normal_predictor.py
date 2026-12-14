"""Compare the experimental exact UINT8/16 normal-Z predictor with v1.7 codecs.

The input reference is the decoded PNG pixel array. The Normal candidate is
defined in docs/OGTEX-Format-Math-Draft.md. Numba is used only to implement a
deterministic integer square root loop efficiently for this research run.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import statistics
import time
from pathlib import Path

import cv2
import numpy as np
from numba import njit, prange

import core
import fast


@njit(cache=True, parallel=True)
def _normal_transform(a: np.ndarray, inverse: bool) -> np.ndarray:
    h, w, c = a.shape
    out = a.copy()
    m = (1 << (8 * a.itemsize)) - 1
    mm = np.int64(m) * np.int64(m)
    for i in prange(h * w):
        y = i // w
        x = i - y * w
        r = np.int64(a[y, x, 0])
        g = np.int64(a[y, x, 1])
        b = np.int64(a[y, x, 2])
        sx = 2 * r - m
        sy = 2 * g - m
        radicand = mm - sx * sx - sy * sy
        if radicand < 0:
            radicand = 0
        # Integer Newton iteration: floor(sqrt(radicand)), without floats.
        if radicand == 0:
            z = 0
        else:
            z = radicand
            nxt = (z + 1) // 2
            while nxt < z:
                z = nxt
                nxt = (z + radicand // z) // 2
        predicted = (z + m + 1) // 2
        if predicted < 0:
            predicted = 0
        elif predicted > m:
            predicted = m
        if inverse:
            out[y, x, 2] = (predicted + b) & m
        else:
            out[y, x, 2] = (b - predicted) & m
    return out


def png_decode(blob: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError("PNG decode failed")
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError(f"Expected RGB PNG, got shape {image.shape}")
    return np.ascontiguousarray(image[..., ::-1])


def benchmark(path: Path, stripes: tuple[int, ...], repeats: int) -> list[dict]:
    source = path.read_bytes()
    original = core.load(str(path))
    if original.shape[2] != 3 or original.dtype not in (np.uint8, np.uint16):
        raise ValueError(f"Expected UINT8/UINT16 RGB, got {original.shape} {original.dtype}")
    # Warm compilation before collecting timings. The result also checks the
    # transform's exact inverse independently of the compressed codec.
    transformed = _normal_transform(original, False)
    restored = _normal_transform(transformed, True)
    if not np.array_equal(original, restored):
        raise RuntimeError("Normal predictor inverse failed")

    file_hash = hashlib.sha256(source).hexdigest()
    pixel_hash = hashlib.sha256(original.tobytes()).hexdigest()
    rows: list[dict] = []
    codecs = ("raw", "shuffle", "delta-shuffle", "horizontal", "rgb-difference", "rgb-horizontal")
    for profile, pixels in (("base", original), ("normal-z-predictor", transformed)):
        for stripe in stripes:
            for mode in codecs:
                start = time.perf_counter()
                blob = fast.encode(pixels, mode, stripe)
                encode_ms = (time.perf_counter() - start) * 1000

                def decode(data: bytes) -> np.ndarray:
                    arr = fast.decode(data)
                    if profile == "normal-z-predictor":
                        arr = _normal_transform(arr, True)
                    return arr

                first = decode(blob)
                exact = bool(np.array_equal(original, first))
                if not exact:
                    raise RuntimeError(f"Bit-exact check failed: {profile}/{mode}/{stripe}")
                samples = []
                for _ in range(repeats):
                    start = time.perf_counter()
                    result = decode(blob)
                    samples.append((time.perf_counter() - start) * 1000)
                    del result
                rows.append({
                    "source": path.name,
                    "source_sha256": file_hash,
                    "decoded_pixels_sha256": pixel_hash,
                    "width": original.shape[1],
                    "height": original.shape[0],
                    "channels": original.shape[2],
                    "dtype": original.dtype.name,
                    "raw_bytes": original.nbytes,
                    "profile": profile,
                    "codec": mode,
                    "stripe_height": stripe,
                    "bytes": len(blob),
                    "encode_ms": round(encode_ms, 4),
                    "decode_ms_median": round(statistics.median(samples), 4),
                    "decode_ms_min": round(min(samples), 4),
                    "decode_ms_max": round(max(samples), 4),
                    "bit_exact": exact,
                    "decode_repeats": repeats,
                    "png_bytes": len(source),
                })
                print(f"  {profile:19s} {mode:16s} stripe={stripe:3d} "
                      f"{len(blob):>10,d} B  {statistics.median(samples):8.3f} ms exact={exact}")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("png", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("ogtex-v17-normal-predictor.csv"))
    parser.add_argument("--stripes", default="64,128,256")
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    stripes = tuple(int(x) for x in args.stripes.split(","))
    rows = []
    for path in args.png:
        print(f"\n[{path.name}]")
        rows.extend(benchmark(path, stripes, args.repeats))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nSaved {len(rows)} rows to {args.out.resolve()}")


if __name__ == "__main__":
    main()
