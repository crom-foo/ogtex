use base64::{engine::general_purpose::STANDARD, Engine};
use flate2::bufread::ZlibDecoder;
use image::{DynamicImage, ImageReader};
use serde::Deserialize;
use std::{
    fs,
    io::{Cursor, Read},
    path::Path,
};

const MAX_FILE_BYTES: u64 = 512 * 1024 * 1024;
const MAX_PIXELS: usize = 32 * 1024 * 1024;
const MAX_HEADER_BYTES: usize = 1024 * 1024;

pub struct ImageData {
    pub name: String,
    pub width: usize,
    pub height: usize,
    pub channels: usize,
    pub bits: u8,
    pub samples: Vec<u16>,
    pub file_bytes: u64,
    pub format: String,
    pub codec: Option<String>,
    pub stripe_height: Option<usize>,
}

impl ImageData {
    pub fn preview(&self) -> String {
        let max = if self.bits == 16 { 65535u32 } else { 255u32 };
        let scale = |value: u16| ((u32::from(value) * 255 + max / 2) / max) as u8;
        let mut rgba = Vec::with_capacity(self.width * self.height * 4);
        for p in self.samples.chunks_exact(self.channels) {
            let (r, g, b, a) = match self.channels {
                1 => (p[0], p[0], p[0], max as u16),
                2 => (p[0], p[0], p[0], p[1]),
                3 => (p[0], p[1], p[2], max as u16),
                _ => (p[0], p[1], p[2], p[3]),
            };
            rgba.extend_from_slice(&[scale(r), scale(g), scale(b), scale(a)]);
        }
        STANDARD.encode(rgba)
    }
}

fn validate_shape(width: usize, height: usize, channels: usize) -> Result<usize, String> {
    let pixels = width
        .checked_mul(height)
        .ok_or("Image dimensions overflow")?;
    if width == 0 || height == 0 || pixels > MAX_PIXELS || !(1..=4).contains(&channels) {
        return Err("Unsupported image dimensions or channel count".into());
    }
    pixels
        .checked_mul(channels)
        .ok_or_else(|| "Image size overflow".into())
}

pub fn load_image(path: &str) -> Result<ImageData, String> {
    let path = Path::new(path);
    let metadata = fs::metadata(path).map_err(|e| format!("Cannot access file: {e}"))?;
    if metadata.len() > MAX_FILE_BYTES {
        return Err("File exceeds the 512 MiB viewer limit".into());
    }
    let bytes = fs::read(path).map_err(|e| format!("Cannot read file: {e}"))?;
    let name = path
        .file_name()
        .and_then(|v| v.to_str())
        .unwrap_or("Image")
        .to_owned();
    let mut data = if bytes.starts_with(b"OG14") {
        decode_og14(&bytes)?
    } else {
        decode_standard(&bytes)?
    };
    data.name = name;
    data.file_bytes = bytes.len() as u64;
    Ok(data)
}

