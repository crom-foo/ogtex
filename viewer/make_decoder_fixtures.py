"""Generate small synthetic OG14 fixtures using the Python reference encoder."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fast
import predict


def main():
    cases = []
    for bits in (8, 16):
        dtype = np.uint8 if bits == 8 else np.uint16
        for channels in range(1, 5):
            indices = np.arange(5 * 7 * channels, dtype=np.uint32)
            values = (indices * 997 + (indices % 7) * 73 + 211).astype(dtype)
            image = values.reshape(5, 7, channels)
            modes = ('raw', 'channel', 'shuffle', 'delta-shuffle') + predict.MODES
            for mode in modes:
                if mode.startswith('rgb-') and channels < 3:
                    continue
                for block in (0, 2):
                    cases.append(dict(bits=bits, channels=channels, mode=mode,
                                      block=block, hex=fast.encode(image, mode, block).hex()))
    path = Path(__file__).resolve().parent / 'src-tauri' / 'tests' / 'og14-fixtures.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cases, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
