"""Reproducible v1.7 research benchmark for the experimental OG14 codecs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import platform
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

import core
import fast
import parallel


def png_decode(blob: bytes, channels: int) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError("PNG decode failed")
    if image.ndim == 2:
        return image[..., None]
    if channels == 2:
        return np.ascontiguousarray(image[..., [0, 3]])
    if channels == 3:
        return np.ascontiguousarray(image[..., ::-1])
    return np.ascontiguousarray(image[..., [2, 1, 0, 3]])


def save_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("No benchmark rows to export")
    fields = list(dict.fromkeys(key for row in rows for key in row))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        with temporary.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def benchmark(path: Path, repeats: int, stripes: tuple[int, ...], thread_counts: tuple[int, ...]) -> list[dict]:
    source = path.read_bytes()
    pixels = core.load(str(path))
    height, width, channels = pixels.shape
    pixel_hash = hashlib.sha256(pixels.tobytes()).hexdigest()
    cpu_count = os.cpu_count() or 1
    threads = sorted(set(min(count, cpu_count) for count in thread_counts))
    common = dict(
        source=path.name,
        source_sha256=hashlib.sha256(source).hexdigest(),
        decoded_pixels_sha256=pixel_hash,
        source_bytes=len(source), width=width, height=height,
        channels=channels, dtype=pixels.dtype.name, raw_bytes=pixels.nbytes,
        decode_repeats=repeats, cpu_logical=cpu_count,
        platform=platform.platform(), python=sys.version.split()[0],
        opencv=cv2.__version__, numpy=np.__version__,
    )
    rows: list[dict] = []

    def measure(codec: str, block: int, count: int, blob: bytes, decode, encode_ms: float,
                level: int, baseline_codec: str = "PNG level 6") -> dict:
        decoded = decode(blob)
        exact = bool(np.array_equal(pixels, decoded))
        if not exact:
            raise RuntimeError("Bit-exact check failed: " + codec)
        del decoded  # This first decode also warms the path before timed repetitions.
        samples = []
        for _ in range(repeats):
            started = time.perf_counter()
            decoded = decode(blob)
            samples.append((time.perf_counter() - started) * 1000.0)
            del decoded
        median_ms = statistics.median(samples)
        row = dict(
            **common, codec=codec, block=block, threads=count, level=level,
            bytes=len(blob), encode_ms=encode_ms, decode_ms=median_ms,
            decode_min_ms=min(samples), decode_max_ms=max(samples),
            decode_MBps=pixels.nbytes / 1000.0 / max(median_ms, 1e-12),
            bit_exact=exact, baseline=baseline_codec,
        )
        rows.append(row)
        print("  {:30s} stripe={:3d} threads={:2d} {:>9,d} B  {:8.3f} ms".format(
            codec, block, count, len(blob), median_ms))
        return row

    png_baselines: dict[int, bytes] = {}
    measure("PNG source", 0, 0, source, lambda b: png_decode(b, channels), 0.0, 0,
            baseline_codec="PNG source (reference only)")
    if channels == 2:
        baseline_blob = source
        baseline_name = "PNG source"
        png_baselines[0] = source
    else:
        if channels == 1:
            cv_image = pixels[..., 0]
        elif channels == 3:
            cv_image = np.ascontiguousarray(pixels[..., ::-1])
        else:
            cv_image = np.ascontiguousarray(pixels[..., [2, 1, 0, 3]])
        for level in (1, 3, 6, 9):
            started = time.perf_counter()
            ok, encoded = cv2.imencode(".png", cv_image, [cv2.IMWRITE_PNG_COMPRESSION, level])
            encode_ms = (time.perf_counter() - started) * 1000.0
            if not ok:
                raise RuntimeError("OpenCV PNG encode failed at level {}".format(level))
            png_blob = encoded.tobytes()
            png_baselines[level] = png_blob
            row = measure("PNG level {}".format(level), 0, 0, png_blob,
                          lambda b: png_decode(b, channels), encode_ms, level)
        baseline_blob = png_baselines[6]
        baseline_name = "PNG level 6"

    baseline_size = len(baseline_blob)
    baseline_row = next(row for row in rows if row["codec"] == baseline_name)
    baseline_decode_ms = baseline_row["decode_ms"]

    modes = ["raw", "shuffle", "delta-shuffle", "horizontal"]
    if channels >= 3:
        modes += ["rgb-difference", "rgb-horizontal"]
    pools = {count: ThreadPoolExecutor(max_workers=count) for count in threads if count > 1}
    candidates: list[dict] = []
    try:
        for mode in modes:
            for stripe in stripes:
                started = time.perf_counter()
                blob = fast.encode(pixels, mode, stripe)
                encode_ms = (time.perf_counter() - started) * 1000.0
                for count in threads:
                    pool = pools.get(count)
                    decode = (lambda b, p=pool: parallel.decode(b, p))
                    row = measure("stripe-" + mode, stripe, count, blob, decode,
                                  encode_ms, 6, baseline_name)
                    candidates.append(row)
    finally:
        for pool in pools.values():
            pool.shutdown()

    # Apply baseline metrics after all PNG and OGTEX rows have been collected.
    for row in rows:
        row["baseline"] = baseline_name
        row["png_size_reduction_pct"] = 100.0 * (1 - row["bytes"] / baseline_size)
        row["png_decode_speedup"] = baseline_decode_ms / max(row["decode_ms"], 1e-12)

    # Record the frontier and three transparent selection rules. These are measured
    # on this machine and are research comparisons, not a cross-device guarantee.
    for row in candidates:
        row["pareto_optimal"] = not any(
            other["bytes"] <= row["bytes"] and other["decode_ms"] <= row["decode_ms"]
            and (other["bytes"] < row["bytes"] or other["decode_ms"] < row["decode_ms"])
            for other in candidates
        )
        row["selected_fastest_png_bound"] = False
        row["selected_smallest"] = False
        row["selected_fastest_within_3pct_min"] = False
        row["selected_fastest_within_5pct_min"] = False

    within_png = [row for row in candidates if row["bytes"] <= baseline_size]
    fastest_png_bound = min(within_png or candidates, key=lambda row: (row["decode_ms"], row["bytes"]))
    smallest = min(candidates, key=lambda row: (row["bytes"], row["decode_ms"]))
    min_bytes = smallest["bytes"]
    near_min = [row for row in candidates if row["bytes"] <= min_bytes * 1.03]
    fastest_near_min = min(near_min, key=lambda row: (row["decode_ms"], row["bytes"]))
    near_min_5pct = [row for row in candidates if row["bytes"] <= min_bytes * 1.05]
    fastest_near_min_5pct = min(near_min_5pct, key=lambda row: (row["decode_ms"], row["bytes"]))
    fastest_png_bound["selected_fastest_png_bound"] = True
    fastest_png_bound["selection_fastest_png_bound"] = (
        "Fastest candidate <= PNG level 6" if within_png else "Fastest candidate; all exceed PNG level 6"
    )
    smallest["selected_smallest"] = True
    fastest_near_min["selected_fastest_within_3pct_min"] = True
    fastest_near_min_5pct["selected_fastest_within_5pct_min"] = True
    for row in candidates:
        row.setdefault("selection_fastest_png_bound", "")

    for row in rows:
        row.setdefault("pareto_optimal", "")
        row.setdefault("selected_fastest_png_bound", "")
        row.setdefault("selected_smallest", "")
        row.setdefault("selected_fastest_within_3pct_min", "")
        row.setdefault("selected_fastest_within_5pct_min", "")
        row.setdefault("selection_fastest_png_bound", "")
    return rows


def parse_ints(value: str) -> tuple[int, ...]:
    values = tuple(int(part.strip()) for part in value.split(",") if part.strip())
    if not values or any(number <= 0 for number in values):
        raise argparse.ArgumentTypeError("Expected comma-separated positive integers")
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description="OGTEX v1.7 adaptive codec research benchmark")
    parser.add_argument("png", nargs="+", type=Path, help="8-bit or 16-bit PNG textures")
    parser.add_argument("--out", type=Path, default=Path("ogtex-v17-batch.csv"))
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--stripes", type=parse_ints, default=(32, 64, 128, 256))
    parser.add_argument("--threads", type=parse_ints, default=(1, 2, 4, 8))
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    rows: list[dict] = []
    for path in args.png:
        if not path.is_file():
            raise FileNotFoundError(path)
        print("\n[{}]".format(path.name))
        rows.extend(benchmark(path, args.repeats, args.stripes, args.threads))
    save_csv(args.out, rows)
    print("\nSaved {} rows to {}".format(len(rows), args.out.resolve()))


if __name__ == "__main__":
    main()
