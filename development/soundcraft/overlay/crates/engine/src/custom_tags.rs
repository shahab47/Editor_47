//! Audio export metadata tagging (ID3v2.3, FLAC VorbisComment/PICTURE, WAV LIST-INFO/id3,
//! AIFF IFF/ID3) and MP3 bitrate parameter helpers for Bounce Mix.

use craft_audio::{EncodeFormat, EncodeOptions, RateControl};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::path::Path;

pub const MP3_BITRATES_KBPS: &[u32] = &[128, 192, 256, 320];
pub const DEFAULT_MP3_BITRATE_KBPS: u32 = 320;

/// Metadata tags + optional album/podcast artwork attached to bounced audio files.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct ExportTags {
    pub title: String,
    pub artist: String,
    pub album: String,
    pub year: String,
    pub track: String,
    pub genre: String,
    pub comment: String,
    pub cover_path: Option<String>,
    pub cover_mime: Option<String>,
    pub cover_b64: Option<String>,
}

impl ExportTags {
    pub fn is_empty(&self) -> bool {
        self.title.trim().is_empty()
            && self.artist.trim().is_empty()
            && self.album.trim().is_empty()
            && self.year.trim().is_empty()
            && self.track.trim().is_empty()
            && self.genre.trim().is_empty()
            && self.comment.trim().is_empty()
            && self.cover_b64.as_ref().is_none_or(|b| b.is_empty())
            && self.cover_path.as_ref().is_none_or(|p| p.trim().is_empty())
    }

    pub fn from_json(v: &Value) -> Option<Self> {
        let tags: Self = serde_json::from_value(v.clone()).ok()?;
        if tags.is_empty() { None } else { Some(tags) }
    }

    /// Resolves embedded artwork as `(mime_type, raw_bytes)`, reading from `cover_b64` first or
    /// `cover_path` on disk as fallback.
    pub fn resolve_cover(&self) -> Option<(String, Vec<u8>)> {
        if let Some(b64) = &self.cover_b64
            && !b64.is_empty()
            && let Some(bytes) = base64_decode(b64)
            && !bytes.is_empty()
        {
            let mime = self
                .cover_mime
                .clone()
                .filter(|m| !m.is_empty())
                .unwrap_or_else(|| detect_image_mime(&bytes, self.cover_path.as_deref()));
            return Some((mime, bytes));
        }
        if let Some(path) = &self.cover_path
            && !path.trim().is_empty()
            && let Ok(bytes) = crate::io::read_file(std::path::Path::new(path.trim()))
            && !bytes.is_empty()
        {
            let mime = self
                .cover_mime
                .clone()
                .filter(|m| !m.is_empty())
                .unwrap_or_else(|| detect_image_mime(&bytes, Some(path)));
            return Some((mime, bytes));
        }
        None
    }
}

/// Applies MP3 bitrate options and extracts optional `ExportTags` from `file.bounce_mix` params.
pub fn apply_bounce_params(format: EncodeFormat, opts: &mut EncodeOptions, p: &Value) -> Option<ExportTags> {
    if format == EncodeFormat::Mp3 {
        let kbps = p
            .get("bitrate")
            .and_then(|v| {
                v.as_u64()
                    .or_else(|| v.as_str().and_then(|s| s.trim().parse::<u64>().ok()))
            })
            .map_or(DEFAULT_MP3_BITRATE_KBPS, |n| {
                if n > 1000 { (n / 1000) as u32 } else { n as u32 }
            })
            .clamp(32, 320);
        opts.rate_control = Some(RateControl::Bitrate(kbps.saturating_mul(1000)));
    }
    p.get("tags").and_then(ExportTags::from_json)
}

pub fn decode_cover_bytes(bytes: &[u8], path: Option<&str>) -> (String, String) {
    let mime = detect_image_mime(bytes, path);
    let b64 = base64_encode(bytes);
    (mime, b64)
}

