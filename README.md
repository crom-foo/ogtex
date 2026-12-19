# OGTEX — Open Game Texture

<p align="center"><img src="assets/ogtex-mark.png" alt="OGTEX symbol mark" width="180"></p>
<p align="center">Crom &amp; GPT</p>

<p align="center">
  <a href="https://github.com/crom-foo/ogtex/releases/tag/viewer-v0.1.0"><img src="website/assets/download-badge.svg" alt="Download OGTEX Viewer 0.1.0" width="286"></a>
</p>
<p align="center">Windows Portable · Viewer 0.1.0 · <a href="https://crom-foo.github.io/ogtex/">Project website</a></p>
<p align="center">OG14 · PNG · JPEG · WebP · GIF · BMP<br>Zoom · Channel inspection · Pixel comparison · Folder browsing</p>
<p align="center"><strong>Keep every pixel. Store less. Decode faster.</strong></p>
<p align="center"><strong>13.45% less total file size</strong> · <strong>8.51× median decode speedup</strong> · <strong>28/28 bit-exact</strong></p>
<p align="center">Latest Dark Rock run · 16-bit PNG · 1K–8K · size vs. PNG Level 6 · 8-thread OG14. <a href="RESULTS-dark-rock.md">Full results</a> · <a href="ogtex-v17-dark-rock.csv">CSV</a></p>
<p align="center"><img src="website/assets/viewer-preview.png" alt="OGTEX Viewer interface preview displaying a Cracked Concrete normal map" width="850"></p>
<p align="center">Viewer interface preview · Texture: <a href="https://polyhaven.com/a/cracked_concrete">Cracked Concrete</a> by Dimitrios Savva, Poly Haven, CC0</p>

**Research prototype for lossless compression and fast decoding of integer game textures.**

> Smaller. Faster. Lossless. — a project goal, not a guarantee for every image or computer.

[한국어 안내](README.ko.md)

## What is OGTEX?

OGTEX explores ways to store game textures with integer samples more compactly
and restore them quickly and exactly. The current research scope is UINT8 and
UINT16 image data with one to four channels. It does not target floating-point
formats such as EXR.

The project focuses on exact pixel preservation. The encoder and decoder must
not silently apply gamma conversion, color-space conversion, normal
normalization, channel reinterpretation, or other pixel adjustments.

## Current status

**Research Prototype.** This repository contains the Python/NumPy v1.7 format
tester and experimental OG14 container. OG14 is not a finalized or stable
interchange format. The viewer includes a native Rust decoder for the supported
research transforms. Broader compatibility and corruption testing remain future work.

The current benchmark explored six lossless transforms, independent horizontal
stripes, and parallel decoding. The encoder can compare candidates, but its
selection rules are experimental and measured on the computer running the test.

## Latest benchmark: Dark Rock, 1K–8K

The latest focused run processed 28 supplied UINT16 PNG maps from the Dark Rock
material, seven at each resolution from 1K through 8K. All 292 measured rows
passed bit-exact verification. For each map, the fastest 8-thread OG14 candidate
no larger than its PNG Level 6 re-encode was selected. Together those candidates
were 13.45% smaller than PNG Level 6 and had an 8.51× median per-map decode
speedup. Every selected candidate was smaller and faster than its reference.

Total size reduction stayed between 13.21% and 14.87% across the four
resolutions. Individual map types varied: roughness fell about 34%, normal maps
about 5–8%, and displacement at 4K/8K fell less than 1%. Five timed decode
repetitions were used with 128-pixel stripes and 8-thread decoding. These
measurements describe this prototype, this computer, and these PNG pixel arrays;
they do not predict other hardware or total game loading time. The source maps
are not included in this repository.

See [the Dark Rock report](RESULTS-dark-rock.md) and
[its 292-row CSV](ogtex-v17-dark-rock.csv).
Source artwork: [Dark Rock](https://polyhaven.com/a/dark_rock) by Amal Kumar,
Poly Haven, CC0.

In the earlier four-material run, 28 supplied textures were 17.5% smaller
than their delivered PNG files, with an 8.42× median decode speedup. That run
used a different image set and size reference; its details remain in the
[historical v1.7 results](RESULTS-v1.7.md) and
[CSV](ogtex-v17-texture-package.csv).

An experimental Normal-Z predictor restored its test images exactly, but made
the two tested normal maps about 22% larger and decoded more slowly. It is not
used by the default codec candidates. The Normal profile remains descriptive
metadata in the current design.

See [the full results](RESULTS-v1.7.md),
[the 28-texture CSV](ogtex-v17-texture-package.csv), and
[the format math draft](docs/OGTEX-Format-Math-Draft.md).

## OGTEX Viewer

The experimental [Tauri viewer](viewer/README.md) opens common images and
research OG14 files. It provides zoom, channel inspection, pixel values and
exact comparison. See its README for Windows build and run instructions.
Windows portable builds are available on the [Releases page](https://github.com/crom-foo/ogtex/releases).
See [sample credits](viewer/samples/README.md) for the original texture source.

## Run a benchmark

Tested with Python 3.9, NumPy, and OpenCV:

```powershell
python -m pip install numpy opencv-python
python run_v17.py "path\to\texture.png" --out results.csv
```

The benchmark accepts UINT8/UINT16 PNG images with one to four channels. For
the complete options, run `python run_v17.py --help`. The CSV includes source
and decoded-pixel SHA-256 hashes, image properties, encoded sizes, timing
statistics, and bit-exact results.

To run the deterministic boundary regression:

```powershell
python test_boundaries_v17.py
```

Generated Gray+Alpha PNG fixtures are not included. Create them locally with
`python make_gray_alpha_fixtures.py`; then pass the generated files to
`run_v17.py`.

## Development principles

- Preserve UINT8 and UINT16 sample values exactly in lossless mode.
- Treat texture meaning as metadata; never change samples implicitly.
- Prefer simple, fast decoding over small compression gains that add decoder cost.
- Keep encoder settings automatic for typical users.
- Publish benchmark conditions and limitations with performance claims.
- Keep the format specification and decoder implementation open for review.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
