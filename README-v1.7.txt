OGTEX Format Tester v1.7 research benchmark

This is a research benchmark built from the v1.6.1 prototype. It keeps the
experimental OG14 encoder/decoder and adds explicit v1.7 selection comparisons.
It does not define a stable OGTEX file format or production auto-selection rule.

Run from this folder:
  python run_v17.py "path\to\texture.png" ["path\to\another.png"]

Optional settings:
  --out ogtex-v17-batch.csv
  --repeats 10
  --stripes 32,64,128,256
  --threads 1,2,4,8

The CSV records source-file and decoded-pixel SHA-256 hashes, image properties,
environment versions, encoded sizes, encode time, median/min/max decode time,
bit-exact round-trip status, PNG references, and the Pareto frontier. For PNG
types OpenCV can encode, references use Levels 1/3/6/9; Gray+Alpha uses its
source PNG as the reference. It marks four measured choices independently:
  * fastest candidate no larger than PNG Level 6 (or fastest overall if none fit)
  * smallest encoded candidate
  * fastest candidate within 3% and 5% of the smallest encoded candidate

All codec decode timings include OG14 parsing, zlib decompression, inverse
transform, and output array creation. PNG timings include OpenCV PNG decoding
and channel-order conversion. File I/O is excluded. The 3% and 5% limits are
sensitivity comparisons, not production defaults. The measured choice is
specific to the computer running this benchmark; it does not predict speed on
other users' machines. The diffuse input is already a PNG converted from JPG,
so the lossless comparison applies to the saved PNG pixels only.

Dependencies: Python 3, NumPy, OpenCV (opencv-python).

Deterministic boundary regression:
  python test_boundaries_v17.py

This checks odd and tiny dimensions, short final stripes, UINT8/UINT16,
1–4 channels, serial/8-thread decoding, and alpha edge values. A small
standards-compliant PNG writer creates Gray+Alpha (color type 4) test files,
including UINT16. Generate reusable 2K fixtures with:
  python make_gray_alpha_fixtures.py

The generated fixtures live in `fixtures/` and can be passed to `run_v17.py`.