pub fn detect_image_mime(bytes: &[u8], path: Option<&str>) -> String {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        return "image/png".into();
    }
    if bytes.starts_with(&[0xFF, 0xD8, 0xFF]) {
        return "image/jpeg".into();
    }
    if bytes.starts_with(b"GIF87a") || bytes.starts_with(b"GIF89a") {
        return "image/gif".into();
    }
    if bytes.len() >= 12 && &bytes[..4] == b"RIFF" && &bytes[8..12] == b"WEBP" {
        return "image/webp".into();
    }
    if bytes.starts_with(b"BM") {
        return "image/bmp".into();
    }
    if bytes.starts_with(b"II*\0") || bytes.starts_with(b"MM\0*") {
        return "image/tiff".into();
    }
    if bytes.starts_with(&[0, 0, 1, 0]) {
        return "image/x-icon".into();
    }
    match path
        .and_then(|p| Path::new(p).extension().and_then(std::ffi::OsStr::to_str))
        .map(|s| s.to_ascii_lowercase())
        .as_deref()
    {
        Some("jpg" | "jpeg") => "image/jpeg".into(),
        Some("webp") => "image/webp".into(),
        Some("gif") => "image/gif".into(),
        Some("bmp") => "image/bmp".into(),
        Some("tif" | "tiff") => "image/tiff".into(),
        Some("ico") => "image/x-icon".into(),
        _ => "image/png".into(),
    }
}

/// Sniffs `(width, height, bits_per_pixel)` for PNG / JPEG / GIF / BMP / WebP headers for FLAC PICTURE.
pub fn sniff_image_dimensions(bytes: &[u8]) -> (u32, u32, u32) {
    // PNG IHDR
    if bytes.len() >= 24 && bytes.starts_with(b"\x89PNG\r\n\x1a\n") && &bytes[12..16] == b"IHDR" {
        let w = u32::from_be_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]);
        let h = u32::from_be_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]);
        return (w, h, 32);
    }
    // GIF
    if bytes.len() >= 10 && (bytes.starts_with(b"GIF87a") || bytes.starts_with(b"GIF89a")) {
        let w = u32::from(u16::from_le_bytes([bytes[6], bytes[7]]));
        let h = u32::from(u16::from_le_bytes([bytes[8], bytes[9]]));
        return (w, h, 8);
    }
    // BMP
    if bytes.len() >= 26 && bytes.starts_with(b"BM") {
        let w = i32::from_le_bytes([bytes[18], bytes[19], bytes[20], bytes[21]]).unsigned_abs();
        let h = i32::from_le_bytes([bytes[22], bytes[23], bytes[24], bytes[25]]).unsigned_abs();
        return (w, h, 24);
    }
    // JPEG SOF0/SOF2
    if bytes.len() >= 4 && bytes.starts_with(&[0xFF, 0xD8]) {
        let mut i = 2usize;
        while i + 4 < bytes.len() {
            if bytes[i] != 0xFF {
                i += 1;
                continue;
            }
            while i < bytes.len() && bytes[i] == 0xFF {
                i += 1;
            }
            if i >= bytes.len() {
                break;
            }
            let marker = bytes[i];
            i += 1;
            if matches!(marker, 0xD8 | 0xD9 | 0x01) || (0xD0..=0xD7).contains(&marker) {
                continue;
            }
            if i + 2 > bytes.len() {
                break;
            }
            let seg_len = usize::from(u16::from_be_bytes([bytes[i], bytes[i + 1]]));
            if matches!(marker, 0xC0..=0xC3 | 0xC5..=0xC7 | 0xC9..=0xCB | 0xCD..=0xCF) && i + 7 < bytes.len() {
                let h = u32::from(u16::from_be_bytes([bytes[i + 3], bytes[i + 4]]));
                let w = u32::from(u16::from_be_bytes([bytes[i + 5], bytes[i + 6]]));
                return (w, h, 24);
            }
            if seg_len < 2 {
                break;
            }
            i = i.saturating_add(seg_len);
        }
    }
    (0, 0, 24)
}

fn encode_utf16le_bom_z(s: &str) -> Vec<u8> {
    let mut out = Vec::with_capacity(2 + s.len() * 2 + 2);
    out.extend_from_slice(&[0xFF, 0xFE]);
    for u in s.encode_utf16() {
        out.extend_from_slice(&u.to_le_bytes());
    }
    out.extend_from_slice(&[0x00, 0x00]);
    out
}

fn id3_text_frame(id: &[u8; 4], value: &str) -> Vec<u8> {
    let v = value.trim();
    if v.is_empty() {
        return Vec::new();
    }
    let mut body = Vec::with_capacity(1 + 2 + v.len() * 2 + 2);
    body.push(0x01); // UTF-16 with BOM
    body.extend_from_slice(&encode_utf16le_bom_z(v));
    let mut frame = Vec::with_capacity(10 + body.len());
    frame.extend_from_slice(id);
    frame.extend_from_slice(&(body.len() as u32).to_be_bytes());
    frame.extend_from_slice(&[0x00, 0x00]);
    frame.extend_from_slice(&body);
    frame
}