fn decode_standard(bytes: &[u8]) -> Result<ImageData, String> {
    let reader = ImageReader::new(Cursor::new(bytes))
        .with_guessed_format()
        .map_err(|e| format!("Cannot identify image: {e}"))?;
    let format = reader.format().ok_or("Unsupported image format")?;
    let format_name = format!("{format:?}").to_uppercase();
    let (w, h) = reader
        .into_dimensions()
        .map_err(|e| format!("Invalid image: {e}"))?;
    validate_shape(w as usize, h as usize, 4)?;
    let mut reader = ImageReader::new(Cursor::new(bytes))
        .with_guessed_format()
        .map_err(|e| format!("Cannot identify image: {e}"))?;
    let mut limits = image::Limits::default();
    limits.max_alloc = Some(512 * 1024 * 1024);
    reader.limits(limits);
    let image = reader
        .decode()
        .map_err(|e| format!("Cannot decode image: {e}"))?;
    let (channels, bits, samples) = match image {
        DynamicImage::ImageLuma8(i) => (1, 8, i.into_raw().into_iter().map(u16::from).collect()),
        DynamicImage::ImageLumaA8(i) => (2, 8, i.into_raw().into_iter().map(u16::from).collect()),
        DynamicImage::ImageRgb8(i) => (3, 8, i.into_raw().into_iter().map(u16::from).collect()),
        DynamicImage::ImageRgba8(i) => (4, 8, i.into_raw().into_iter().map(u16::from).collect()),
        DynamicImage::ImageLuma16(i) => (1, 16, i.into_raw()),
        DynamicImage::ImageLumaA16(i) => (2, 16, i.into_raw()),
        DynamicImage::ImageRgb16(i) => (3, 16, i.into_raw()),
        DynamicImage::ImageRgba16(i) => (4, 16, i.into_raw()),
        _ => return Err("Floating-point images are not supported".into()),
    };
    Ok(ImageData {
        name: String::new(),
        width: w as usize,
        height: h as usize,
        channels,
        bits,
        samples,
        file_bytes: 0,
        format: format_name,
        codec: None,
        stripe_height: None,
    })
}

#[derive(Deserialize)]
struct Og14Header {
    shape: [usize; 3],
    dtype: String,
    mode: String,
    block: usize,
    lengths: Vec<usize>,
}

