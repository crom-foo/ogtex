#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

mod image_data;

use image_data::{load_image, ImageData};
use serde::Serialize;
use std::{fs, path::Path, sync::Mutex};
use tauri::State;

#[derive(Default)]
struct ViewerState(Mutex<Option<ImageData>>);

#[tauri::command]
fn open_repository() -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        std::process::Command::new("rundll32.exe")
            .args([
                "url.dll,FileProtocolHandler",
                "https://github.com/crom-foo/ogtex",
            ])
            .creation_flags(0x08000000)
            .spawn()
            .map_err(|e| format!("Could not open the GitHub repository: {e}"))?;
        Ok(())
    }
    #[cfg(not(target_os = "windows"))]
    {
        Err("Opening the repository is supported on Windows only".into())
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct ImageInfo {
    name: String,
    width: usize,
    height: usize,
    channels: usize,
    bits: u8,
    bytes: u64,
    format: String,
    codec: Option<String>,
    stripe_height: Option<usize>,
    preview: String,
}

#[tauri::command]
fn open_image(path: String, state: State<'_, ViewerState>) -> Result<ImageInfo, String> {
    let image = load_image(&path)?;
    let info = ImageInfo {
        name: image.name.clone(),
        width: image.width,
        height: image.height,
        channels: image.channels,
        bits: image.bits,
        bytes: image.file_bytes,
        format: image.format.clone(),
        codec: image.codec.clone(),
        stripe_height: image.stripe_height,
        preview: image.preview(),
    };
    *state.0.lock().map_err(|_| "Viewer state is unavailable")? = Some(image);
    Ok(info)
}

#[derive(Serialize)]
struct FolderImage {
    name: String,
    path: String,
}

#[tauri::command]
fn list_folder_images(path: String) -> Result<Vec<FolderImage>, String> {
    let folder = Path::new(&path)
        .parent()
        .ok_or("Image has no parent folder")?;
    let entries = fs::read_dir(folder).map_err(|e| format!("Cannot read folder: {e}"))?;
    let mut images = Vec::new();
    for entry in entries.flatten() {
        let path = entry.path();
        let supported = path
            .extension()
            .and_then(|s| s.to_str())
            .is_some_and(|ext| {
                matches!(
                    ext.to_ascii_lowercase().as_str(),
                    "og14" | "ogtex" | "png" | "jpg" | "jpeg" | "webp" | "gif" | "bmp"
                )
            });
        if supported && path.is_file() {
            if let Some(name) = path.file_name().and_then(|s| s.to_str()) {
                images.push(FolderImage {
                    name: name.to_owned(),
                    path: path.to_string_lossy().into_owned(),
                });
            }
        }
    }
    Ok(images)
}

#[tauri::command]
fn sample_pixel(x: usize, y: usize, state: State<'_, ViewerState>) -> Result<Vec<u16>, String> {
    let guard = state.0.lock().map_err(|_| "Viewer state is unavailable")?;
    let image = guard.as_ref().ok_or("Open an image first")?;
    if x >= image.width || y >= image.height {
        return Err("Pixel is outside the image".into());
    }
    let start = (y * image.width + x) * image.channels;
    Ok(image.samples[start..start + image.channels].to_vec())
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct Comparison {
    equal: bool,
    message: String,
}

#[tauri::command]
fn compare_image(path: String, state: State<'_, ViewerState>) -> Result<Comparison, String> {
    let other = load_image(&path)?;
    let guard = state.0.lock().map_err(|_| "Viewer state is unavailable")?;
    let current = guard.as_ref().ok_or("Open an image first")?;
    if (
        current.width,
        current.height,
        current.channels,
        current.bits,
    ) != (other.width, other.height, other.channels, other.bits)
    {
        return Ok(Comparison { equal: false, message: format!(
            "Image layouts differ. Current {}×{}, {} channels, {} bit. Compared {}×{}, {} channels, {} bit.",
            current.width, current.height, current.channels, current.bits,
            other.width, other.height, other.channels, other.bits) });
    }
    let mut count = 0usize;
    let mut first = None;
    for (index, (a, b)) in current.samples.iter().zip(&other.samples).enumerate() {
        if a != b {
            count += 1;
            if first.is_none() {
                first = Some((index, *a, *b));
            }
        }
    }
    let message = if let Some((index, a, b)) = first {
        let pixel = index / current.channels;
        format!(
            "{count} sample values differ. First difference at ({}, {}), channel {}: {a} vs {b}.",
            pixel % current.width,
            pixel / current.width,
            index % current.channels
        )
    } else {
        format!("All {} sample values match exactly.", current.samples.len())
    };
    Ok(Comparison {
        equal: count == 0,
        message,
    })
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(ViewerState::default())
        .invoke_handler(tauri::generate_handler![
            open_repository,
            open_image,
            list_folder_images,
            sample_pixel,
            compare_image
        ])
        .run(tauri::generate_context!())
        .expect("error running OGTEX Viewer");
}
