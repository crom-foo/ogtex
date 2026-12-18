# OGTEX Format Math Draft

Status: research draft; this is not a frozen binary specification.  
Scope: lossless UINT8/UINT16 pixels, 1–4 named channels, independent horizontal stripes.

## 1. Sample and image model

For sample depth `b` in `{8, 16}` define:

```text
Q = 2^b
M = Q - 1
sample values are integers in [0, M]
```

The initial container uses one sample type for the whole image. Export inherits
the input type by default. A deliberate UINT16-to-UINT8 conversion is lossy and
must not be described as a bit-exact round trip. A collector initially accepts
inputs with matching width, height, and sample type. It does not resize,
resample, apply gamma, premultiply alpha, or normalize vectors.

Pixels are stored in row-major order. The container records channel names and
their order. A normal color image uses its declared channel order; an importer
must never assume that OpenCV's BGR memory layout is the file's canonical order.
For a portable byte stream, UINT16 samples are serialized little-endian; this
wire rule is independent of the host CPU's byte order. UINT8 has one byte per
sample. Header integer byte order still needs to be frozen with the container
specification.

## 2. Modular residual arithmetic

All reversible integer differences use arithmetic modulo `Q`:

```text
residual = (value - prediction) mod Q
value    = (residual + prediction) mod Q
```

This rule covers boundary values and unsigned wraparound for both UINT8 and
UINT16. It is the common exactness rule for the transforms below.
The inverse is exact because `((value - prediction) + prediction) mod Q = value`
for every stored sample in `[0, Q-1]`.

## 3. Candidate transforms already used by the prototype

### 3.1 Raw

No prediction or channel transform is applied. The pixel bytes are passed to
the selected lossless compressor. In the current prototype, `raw` still uses
zlib; it is not an uncompressed fallback.

### 3.2 Byte Shuffle

For each pixel sample `v`, split its bytes into low-to-high byte planes:

```text
plane[j][sample] = (v >> (8*j)) & 255
for j in 0 .. (b/8 - 1)
```

Emit planes in channel-major, then low-byte-first order. This must be specified
with integer shifts in the file format, independent of host endianness. For
UINT8 this transform is a no-op apart from channel/stream ordering.

### 3.3 Horizontal Difference

Apply independently to every row and channel. The first pixel predicts zero;
each later pixel predicts the preceding pixel in the same row:

```text
d[y, 0, c] = a[y, 0, c]
d[y, x, c] = (a[y, x, c] - a[y, x-1, c]) mod Q   when x > 0
```

Restore with a row-wise prefix sum modulo `Q`:

```text
a[y, x, c] = (a[y, x-1, c] + d[y, x, c]) mod Q
```

The first sample uses a zero previous value. Rows and stripes have no
cross-boundary dependency.

### 3.4 Channel Difference (prototype: RGB Difference)

For images with at least three channels, preserve channel 1 and use it as the
predictor for channels 0 and 2. A fourth channel is unchanged:

```text
C0' = (C0 - C1) mod Q
C1' = C1
C2' = (C2 - C1) mod Q
C3' = C3   (if present)
```

One- and two-channel images bypass this transform. In particular, Gray+Alpha
remains two independent sample planes; alpha is not folded into gray.

Inverse:

```text
C0 = (C0' + C1') mod Q
C1 = C1'
C2 = (C2' + C1') mod Q
C3 = C3'  (if present)
```

This is an integer transform over stored channel values. The prototype calls
it RGB Difference because its loader orders ordinary color data as R,G,B,A.
For a general channel container, these equations operate on channel indices,
not semantic color names. It does not interpret values as sRGB or linear light.

### 3.5 RGB Horizontal

Apply Channel Difference first, then Horizontal Difference to every transformed
channel. Decode in reverse order: horizontal prefix sum, then inverse Channel
Difference. Both steps are exact modulo `Q`.

### 3.6 Delta Shuffle

Apply Horizontal Difference to every channel, then Byte Shuffle. Decode by
unshuffling first and applying the horizontal prefix sum second.

## 4. Stripes and compressed chunks

For image height `H` and stripe height `S > 0`:

```text
stripe_count = ceil(H / S)
stripe_y[i]  = i * S
stripe_h[i]  = min(S, H - stripe_y[i])
```