fn decode_og14(bytes: &[u8]) -> Result<ImageData, String> {
    if bytes.len() < 8 {
        return Err("Truncated OG14 header".into());
    }
    let header_len = u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize;
    if header_len > MAX_HEADER_BYTES || header_len > bytes.len() - 8 {
        return Err("Invalid OG14 header length".into());
    }
    let header: Og14Header = serde_json::from_slice(&bytes[8..8 + header_len])
        .map_err(|e| format!("Invalid OG14 metadata: {e}"))?;
    let [height, width, channels] = header.shape;
    let sample_count = validate_shape(width, height, channels)?;
    let bits = match header.dtype.as_str() {
        "uint8" => 8u8,
        "uint16" => 16u8,
        _ => return Err("Unsupported OG14 sample type".into()),
    };
    let mode = header.mode.as_str();
    let supported = [
        "raw",
        "channel",
        "shuffle",
        "delta-shuffle",
        "horizontal",
        "vertical",
        "row-adaptive",
        "rgb-difference",
        "rgb-horizontal",
        "rgb-vertical",
        "rgb-row-adaptive",
    ];
    if !supported.contains(&mode) {
        return Err(format!("Unsupported OG14 codec: {mode}"));
    }
    if mode.starts_with("rgb-") && channels < 3 {
        return Err("RGB codec requires at least 3 channels".into());
    }
    let step = if header.block == 0 {
        height
    } else {
        header.block
    };
    let stripe_count = height.div_ceil(step);
    if header.lengths.len() != stripe_count {
        return Err("Invalid OG14 stripe count".into());
    }
    let bytes_per_sample = usize::from(bits / 8);
    let mask = if bits == 16 { u16::MAX } else { 255 };
    let mut samples = Vec::with_capacity(sample_count);
    let mut offset = 8 + header_len;
    for (stripe, length) in header.lengths.iter().copied().enumerate() {
        let end = offset
            .checked_add(length)
            .ok_or("OG14 stripe offset overflow")?;
        if end > bytes.len() {
            return Err("Truncated OG14 stripe".into());
        }
        let rows = step.min(height - stripe * step);
        let pixels = rows * width;
        let count = pixels * channels;
        let adaptive = mode.ends_with("row-adaptive");
        let expected = count * bytes_per_sample + if adaptive { rows } else { 0 };
        let mut decoder = ZlibDecoder::new(Cursor::new(&bytes[offset..end]));
        let mut raw = Vec::with_capacity(expected);
        (&mut decoder)
            .take(expected as u64 + 1)
            .read_to_end(&mut raw)
            .map_err(|e| format!("Invalid compressed stripe: {e}"))?;
        if raw.len() != expected || decoder.total_in() != length as u64 {
            return Err("OG14 stripe length does not match its dimensions".into());
        }
        let tags = if adaptive { &raw[..rows] } else { &[] };
        let payload = if adaptive { &raw[rows..] } else { &raw[..] };
        let shuffled = mode == "shuffle" || mode == "delta-shuffle";
        let planar = mode == "channel";
        let mut stripe_samples = vec![0u16; count];
        for pixel in 0..pixels {
            for c in 0..channels {
                let index = pixel * channels + c;
                let mut value = 0u16;
                for byte in 0..bytes_per_sample {
                    let pos = if shuffled {
                        (c * bytes_per_sample + byte) * pixels + pixel
                    } else if planar {
                        (c * pixels + pixel) * bytes_per_sample + byte
                    } else {
                        index * bytes_per_sample + byte
                    };
                    value |= u16::from(payload[pos]) << (byte * 8);
                }
                stripe_samples[index] = value;
            }
        }
        let horizontal = mode == "delta-shuffle" || mode.ends_with("horizontal");
        let vertical = mode.ends_with("vertical");
        for y in 0..rows {
            let tag = if adaptive {
                tags[y]
            } else if horizontal {
                1
            } else if vertical {
                2
            } else {
                0
            };
            if tag > 2 {
                return Err("Invalid OG14 prediction tag".into());
            }
            for x in 0..width {
                for c in 0..channels {
                    let i = (y * width + x) * channels + c;
                    let previous = match tag {
                        1 if x > 0 => stripe_samples[i - channels],
                        2 if y > 0 => stripe_samples[i - width * channels],
                        _ => 0,
                    };
                    stripe_samples[i] = stripe_samples[i].wrapping_add(previous) & mask;
                }
            }
        }
        if mode.starts_with("rgb-") {
            for p in stripe_samples.chunks_exact_mut(channels) {
                p[0] = p[0].wrapping_add(p[1]) & mask;
                p[2] = p[2].wrapping_add(p[1]) & mask;
            }
        }
        samples.extend(stripe_samples);
        offset = end;
    }
    if offset != bytes.len() {
        return Err("Unexpected data after OG14 stripes".into());
    }
    Ok(ImageData {
        name: String::new(),
        width,
        height,
        channels,
        bits,
        samples,
        file_bytes: 0,
        format: "OG14 research".into(),
        codec: Some(header.mode),
        stripe_height: Some(header.block),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(Deserialize)]
    struct Fixture {
        bits: u8,
        channels: usize,
        mode: String,
        block: usize,
        hex: String,
    }

    #[test]
    fn python_reference_round_trips() {
        let cases: Vec<Fixture> =
            serde_json::from_str(include_str!("../tests/og14-fixtures.json")).unwrap();
        assert!(!cases.is_empty());
        for case in cases {
            let bytes: Vec<u8> = case
                .hex
                .as_bytes()
                .chunks_exact(2)
                .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).unwrap(), 16).unwrap())
                .collect();
            let image = decode_og14(&bytes).unwrap();
            assert_eq!(
                (image.width, image.height, image.channels, image.bits),
                (7, 5, case.channels, case.bits)
            );
            let mask = if case.bits == 8 { 255 } else { 65535 };
            for (index, sample) in image.samples.iter().enumerate() {
                let expected = ((index * 997 + (index % 7) * 73 + 211) & mask) as u16;
                assert_eq!(
                    *sample, expected,
                    "{} / {} / {} / {}",
                    case.mode, case.block, case.bits, index
                );
            }
        }
    }

    #[test]
    fn rejects_truncated_headers_and_invalid_shapes() {
        assert!(decode_og14(b"OG14").is_err());
        assert!(decode_og14(b"OG14\xff\xff\xff\xff").is_err());
        assert!(validate_shape(usize::MAX, 2, 4).is_err());
        assert!(validate_shape(1, 1, 0).is_err());
    }
}
