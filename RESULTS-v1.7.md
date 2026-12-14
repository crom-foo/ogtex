# OGTEX v1.7 Research Run

Date: 2026-12-14  
Inputs: Diffuse UINT8 RGB, Displacement UINT16 R, Normal UINT16 RGB  
Environment: Windows 10, 16 logical processors, Python 3.9.7, OpenCV 5.0.0, NumPy 2.0.2  
Decode repeats: 10; PNG reference: OpenCV PNG Level 6

All 271 CSV rows passed bit-exact verification. The CSV includes both the
source PNG SHA-256 and the SHA-256 of the normalized decoded pixel array.
Normal Map data was preserved as loaded; no vector normalization, channel
conversion, or other texture-specific adjustment was applied.

| Input | PNG Level 6 | Fastest candidate within PNG size | Smallest candidate |
|---|---:|---:|---:|
| Diffuse UINT8 RGB | 7,224,014 B / 66.98 ms | RGB Difference, 7,051,635 B / 7.74 ms | RGB Horizontal, 6,624,071 B / 9.38 ms |
| Displacement UINT16 R | 6,012,068 B / 57.50 ms | Shuffle, 5,306,434 B / 5.15 ms | Delta Shuffle, 5,119,526 B / 13.92 ms |
| Normal UINT16 RGB | 20,804,498 B / 157.57 ms | Raw transform, 16,918,997 B / 14.04 ms | Shuffle, 16,173,360 B / 18.25 ms |

The Normal PNG is 2048×2048, 3-channel UINT16 (25,165,824 decoded bytes).
The measured fastest-within-PNG-size candidate is 18.68% smaller and 11.22×
faster than the Level 6 PNG baseline. The smallest candidate is 22.26% smaller
and 8.63× faster. Here “Raw transform” means no predictor before zlib; it is
still compressed and is not an uncompressed fallback.

The displacement result also demonstrates threshold sensitivity: the fastest
candidate within 3% of minimum size is Delta Shuffle (5,120,641 B / 12.63 ms),
while the 5% threshold admits Shuffle (5,306,434 B / 5.15 ms). These are
research comparisons on this environment, not a finalized production policy.

The historical v1.6.1 CSV was generated with different OpenCV and NumPy
versions, so decode times should not be compared directly across those runs.

## Deterministic Boundary Regression

`test_boundaries_v17.py` passed **1,216 codec/stripe/thread cases** across 30
synthetic image cases. It covered UINT8 and UINT16 with 1–4 channels, sizes
1×1, 17×31, 257×259, and 2049×2047, Stripe heights 32/64/128/256, and serial
and 8-thread decode. All OGTEX round trips were bit-exact. Synthetic RGBA
images included alpha values 0, 1, midpoint, and maximum, with nonzero RGB
under fully transparent pixels; values remained exact.

PNG save/load pixel checks passed for all 1–4 channel combinations. Gray+Alpha
fixtures use the included PNG writer because OpenCV's writer does not emit
2-channel PNGs in this setup. UINT8 and UINT16 Gray+Alpha 2K fixtures also
completed the full benchmark: 130 rows, all bit-exact. Against the generated
filtered PNG source, UINT8's smallest candidate was 1,157,527 B / 6.89 ms
(28.80% smaller); UINT16's was 5,778,710 B / 10.03 ms (28.84% smaller).
These are deterministic synthetic fixtures for path coverage, not representative
game-texture compression claims.

The boundary test does not yet cover malformed or truncated OGTEX containers.

## User-Provided 16-bit Normal Maps

Inputs: `cracked_concrete_nor_gl_2k.png` (2048×2048 RGB UINT16) and
`curly_teddy_checkered_nor_gl_2k.png` (2048×1728 RGB UINT16). Source and decoded
pixel SHA-256 hashes are recorded in `ogtex-v17-normal-full.csv` and
`ogtex-v17-normal-predictor.csv`. All tested OGTEX candidates were bit-exact.

| Input | PNG Level 6 | Fastest OGTEX no larger than PNG (8 threads) | Smallest OGTEX (8 threads) |
|---|---:|---:|---:|
| Cracked Concrete Normal | 20,804,498 B / 130.06 ms | RGB Difference, 18,754,720 B / 13.86 ms | Shuffle, 16,173,360 B / 17.48 ms |
| Curly Teddy Normal | 16,724,678 B / 115.02 ms | Raw transform, 14,455,271 B / 13.00 ms | Shuffle, 13,093,638 B / 16.12 ms |

For these two maps, the fastest candidate within the PNG size limit was 9.85%
and 13.57% smaller than PNG Level 6, and decoded 9.39× and 8.85× faster,
respectively. The smallest candidates were 22.26% and 21.70% smaller, and
7.44× and 7.14× faster. Serial measurements are also in the CSV; they show
much smaller speedups, so the parallel results must be labeled as 8-thread
prototype measurements.

### Exact Normal-Z Predictor Experiment