fn id3_comm_frame(value: &str) -> Vec<u8> {
    let v = value.trim();
    if v.is_empty() {
        return Vec::new();
    }
    let mut body = Vec::new();
    body.push(0x01); // UTF-16 with BOM
    body.extend_from_slice(b"eng");
    body.extend_from_slice(&[0xFF, 0xFE, 0x00, 0x00]); // Empty short description + UTF-16 null
    body.extend_from_slice(&encode_utf16le_bom_z(v));
    let mut frame = Vec::with_capacity(10 + body.len());
    frame.extend_from_slice(b"COMM");
    frame.extend_from_slice(&(body.len() as u32).to_be_bytes());
    frame.extend_from_slice(&[0x00, 0x00]);
    frame.extend_from_slice(&body);
    frame
}

fn id3_apic_frame(mime: &str, img: &[u8]) -> Vec<u8> {
    if img.is_empty() {
        return Vec::new();
    }
    let mut body = Vec::with_capacity(mime.len() + 4 + img.len());
    body.push(0x00); // ISO-8859-1 MIME string
    body.extend_from_slice(mime.as_bytes());
    body.push(0x00); // null-terminated MIME
    body.push(0x03); // Cover (front)
    body.push(0x00); // Empty description null-terminated
    body.extend_from_slice(img);
    let mut frame = Vec::with_capacity(10 + body.len());
    frame.extend_from_slice(b"APIC");
    frame.extend_from_slice(&(body.len() as u32).to_be_bytes());
    frame.extend_from_slice(&[0x00, 0x00]);
    frame.extend_from_slice(&body);
    frame
}

fn synchsafe(n: u32) -> [u8; 4] {
    [
        ((n >> 21) & 0x7F) as u8,
        ((n >> 14) & 0x7F) as u8,
        ((n >> 7) & 0x7F) as u8,
        (n & 0x7F) as u8,
    ]
}

/// Builds a complete ID3v2.3 tag block with UTF-16LE Unicode text frames and optional Cover Front `APIC`.
pub fn build_id3v23(tags: &ExportTags) -> Option<Vec<u8>> {
    if tags.is_empty() {
        return None;
    }
    let mut payload = Vec::new();
    payload.extend_from_slice(&id3_text_frame(b"TIT2", &tags.title));
    payload.extend_from_slice(&id3_text_frame(b"TPE1", &tags.artist));
    payload.extend_from_slice(&id3_text_frame(b"TALB", &tags.album));
    payload.extend_from_slice(&id3_text_frame(b"TYER", &tags.year));
    payload.extend_from_slice(&id3_text_frame(b"TRCK", &tags.track));
    payload.extend_from_slice(&id3_text_frame(b"TCON", &tags.genre));
    payload.extend_from_slice(&id3_comm_frame(&tags.comment));
    if let Some((mime, bytes)) = tags.resolve_cover() {
        payload.extend_from_slice(&id3_apic_frame(&mime, &bytes));
    }
    if payload.is_empty() {
        return None;
    }
    let mut out = Vec::with_capacity(10 + payload.len());
    out.extend_from_slice(b"ID3");
    out.extend_from_slice(&[0x03, 0x00, 0x00]); // ID3v2.3.0
    out.extend_from_slice(&synchsafe(payload.len() as u32));
    out.extend_from_slice(&payload);
    Some(out)
}

pub(crate) fn append_iff_chunk(out: &mut Vec<u8>, fourcc: &[u8; 4], data: &[u8]) {
    if data.is_empty() {
        return;
    }
    out.extend_from_slice(fourcc);
    out.extend_from_slice(&(data.len() as u32).to_le_bytes());
    out.extend_from_slice(data);
    if data.len() % 2 == 1 {
        out.push(0);
    }
}

