"""Generate repeatable 2K UINT8/UINT16 Gray+Alpha PNG benchmark fixtures."""
from pathlib import Path

import numpy as np

from png_test_utils import write_gray_alpha_png


def main():
    output = Path(__file__).with_name("fixtures")
    output.mkdir(exist_ok=True)
    height = width = 2048
    y, x = np.indices((height, width), dtype=np.uint32)
    for dtype in (np.uint8, np.uint16):
        maximum = np.iinfo(dtype).max
        rng = np.random.default_rng(2048 + np.dtype(dtype).itemsize)
        noise = rng.integers(0, max(2, maximum // 64), (height, width), dtype=np.uint32)
        gray = ((x * 3 + y * 2 + noise) % (maximum + 1)).astype(dtype)
        alpha = ((x + y * 3) % (maximum + 1)).astype(dtype)
        # Preserve meaningful gray samples under fully transparent texels.
        for row, col, value in ((0, 0, 0), (0, width - 1, 1),
                                (height - 1, 0, maximum // 2),
                                (height - 1, width - 1, maximum)):
            gray[row, col] = maximum - value
            alpha[row, col] = value
        pixels = np.stack((gray, alpha), axis=-1)
        path = output / "gray_alpha_{}_2k.png".format(np.dtype(dtype).name)
        write_gray_alpha_png(path, pixels, compression=6)
        print("{}: {} bytes".format(path.name, path.stat().st_size))


if __name__ == "__main__":
    main()
