# OGTEX Dark Rock Benchmark

Date: 2026-12-19
Input: 28 UINT16 PNG maps from the Dark Rock material, seven maps at each of 1K, 2K, 4K, and 8K
Artwork: [Dark Rock](https://polyhaven.com/a/dark_rock) by Amal Kumar, Poly Haven, CC0
Reference: OpenCV PNG Level 6, re-encoded from the same decoded pixels
OG14 decode: 8 threads, 128-pixel stripes, five timed repetitions per candidate
Environment: Windows 10, 16 logical processors, Python 3.9.7, OpenCV 5.0.0, NumPy 2.0.2

Every measured row passed exact pixel comparison. The CSV contains 292 rows,
including the PNG references and OG14 candidates. The selection below takes,
for each map, the fastest OG14 candidate no larger than that map's PNG Level 6
reference. It is a measured comparison rule, not a finalized encoder policy.

## Combined result

| Maps | PNG Level 6 total | Selected OG14 total | Size reduction |
| ---: | ---: | ---: | ---: |
| 28 | 1,978.66 MB | 1,712.59 MB | 13.45% |

Across maps, the median size reduction was 9.18% and median decode speedup was
8.51×. Every selected candidate decoded faster than its PNG Level 6 reference;
the slowest relative speedup was 2.35×. Results describe this machine and this
specific texture set.

## By resolution

| Resolution | Maps | PNG Level 6 total | Selected OG14 total | Size reduction | Median decode speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1K | 7 | 26.30 MB | 22.39 MB | 14.87% | 7.10× |
| 2K | 7 | 101.23 MB | 86.63 MB | 14.43% | 8.82× |
| 4K | 7 | 382.54 MB | 332.02 MB | 13.21% | 9.19× |
| 8K | 7 | 1,468.59 MB | 1,271.55 MB | 13.42% | 9.27× |

The total size reduction stayed within a fairly narrow 13.21–14.87% range
across these four resolutions. This is encouraging evidence against a large
resolution-driven swing for this material, but it does not establish behavior
for other materials or encoder settings.

## Per-map observations

- **Diffuse RGBA:** 19.2–19.5% smaller; 8.19–9.82× faster to decode.
- **ARM RGB:** 18.5–22.2% smaller; 6.86–8.52× faster.
- **Normal DX/GL RGB:** 4.8–8.5% smaller; 7.10–9.41× faster. The measured data
  was preserved as stored; no vector normalization or channel adjustment was
  applied.
- **Roughness RGB:** 34.1–34.5% smaller; 8.41–11.08× faster.
- **AO grayscale:** 7.1–12.2% smaller; 2.35–5.87× faster.
- **Displacement grayscale:** 0.7–7.9% smaller; 3.16–8.93× faster. At 4K and
  8K the selected fastest-within-size candidates were only 0.8% and 0.7%
  smaller, respectively.

The selected transform varied by map type. The RGB and RGBA color maps mostly
favored Shuffle; both normal maps favored Raw at every size; roughness favored
Raw; grayscale AO/displacement varied with resolution. This supports measuring
texture classes separately before proposing per-slot defaults.

## Scope and limitations

This run tests the 28 supplied 16-bit PNG maps only. The package also contains
EXR normal/roughness files; they were not part of this comparison. PNG Level 6
and OG14 candidates were decoded in the same process and compared as exact
integer arrays. Decode times are medians of five repetitions and hardware,
runtime, and thread-count dependent. Only one OG14 stripe height (128) and one
decode thread count (8) were used in this focused run; this is not a search for
the globally best setting.

Detailed measurements and hashes: [`ogtex-v17-dark-rock.csv`](ogtex-v17-dark-rock.csv).
