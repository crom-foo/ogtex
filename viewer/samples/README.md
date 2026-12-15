# OGTEX sample textures

These files are lossless OG14 research encodings of the local 2K PNG maps
listed below. They are intended for testing OGTEX Viewer 0.1.0 and the
experimental codecs used by the OGTEX v1.7 Format Tester.

## Original asset

- **Asset** — [Cracked Concrete](https://polyhaven.com/a/cracked_concrete)
- **Artist** — Dimitrios Savva, as credited on Poly Haven's asset page
- **Source** — Poly Haven
- **Asset license** — [CC0](https://polyhaven.com/license)

Poly Haven's CC0 license permits redistribution and does not require attribution.
The credit is included to identify the original artwork. OGTEX performed the
encoding and verification of these sample files.

## Samples

| OG14 file | Local source PNG | Layout | Codec | Stripe height |
| --- | --- | --- | --- | --- |
| `cracked-concrete-color.og14` | `cracked_concrete_diff_2k.png` | 2048 × 2048, RGB, UINT8 | rgb-horizontal | 128 |
| `cracked-concrete-normal.og14` | `cracked_concrete_nor_gl_2k.png` | 2048 × 2048, RGB, UINT16 | rgb-horizontal | 128 |

Both samples were encoded with `fast.encode` at zlib level 6. Decoding was
checked against the loaded PNG sample values for exact equality. OG14 remains
an experimental container. The viewer and tester version numbers identify
their respective tools.

## SHA-256

| File | SHA-256 |
| --- | --- |
| `cracked-concrete-color.og14` | `e3d1d66e1cfa54fa501e5a96fd24be7c9c3c4bc9b6519f087021e2e2637c35aa` |
| `cracked-concrete-normal.og14` | `30ed02e697ba76ca4577ffec6469c7e3befc62abbb6675ebf9383b0e397300de` |
| `cracked_concrete_diff_2k.png` | `e94dea07c2c275b58b1beea288782a6f54dc8bc18891ec5ca4547972c0626ddd` |
| `cracked_concrete_nor_gl_2k.png` | `e19ae6cfdd7a992c4a8319c87e5ade43f8907e6cf86b7355fe67a30b51174c7c` |