pub(crate) fn build_wav_list_info(tags: &ExportTags) -> Option<Vec<u8>> {
    let mut info = Vec::new();
    for (fourcc, val) in [
        (b"INAM", &tags.title),
        (b"IART", &tags.artist),
        (b"IPRD", &tags.album),
        (b"ICRD", &tags.year),
        (b"ITRK", &tags.track),
        (b"IGNR", &tags.genre),
        (b"ICMT", &tags.comment),
    ] {
        let v = val.trim();
        if !v.is_empty() {
            let mut z = v.as_bytes().to_vec();
            z.push(0);
            append_iff_chunk(&mut info, fourcc, &z);
        }
    }
    if info.is_empty() {
        return None;
    }
    let mut list_body = Vec::with_capacity(4 + info.len());
    list_body.extend_from_slice(b"INFO");
    list_body.extend_from_slice(&info);
    let mut chunk = Vec::with_capacity(8 + list_body.len());
    append_iff_chunk(&mut chunk, b"LIST", &list_body);
    Some(chunk)
}

fn build_vorbis_comment_block(tags: &ExportTags) -> Vec<u8> {
    let mut fields: Vec<(&str, &str)> = Vec::new();
    for (k, v) in [
        ("TITLE", tags.title.trim()),
        ("ARTIST", tags.artist.trim()),
        ("ALBUM", tags.album.trim()),
        ("DATE", tags.year.trim()),
        ("TRACKNUMBER", tags.track.trim()),
        ("GENRE", tags.genre.trim()),
        ("COMMENT", tags.comment.trim()),
    ] {
        if !v.is_empty() {
            fields.push((k, v));
        }
    }
    let vendor = b"SoundCraft 47";
    let mut body = Vec::new();
    body.extend_from_slice(&(vendor.len() as u32).to_le_bytes());
    body.extend_from_slice(vendor);
    body.extend_from_slice(&(fields.len() as u32).to_le_bytes());
    for (k, v) in fields {
        let s = format!("{k}={v}");
        body.extend_from_slice(&(s.len() as u32).to_le_bytes());
        body.extend_from_slice(s.as_bytes());
    }
    body
}

fn build_flac_picture_block(mime: &str, bytes: &[u8]) -> Vec<u8> {
    let (w, h, bpp) = sniff_image_dimensions(bytes);
    let mut body = Vec::with_capacity(32 + mime.len() + bytes.len());
    body.extend_from_slice(&3u32.to_be_bytes()); // Cover (front)
    body.extend_from_slice(&(mime.len() as u32).to_be_bytes());
    body.extend_from_slice(mime.as_bytes());
    body.extend_from_slice(&0u32.to_be_bytes()); // Empty description
    body.extend_from_slice(&w.to_be_bytes());
    body.extend_from_slice(&h.to_be_bytes());
    body.extend_from_slice(&bpp.to_be_bytes());
    body.extend_from_slice(&0u32.to_be_bytes()); // Non-indexed colors
    body.extend_from_slice(&(bytes.len() as u32).to_be_bytes());
    body.extend_from_slice(bytes);
    body
}

fn push_flac_block(out: &mut Vec<u8>, kind: u8, last: bool, body: &[u8]) {
    let len = body.len().min(0xFF_FFFF);
    let len_be = (len as u32).to_be_bytes();
    out.push((if last { 0x80 } else { 0x00 }) | (kind & 0x7F));
    out.extend_from_slice(&len_be[1..4]);
    out.extend_from_slice(&body[..len]);
}

/// Writes metadata & artwork directly into an already-encoded audio buffer (`MP3`, `FLAC`, `WAV`, `AIFF`).
pub fn inject_tags_into_bytes(bytes: Vec<u8>, tags: &ExportTags) -> Vec<u8> {
    if tags.is_empty() {
        return bytes;
    }
    if bytes.starts_with(b"fLaC") {
        return inject_flac_bytes(bytes, tags);
    }
    if bytes.len() >= 12 && (&bytes[..4] == b"RIFF" || &bytes[..4] == b"RF64") && &bytes[8..12] == b"WAVE" {
        return inject_wav_bytes(bytes, tags);
    }
    if bytes.len() >= 12 && &bytes[..4] == b"FORM" && (&bytes[8..12] == b"AIFF" || &bytes[8..12] == b"AIFC") {
        return inject_aiff_bytes(bytes, tags);
    }
    // MP3 raw MPEG frames (or strip existing ID3 if present)
    if let Some(id3) = build_id3v23(tags) {
        let mut out = Vec::with_capacity(id3.len() + bytes.len());
        out.extend_from_slice(&id3);
        out.extend_from_slice(&bytes);
        return out;
    }
    bytes
}