`benchmark_normal_predictor.py` applied the integer positive-Z predictor from
the math draft before each existing v1.7 codec. It tested six codec modes at
stripe heights 64, 128, and 256, with ten serial decode repetitions per result.
All 72 image/profile/codec/stripe combinations were bit-exact. UINT8 and
UINT16 edge-value arrays plus seeded random arrays also passed exact inverse
checks.

The predictor did not improve either asset. The smallest baseline transform
was Shuffle at 16,173,360 B and 13,093,638 B. The smallest predictor results
were 19,722,011 B and 16,025,110 B, respectively: 21.94% and 22.39% larger.
Predictor decode medians were slower than their corresponding best-size
baseline measurements (138.32 vs 100.79 ms; 127.34 vs 80.47 ms). These serial
results include the predictor inverse. Keep the Normal option metadata-only;
do not include this predictor in the default codec set based on current evidence.

The source EXR files are present, but this environment's OpenCV decoder could
not read them, even with OpenEXR I/O enabled. Therefore these runs compare the
saved PNG pixels and do not verify the EXR-to-PNG conversion numerically.


## Full Supplied Texture Set: 13 PNG Files

The same v1.7 benchmark was run on all 13 PNG files found under `test-data/normal-maps`, with stripe heights 128/256, serial and 8-thread decode, and ten timed repetitions. All 321 rows passed bit-exact verification. The CSV records file and decoded-pixel SHA-256 hashes, formats, timings, and PNG level 1/3/6/9 baselines.

The table's selected OGTEX is the fastest 8-thread candidate no larger than PNG Level 6. The smallest candidate is shown separately because it can decode more slowly. All values are measurements on this machine and these exact source PNG pixel arrays.

| PNG asset | PNG Level 6 | Selected OGTEX | Selected size / decode / reduction | Smallest tested candidate |
|---|---:|---|---:|---|
| `cracked_concrete_diff_2k.png` | 7,224,014 B | rgb-difference / 256 | 7,040,651 B / 7.88 ms / 2.5% | rgb-horizontal / 256 / 6,624,071 B |
| `cracked_concrete_disp_2k.png` | 6,012,068 B | shuffle / 256 | 5,303,414 B / 5.62 ms / 11.8% | delta-shuffle / 256 / 5,119,526 B |
| `cracked_concrete_nor_gl_2k.png` | 20,804,498 B | raw / 128 | 16,918,997 B / 13.76 ms / 18.7% | shuffle / 256 / 16,173,360 B |
| `cracked_concrete_wall_disp_2k.png` | 6,123,245 B | shuffle / 256 | 5,575,184 B / 5.87 ms / 9.0% | delta-shuffle / 256 / 5,136,377 B |
| `curly_teddy_checkered_anisotropy_rotation_2k.png` | 6,790,304 B | delta-shuffle / 128 | 6,553,541 B / 11.04 ms / 3.5% | delta-shuffle / 256 / 6,553,318 B |
| `curly_teddy_checkered_anisotropy_strength_2k.png` | 6,907,590 B | delta-shuffle / 128 | 6,734,586 B / 10.83 ms / 2.5% | delta-shuffle / 128 / 6,734,586 B |
| `curly_teddy_checkered_diff_2k.png` | 5,386,066 B | horizontal / 256 | 5,316,278 B / 7.70 ms / 1.3% | rgb-horizontal / 256 / 4,879,495 B |
| `curly_teddy_checkered_disp_2k.png` | 5,736,887 B | shuffle / 128 | 5,564,015 B / 5.36 ms / 3.0% | delta-shuffle / 256 / 4,813,942 B |
| `curly_teddy_checkered_metal_2k.png` | 5,591,837 B | raw / 128 | 5,037,084 B / 7.93 ms / 9.9% | raw / 256 / 5,034,331 B |
| `curly_teddy_checkered_nor_gl_2k.png` | 16,724,678 B | raw / 128 | 14,455,271 B / 13.38 ms / 13.6% | shuffle / 256 / 13,093,638 B |
| `curly_teddy_checkered_rough_2k.png` | 8,541,839 B | raw / 128 | 6,056,366 B / 7.60 ms / 29.1% | raw / 256 / 6,049,004 B |
| `curly_teddy_checkered_spec_ior_2k.png` | 6,442,835 B | delta-shuffle / 128 | 6,062,530 B / 11.11 ms / 5.9% | delta-shuffle / 128 / 6,062,530 B |
| `gravel_concrete_disp_2k.png` | 6,812,893 B | shuffle / 128 | 6,676,815 B / 7.37 ms / 2.0% | delta-shuffle / 256 / 6,167,504 B |


The diffuse PNGs derived from JPG are treated as the exact saved PNG pixel reference; the benchmark says nothing about information already lost in the JPG. EXR-derived PNGs are likewise benchmarked as PNG pixels. EXR files could not be decoded by the installed OpenCV build, including with OpenEXR I/O enabled, so EXR-to-PNG sample equivalence remains unverified.