The final stripe may be shorter than `S`. Each stripe is transformed and
compressed independently; prediction never crosses a stripe boundary. The
prototype uses zlib-wrapped Deflate per stripe. A future container directory
will need each chunk's offset, compressed length, and expected decoded length.

## 5. Normal profile candidate (not enabled by default)

The Normal checkbox initially selects a semantic profile only. It must not
change samples, normalize vectors, flip Y, or omit a channel. A possible
lossless predictor for tangent-space normals can be evaluated separately. This
candidate assumes R and G are UNORM encodings of signed X and Y in `[-1, 1]`,
and B is the encoded Z channel:

```text
X = 2*R - M
Y = 2*G - M
Zpred = floor_sqrt(max(0, M*M - X*X - Y*Y))
Bpred = clamp(floor((Zpred + M + 1) / 2), 0, M)
dB = (B - Bpred) mod Q
```

For UINT16, the squared terms exceed signed 32-bit range. Implement this
calculation with signed 64-bit intermediates, including the subtraction before
clamping to zero.

Encode `R` and `G` unchanged and encode `dB` in place of `B`. Decode computes
the same `Bpred` from the restored `R` and `G`, then obtains
`B = (Bpred + dB) mod Q`. Integer square root and integer rounding make the
prediction deterministic across platforms. The residual keeps this transform
bit-exact even when input vectors are not unit length or have negative Z; in
those cases compression may simply be worse. `Bpred` is only a predictor, not
an instruction to discard or reconstruct the source channel.

This formula was tested as a research candidate on two 16-bit RGB tangent
normal PNGs. It restored both files exactly, and synthetic UINT8/UINT16 edge
and seeded-random arrays also round-tripped exactly. However, the best encoded
result was 21.94% larger on cracked_concrete and 22.39% larger on
curly_teddy_checkered than the best unmodified pixel transform; measured
decode times were also slower. Keep Normal as interpretation metadata only for
now. Do not enable this predictor in the format or encoder by default. The
result is limited to these two source maps and this prototype implementation.

## 6. Interpretation metadata

Sample depth, channel names, texture profile, and color encoding describe the
stored values; they do not alter the lossless codec math. Examples:

```text
sample_type = UINT16
channels = [Normal.X, Normal.Y, Normal.Z]
profile = Normal
color_encoding = NonColor
```

Color-bearing channels may declare an encoding such as sRGB or Linear. The
decoder still returns the stored integer samples exactly. A Blender importer
may use the metadata to select its color interpretation. Additional packed
data channels are NonColor by default. The initial format uses straight alpha
and preserves RGB values under fully transparent pixels; it does not premultiply
or unpremultiply.

### 6.1 Future slot-aware transform profiles

The planned Blender workflow may assign semantic slots to container channels.
The initial candidate set discussed is Alpha, Roughness, Metallic, Normal,
Displacement, Ambient Occlusion (AO), and Bump. This list describes intended
use, not a frozen format enum; it should be extensible for future slots.

Slot metadata may guide a reversible, slot-specific integer predictor or
transform, but no per-slot formula is selected or enabled by this draft. The
current general transforms remain the baseline. A specialized transform should
be added only after bit-exact round-trip and size/decode comparisons on varied
real textures. The container must identify the transform and its version so a
decoder can reproduce it; slot meaning remains separate from the stored pixel
values. Bump and Displacement may share scalar height data while retaining
distinct semantic roles and Blender connections.

The Blender add-on should expose outputs only for slots present in the source.
Hiding an unused output must preserve the slot definition and settings in the
container so a later add-on version can reveal it again. Data slots use
Non-Color interpretation by default; color-bearing slots would require an
explicit color-encoding rule.

## 7. Required math checks before freezing the specification

- Exact round trip at values `0`, `1`, `M-1`, and `M` for UINT8 and UINT16.
- All current transforms on 1–4 channels, including alpha and named channels.
- Horizontal rows of width 1 and stripes with a short final stripe.
- Parallel decode in any order produces the same canonical pixel array.
- The proposed Normal predictor is compared for encoded size and decode time;
  every result must remain bit-exact.
- Color metadata is checked separately from sample equality: encoding and
  decoding must not apply a transfer curve.