pub(crate) fn inject_flac_bytes(bytes: Vec<u8>, tags: &ExportTags) -> Vec<u8> {
    if !bytes.starts_with(b"fLaC") || bytes.len() < 8 {
        return bytes;
    }
    let mut pos = 4usize;
    let mut kept: Vec<(u8, Vec<u8>)> = Vec::new();
    while pos + 4 <= bytes.len() {
        let hdr = bytes[pos];
        let is_last = (hdr & 0x80) != 0;
        let kind = hdr & 0x7F;
        let len = usize::from(bytes[pos + 1]) << 16 | usize::from(bytes[pos + 2]) << 8 | usize::from(bytes[pos + 3]);
        pos += 4;
        if pos + len > bytes.len() {
            return bytes;
        }
        let body = &bytes[pos..pos + len];
        pos += len;
        if !matches!(kind, 1 | 4 | 6) {
            kept.push((kind, body.to_vec()));
        }
        if is_last {
            break;
        }
    }
    let mut extra: Vec<(u8, Vec<u8>)> = Vec::new();
    let vc = build_vorbis_comment_block(tags);
    if !vc.is_empty() {
        extra.push((4, vc));
    }
    if let Some((mime, img)) = tags.resolve_cover() {
        extra.push((6, build_flac_picture_block(&mime, &img)));
    }
    if extra.is_empty() {
        return bytes;
    }
    kept.extend(extra);
    let mut out = Vec::with_capacity(bytes.len() + 4096);
    out.extend_from_slice(b"fLaC");
    let total = kept.len();
    for (idx, (kind, body)) in kept.into_iter().enumerate() {
        push_flac_block(&mut out, kind, idx + 1 == total, &body);
    }
    out.extend_from_slice(&bytes[pos..]);
    out
}

fn inject_wav_bytes(mut bytes: Vec<u8>, tags: &ExportTags) -> Vec<u8> {
    let mut appended = Vec::new();
    if let Some(list) = build_wav_list_info(tags) {
        appended.extend_from_slice(&list);
    }
    if let Some(id3) = build_id3v23(tags) {
        append_iff_chunk(&mut appended, b"id3 ", &id3);
    }
    if appended.is_empty() {
        return bytes;
    }
    bytes.extend_from_slice(&appended);
    if &bytes[..4] == b"RIFF" && bytes.len() >= 8 {
        let new_len = (bytes.len() - 8) as u32;
        bytes[4..8].copy_from_slice(&new_len.to_le_bytes());
    }
    bytes
}

pub(crate) fn inject_aiff_bytes(mut bytes: Vec<u8>, tags: &ExportTags) -> Vec<u8> {
    let mut appended = Vec::new();
    let push_be_chunk = |dst: &mut Vec<u8>, fourcc: &[u8; 4], data: &[u8]| {
        if data.is_empty() {
            return;
        }
        dst.extend_from_slice(fourcc);
        dst.extend_from_slice(&(data.len() as u32).to_be_bytes());
        dst.extend_from_slice(data);
        if data.len() % 2 == 1 {
            dst.push(0);
        }
    };
    if !tags.title.trim().is_empty() {
        push_be_chunk(&mut appended, b"NAME", tags.title.trim().as_bytes());
    }
    if !tags.artist.trim().is_empty() {
        push_be_chunk(&mut appended, b"AUTH", tags.artist.trim().as_bytes());
    }
    if !tags.comment.trim().is_empty() {
        push_be_chunk(&mut appended, b"ANNO", tags.comment.trim().as_bytes());
    }
    if let Some(id3) = build_id3v23(tags) {
        push_be_chunk(&mut appended, b"ID3 ", &id3);
    }
    if appended.is_empty() {
        return bytes;
    }
    bytes.extend_from_slice(&appended);
    if &bytes[..4] == b"FORM" && bytes.len() >= 8 {
        let new_len = (bytes.len() - 8) as u32;
        bytes[4..8].copy_from_slice(&new_len.to_be_bytes());
    }
    bytes
}

pub fn base64_encode(data: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for chunk in data.chunks(3) {
        let b0 = chunk[0];
        let b1 = chunk.get(1).copied().unwrap_or(0);
        let b2 = chunk.get(2).copied().unwrap_or(0);
        let n = (u32::from(b0) << 16) | (u32::from(b1) << 8) | u32::from(b2);
        out.push(TABLE[((n >> 18) & 63) as usize] as char);
        out.push(TABLE[((n >> 12) & 63) as usize] as char);
        out.push(if chunk.len() > 1 { TABLE[((n >> 6) & 63) as usize] as char } else { '=' });
        out.push(if chunk.len() > 2 { TABLE[(n & 63) as usize] as char } else { '=' });
    }
    out
}

pub fn base64_decode(s: &str) -> Option<Vec<u8>> {
    let mut out = Vec::with_capacity(s.len() * 3 / 4);
    let mut buf = 0u32;
    let mut bits = 0u8;
    for b in s.bytes() {
        if b.is_ascii_whitespace() {
            continue;
        }
        if b == b'=' {
            break;
        }
        let val = match b {
            b'A'..=b'Z' => b - b'A',
            b'a'..=b'z' => b - b'a' + 26,
            b'0'..=b'9' => b - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            _ => return None,
        };
        buf = (buf << 6) | u32::from(val);
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push(((buf >> bits) & 0xFF) as u8);
        }
    }
    Some(out)
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;
    use crate::edit as ops;
    use crate::io::{Bounce, add_source};
    use soundcraft_model::{ChannelFormat, Clip, Session, TrackKind};
    use soundcraft_time::Range;

    const PNG_1X1: &[u8] = &[
        0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44, 0x52, 0x00, 0x00,
        0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4, 0x89, 0x00, 0x00, 0x00,
        0x0A, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9C, 0x63, 0x00, 0x01, 0x00, 0x00, 0x05, 0x00, 0x01, 0x0D, 0x0A, 0x2D,
        0xB4, 0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE, 0x42, 0x60, 0x82,
    ];

    fn sample_tags() -> ExportTags {
        ExportTags {
            title: "سپنج اپیزود ۴۷".into(),
            artist: "Sepanj Host".into(),
            album: "Sepanj Podcast".into(),
            year: "2026".into(),
            track: "47".into(),
            genre: "Podcast".into(),
            comment: "Mastered with SoundCraft 47".into(),
            cover_path: Some("cover.png".into()),
            cover_mime: Some("image/png".into()),
            cover_b64: Some(base64_encode(PNG_1X1)),
        }
    }

    #[test]
    fn mp3_bounce_tags_and_audio_quality_decode_cleanly() {
        let mut s = Session::default();
        let sr = s.sample_rate.hz(); // 48000 Hz
        let frames = (sr as usize) * 2; // 2 seconds stereo sine test tone at 1 kHz
        let sine: Vec<f32> = (0..frames)
            .map(|i| 0.5 * (2.0 * std::f32::consts::PI * 1000.0 * i as f32 / sr as f32).sin())
            .collect();
        let buf = craft_audio::AudioBuffer { sample_rate: sr, channels: vec![sine.clone(), sine] };
        let src = add_source(&mut s, "tone", buf, None, soundcraft_model::FileFormat::Wav);
        let tr = s.add_track(TrackKind::Audio, ChannelFormat::Stereo, Some("MasterTone"));
        let cid = s.new_clip_id();
        ops::place_clip(&mut s, tr, Clip::audio(cid, "Tone", src, 0, 0, frames as i64));

        let out_path = std::env::temp_dir().join(format!("soundcraft47_mp3_test_{}.mp3", std::process::id()));
        let _ = std::fs::remove_file(&out_path);
        let mut opts = EncodeOptions::new(EncodeFormat::Mp3);
        let tags = apply_bounce_params(
            EncodeFormat::Mp3,
            &mut opts,
            &serde_json::json!({"bitrate": 320, "tags": sample_tags()}),
        )
        .unwrap();
        let mut bounce = Bounce::new(
            std::sync::Arc::new(s),
            &out_path,
            Range::new(0, frames as i64),
            &opts,
            None,
            false,
            false,
        )
        .unwrap();
        bounce.set_tags(Some(tags));
        let done = bounce.run().unwrap();
        assert!(done.bytes > 10_000, "MP3 size too small: {}", done.bytes);
        assert_eq!(done.clipped_samples, 0, "0.5 amplitude 1 kHz tone must not clip");
        assert_eq!(done.nan_samples, 0);

        let raw = std::fs::read(&out_path).unwrap();
        assert!(raw.starts_with(b"ID3\x03\x00"), "missing ID3v2.3 header");
        assert!(raw.windows(4).any(|w| w == b"TIT2"), "missing TIT2 title");
        assert!(raw.windows(4).any(|w| w == b"APIC"), "missing APIC cover frame");
        assert!(raw.windows(PNG_1X1.len()).any(|w| w == PNG_1X1), "embedded cover PNG bytes missing");

        // Decode finished MP3 back through craft_audio and verify SNR quality & energy!
        let (_, decoded) = craft_audio::decode(&raw, Some("mp3")).unwrap();
        assert_eq!(decoded.sample_rate, sr);
        assert_eq!(decoded.channels.len(), 2);
        // Check steady-state 1 kHz tone quality in middle 1.0 second
        let mid_start = (sr as usize) / 2;
        let mid_end = mid_start + (sr as usize);
        let slice = &decoded.channels[0][mid_start..mid_end];
        let rms = (slice.iter().map(|x| x * x).sum::<f32>() / slice.len() as f32).sqrt();
        // Compare RMS against input amplitude 0.5 * sqrt(0.5) = 0.35355
        let expected_rms = 0.5 * std::f32::consts::FRAC_1_SQRT_2;
        assert!((rms - expected_rms).abs() < 0.03, "320 kbps MP3 RMS {rms} drifted too far from {expected_rms}");

        // Estimate SNR after phase-aligning 1 kHz sine in middle
        let mut best_lag = 0usize;
        let mut best_corr = f64::MIN;
        for lag in 0..96usize {
            let mut c = 0.0f64;
            for n in 0..480usize {
                let s0 = 0.5 * (2.0 * std::f64::consts::PI * 1000.0 * (mid_start + n) as f64 / sr as f64).sin();
                c += s0 * f64::from(slice[n + lag]);
            }
            if c > best_corr {
                best_corr = c;
                best_lag = lag;
            }
        }
        let mut sig_p = 0.0f64;
        let mut err_p = 0.0f64;
        for n in 0..24_000usize {
            let ref_s = 0.5 * (2.0 * std::f64::consts::PI * 1000.0 * (mid_start + n) as f64 / sr as f64).sin();
            let diff = ref_s - f64::from(slice[n + best_lag]);
            sig_p += ref_s * ref_s;
            err_p += diff * diff;
        }
        let snr_db = 10.0 * (sig_p / err_p.max(1e-12)).log10();
        eprintln!("MP3 320 kbps 1kHz test: size={} bytes, RMS={rms:.5} (expected {expected_rms:.5}), SNR={snr_db:.2} dB", done.bytes);
        assert!(snr_db > 30.0, "320 kbps MP3 SNR too low: {snr_db:.2} dB");

        let _ = std::fs::remove_file(&out_path);
    }

    #[test]
    fn flac_wav_and_aiff_tag_injection_keeps_audio_decodable() {
        let tags = sample_tags();
        let dir = std::env::temp_dir();
        for (ext, fmt) in [("flac", EncodeFormat::Flac), ("wav", EncodeFormat::Wav), ("aif", EncodeFormat::Aiff)] {
            let p = dir.join(format!("soundcraft47_tag_test_{}_{}.{}", std::process::id(), ext, ext));
            let _ = std::fs::remove_file(&p);
            let buf = craft_audio::AudioBuffer {
                sample_rate: 48_000,
                channels: vec![vec![0.25; 4800], vec![-0.25; 4800]],
            };
            let opts = EncodeOptions::new(fmt).with_bit_depth(craft_audio::BitDepth::Int16);
            let bytes = craft_audio::encode(&buf, &opts).unwrap();
            std::fs::write(&p, &bytes).unwrap();
            crate::io::inject_tags_into_part(&p, &tags).unwrap();
            let raw = std::fs::read(&p).unwrap();
            assert!(raw.windows(PNG_1X1.len()).any(|w| w == PNG_1X1), "{ext}: missing cover artwork");
            let (_, dec) = craft_audio::decode(&raw, Some(ext)).unwrap();
            assert_eq!(dec.frames(), 4800, "{ext}: decoded frame count mismatch after tagging");
            let _ = std::fs::remove_file(&p);
        }
    }

    #[test]
    fn base64_and_image_sniff_round_trip() {
        let b64 = base64_encode(PNG_1X1);
        assert_eq!(base64_decode(&b64).as_deref(), Some(PNG_1X1));
        assert_eq!(detect_image_mime(PNG_1X1, None), "image/png");
        assert_eq!(sniff_image_dimensions(PNG_1X1), (1, 1, 32));
    }
}
