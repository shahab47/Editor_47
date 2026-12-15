//! HTML-MEDIA-1.0 timeline/layer footage source for EffectCraft 47.
//!
//! Imports `.html` / `.htm` files as either:
//! - Time-based Video (`FootageKind::Video`) when temporal metadata, animations, video/audio,
//!   `<canvas>`, or Craft timeline hooks are present; OR
//! - Static Still Image (`FootageKind::Still`) when static layout/poster markup is detected.
//!
//! Audio declared via `<meta name="craft:audio" ...>` or `<audio>` / `<video>` / `<source>` tags
//! is decoded through EffectCraft's audio pipeline (`crate::stream::open_bytes`) and streamed in
//! sample-accurate sync with timeline time `t`.

use std::collections::{HashMap, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::{Arc, LazyLock, Mutex};

use effectcraft_project::{AlphaMode, Footage, FootageKind};
use effectcraft_time::{FrameRate, Tick};
use filmcraft_frame::AudioBuffer;
use filmcraft_media::{AudioStreamInfo, MediaError as FcMediaError, MediaInfo, MediaKind, MediaSource as FcMediaSource};
use image::{DynamicImage, RgbaImage};

use crate::Result;

pub const HTML_EXTENSIONS: &[&str] = &["html", "htm"];
pub const CODEC_NAME: &str = "HTML-MEDIA-1.0";
const DEFAULT_VIDEO_SECS: f64 = 10.0;
const MAX_VIDEO_SECS: f64 = 86_400.0;
const MIN_VIDEO_SECS: f64 = 0.1;
const MAX_CACHED_FRAMES: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum HtmlKind {
    Still,
    Video,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum AudioDirective {
    Auto,
    None,
    Explicit(String),
}

#[derive(Clone, Debug, PartialEq)]
pub struct AudioRef {
    pub src: String,
    pub start_secs: f64,
}

#[derive(Clone, Debug)]
pub struct HtmlMediaSpec {
    pub title: String,
    pub kind: HtmlKind,
    pub width: u32,
    pub height: u32,
    pub fps: f64,
    pub duration_secs: f64,
    pub opaque: bool,
    pub audio_directive: AudioDirective,
    pub audio_refs: Vec<AudioRef>,
    pub has_audio_hint: bool,
}

/// Returns `true` if `path` has `.html` or `.htm` extension (case-insensitive).
pub fn is_html_path(path: &Path) -> bool {
    path.extension()
        .and_then(|e| e.to_str())
        .is_some_and(|e| HTML_EXTENSIONS.iter().any(|cand| e.eq_ignore_ascii_case(cand)))
}

/// Returns `true` if `f` is an HTML video footage item rendered dynamically by this module.
pub(crate) fn is_html_video(f: &Footage) -> bool {
    f.kind == FootageKind::Video && f.codec == CODEC_NAME
}

/// Sniffs whether `(name, bytes)` should be handled by `html_media`.
pub fn sniff(name: &str, bytes: &[u8]) -> bool {
    if is_html_path(Path::new(name)) {
        return true;
    }
    let head_len = bytes.len().min(512);
    let head = String::from_utf8_lossy(&bytes[..head_len]);
    let trimmed = head.trim_start_matches(|c: char| c.is_whitespace() || c == '\u{feff}');
    let lower = trimmed.to_ascii_lowercase();
    lower.starts_with("<!doctype html") || lower.starts_with("<html")
}

fn strip_html_comments(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut rest = input;
    while let Some(start) = rest.find("<!--") {
        out.push_str(&rest[..start]);
        let after = &rest[start + 4..];
        if let Some(end) = after.find("-->") {
            rest = &after[end + 3..];
        } else {
            return out;
        }
    }
    out.push_str(rest);
    out
}

fn unescape_basic_entities(s: &str) -> String {
    s.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace("&apos;", "'")
}

fn extract_tag_attr(tag: &str, attr_name: &str) -> Option<String> {
    let bytes = tag.as_bytes();
    let lower = tag.to_ascii_lowercase();
    let mut pos = 0usize;
    while pos < lower.len() {
        let idx = lower.get(pos..)?.find(attr_name)?;
        let abs = pos + idx;
        let prev_ok = abs == 0 || bytes.get(abs - 1).is_some_and(|b| b.is_ascii_whitespace() || *b == b'/');
        let after_name = abs + attr_name.len();
        if prev_ok {
            let mut cursor = after_name;
            while cursor < bytes.len() && bytes.get(cursor).is_some_and(u8::is_ascii_whitespace) {
                cursor += 1;
            }
            if bytes.get(cursor) == Some(&b'=') {
                cursor += 1;
                while cursor < bytes.len() && bytes.get(cursor).is_some_and(u8::is_ascii_whitespace) {
                    cursor += 1;
                }
                if let Some(&q) = bytes.get(cursor)
                    && (q == b'"' || q == b'\'')
                {
                    let val_start = cursor + 1;
                    if let Some(end_rel) = tag.get(val_start..)?.find(q as char) {
                        return Some(unescape_basic_entities(&tag[val_start..val_start + end_rel]));
                    }
                } else {
                    let val_start = cursor;
                    let mut val_end = val_start;
                    while val_end < bytes.len() && !bytes.get(val_end).is_some_and(|b| b.is_ascii_whitespace() || *b == b'>') {
                        val_end += 1;
                    }
                    if val_end > val_start {
                        return Some(unescape_basic_entities(&tag[val_start..val_end]));
                    }
                }
            }
        }
        pos = abs + attr_name.len().max(1);
    }
    None
}

fn parse_duration_secs(raw: &str) -> Option<f64> {
    let s = raw.trim().to_ascii_lowercase();
    if s.is_empty() {
        return None;
    }
    if let Some(ms) = s.strip_suffix("ms") {
        let v = ms.trim().parse::<f64>().ok()?;
        return (v.is_finite() && v > 0.0).then_some((v / 1000.0).clamp(MIN_VIDEO_SECS, MAX_VIDEO_SECS));
    }
    if let Some(sec) = s.strip_suffix('s') {
        let v = sec.trim().parse::<f64>().ok()?;
        return (v.is_finite() && v > 0.0).then_some(v.clamp(MIN_VIDEO_SECS, MAX_VIDEO_SECS));
    }
    if s.contains(':') {
        let parts: Vec<&str> = s.split(':').collect();
        let secs = match parts.as_slice() {
            [m, sec] => m.trim().parse::<f64>().ok()? * 60.0 + sec.trim().parse::<f64>().ok()?,
            [h, m, sec] => h.trim().parse::<f64>().ok()? * 3600.0 + m.trim().parse::<f64>().ok()? * 60.0 + sec.trim().parse::<f64>().ok()?,
            _ => return None,
        };
        return (secs.is_finite() && secs > 0.0).then_some(secs.clamp(MIN_VIDEO_SECS, MAX_VIDEO_SECS));
    }
    let v = s.parse::<f64>().ok()?;
    (v.is_finite() && v > 0.0).then_some(v.clamp(MIN_VIDEO_SECS, MAX_VIDEO_SECS))
}

fn extract_title(clean_html: &str, fallback_name: &str) -> String {
    let lower = clean_html.to_ascii_lowercase();
    if let Some(s) = lower.find("<title")
        && let Some(gt) = lower.get(s..).and_then(|rest| rest.find('>'))
    {
        let start = s + gt + 1;
        if let Some(end) = lower.get(start..).and_then(|rest| rest.find("</title")) {
            let raw = clean_html.get(start..start + end).unwrap_or("").trim();
            if !raw.is_empty() {
                return unescape_basic_entities(raw);
            }
        }
    }
    Path::new(fallback_name)
        .file_name()
        .map(|n| n.to_string_lossy().to_string())
        .unwrap_or_else(|| fallback_name.to_string())
}

fn infer_css_px_dimension(lower_html: &str, prop: &str) -> Option<u32> {
    let needle = format!("{prop}:");
    let mut search = lower_html;
    while let Some(pos) = search.find(&needle) {
        let after = &search[pos + needle.len()..];
        let trimmed = after.trim_start();
        if let Some(px_idx) = trimmed.find("px") {
            let num_str = trimmed[..px_idx].trim();
            if let Ok(val) = num_str.parse::<f32>()
                && (16.0..=7680.0).contains(&val)
            {
                return Some(val.round() as u32);
            }
        }
        search = &search[pos + needle.len()..];
    }
    None
}

/// Parses HTML metadata (`craft:*`), dimensions, timing, and audio references per `HTML-MEDIA-1.0`.
pub fn parse_html_spec(name_or_path: &str, html_bytes: &[u8]) -> HtmlMediaSpec {
    let raw = String::from_utf8_lossy(html_bytes);
    let clean = strip_html_comments(&raw);
    let lower = clean.to_ascii_lowercase();
    let title = extract_title(&clean, name_or_path);

    let mut meta_kind: Option<HtmlKind> = None;
    let mut explicit_duration: Option<f64> = None;
    let mut fps = 30.0f64;
    let mut width: Option<u32> = None;
    let mut height: Option<u32> = None;
    let mut opaque = false;
    let mut audio_directive = AudioDirective::Auto;
    let mut audio_refs = Vec::new();

    let mut pos = 0usize;
    while let Some(rel) = lower.get(pos..).and_then(|s| s.find('<')) {
        let abs = pos + rel;
        let Some(gt_rel) = clean.get(abs..).and_then(|s| s.find('>')) else {
            break;
        };
        let tag = &clean[abs..abs + gt_rel + 1];
        let tag_lower = &lower[abs..abs + gt_rel + 1];

        if tag_lower.starts_with("<meta") {
            if let Some(mname) = extract_tag_attr(tag, "name")
                && let Some(content) = extract_tag_attr(tag, "content")
            {
                let key = mname.trim().to_ascii_lowercase();
                let val = content.trim();
                match key.as_str() {
                    "craft:kind" => match val.to_ascii_lowercase().as_str() {
                        "video" | "movie" | "animated" | "timeline" => meta_kind = Some(HtmlKind::Video),
                        "still" | "image" | "static" => meta_kind = Some(HtmlKind::Still),
                        "auto" => meta_kind = None,
                        _ => {}
                    },
                    "craft:duration" => explicit_duration = parse_duration_secs(val),
                    "craft:fps" => {
                        if let Ok(v) = val.parse::<f64>()
                            && v.is_finite()
                            && (1.0..=120.0).contains(&v)
                        {
                            fps = v;
                        }
                    }
                    "craft:width" => {
                        if let Ok(v) = val.parse::<u32>() {
                            width = Some(v.clamp(16, 7680));
                        }
                    }
                    "craft:height" => {
                        if let Ok(v) = val.parse::<u32>() {
                            height = Some(v.clamp(16, 4320));
                        }
                    }
                    "craft:alpha" => match val.to_ascii_lowercase().as_str() {
                        "opaque" | "false" | "no" | "0" => opaque = true,
                        "transparent" | "true" | "yes" | "1" => opaque = false,
                        _ => {}
                    },
                    "craft:audio" => match val.to_ascii_lowercase().as_str() {
                        "none" | "false" | "muted" | "off" => audio_directive = AudioDirective::None,
                        "auto" | "true" | "on" | "" => audio_directive = AudioDirective::Auto,
                        _ => {
                            let start_secs = extract_tag_attr(tag, "data-start")
                                .and_then(|s| parse_duration_secs(&s))
                                .unwrap_or(0.0);
                            audio_directive = AudioDirective::Explicit(val.to_string());
                            audio_refs.push(AudioRef { src: val.to_string(), start_secs });
                        }
                    },
                    _ => {}
                }
            }
        } else if (tag_lower.starts_with("<audio") || tag_lower.starts_with("<video") || tag_lower.starts_with("<source"))
            && let Some(src) = extract_tag_attr(tag, "src")
        {
            let trimmed = src.trim();
            if !trimmed.is_empty() && trimmed != "#" {
                let start_secs = extract_tag_attr(tag, "data-start")
                    .and_then(|s| parse_duration_secs(&s))
                    .unwrap_or(0.0);
                if !audio_refs.iter().any(|r| r.src == trimmed) {
                    audio_refs.push(AudioRef { src: trimmed.to_string(), start_secs });
                }
            }
        }
        pos = abs + gt_rel + 1;
    }

    if audio_directive == AudioDirective::None {
        audio_refs.clear();
    }

    let width = width.or_else(|| infer_css_px_dimension(&lower, "width")).unwrap_or(1920).clamp(16, 7680);
    let height = height.or_else(|| infer_css_px_dimension(&lower, "height")).unwrap_or(1080).clamp(16, 4320);

    let has_temporal_cue = explicit_duration.is_some()
        || !audio_refs.is_empty()
        || lower.contains("@keyframes")
        || lower.contains("animation:")
        || lower.contains("animation-name:")
        || lower.contains("transition:")
        || lower.contains("<animate")
        || lower.contains("<animatetransform")
        || lower.contains("<animatemotion")
        || lower.contains("<video")
        || lower.contains("<audio")
        || lower.contains("requestanimationframe")
        || lower.contains(".animate(")
        || lower.contains("getanimations")
        || lower.contains("__craft_seek__")
        || lower.contains("craft:seek")
        || lower.contains("setinterval(")
        || lower.contains("<canvas");

    let kind = meta_kind.unwrap_or(if has_temporal_cue { HtmlKind::Video } else { HtmlKind::Still });
    let duration_secs = match kind {
        HtmlKind::Still => 0.0,
        HtmlKind::Video => explicit_duration.unwrap_or(DEFAULT_VIDEO_SECS),
    };

    HtmlMediaSpec {
        title,
        kind,
        width,
        height,
        fps,
        duration_secs,
        opaque,
        has_audio_hint: audio_directive != AudioDirective::None && !audio_refs.is_empty(),
        audio_directive,
        audio_refs,
    }
}

fn load_referenced_bytes(base_html_path: Option<&Path>, uri: &str) -> Option<(String, Arc<[u8]>)> {
    let trimmed = uri.trim();
    if trimmed.is_empty() {
        return None;
    }
    if let Some(rest) = trimmed.strip_prefix("data:") {
        let (meta, payload) = rest.split_once(',')?;
        let name = if meta.contains("wav") {
            "embedded.wav"
        } else if meta.contains("mpeg") || meta.contains("mp3") {
            "embedded.mp3"
        } else if meta.contains("ogg") || meta.contains("opus") {
            "embedded.ogg"
        } else if meta.contains("flac") {
            "embedded.flac"
        } else if meta.contains("mp4") || meta.contains("aac") {
            "embedded.m4a"
        } else {
            "embedded.bin"
        };
        let bytes = if meta.to_ascii_lowercase().contains(";base64") {
            decode_base64(payload.as_bytes())?
        } else {
            payload.as_bytes().to_vec()
        };
        return Some((name.to_string(), Arc::from(bytes)));
    }
    let lower = trimmed.to_ascii_lowercase();
    if lower.starts_with("http://") || lower.starts_with("https://") {
        return None;
    }
    let resolved = if let Some(rest) = trimmed.strip_prefix("file:///") {
        #[cfg(windows)]
        {
            PathBuf::from(rest.replace('/', "\\"))
        }
        #[cfg(not(windows))]
        {
            PathBuf::from(format!("/{rest}"))
        }
    } else {
        let p = Path::new(trimmed);
        if p.is_absolute() {
            p.to_path_buf()
        } else {
            base_html_path?.parent()?.join(p)
        }
    };
    if is_html_path(&resolved) {
        return None;
    }
    let meta = std::fs::metadata(&resolved).ok()?;
    if !meta.is_file() || meta.len() > 256 * 1024 * 1024 {
        return None;
    }
    let bytes = std::fs::read(&resolved).ok()?;
    Some((resolved.to_string_lossy().into_owned(), Arc::from(bytes)))
}

struct HtmlAudioTrack {
    src: crate::stream::MediaSource,
    start_secs: f64,
    duration_secs: f64,
}

fn open_html_audio_tracks(base_path: Option<&Path>, refs: &[AudioRef]) -> Vec<HtmlAudioTrack> {
    let mut tracks = Vec::new();
    for aref in refs {
        let Some((name, bytes)) = load_referenced_bytes(base_path, &aref.src) else {
            continue;
        };
        if let Ok(src) = crate::stream::open_bytes(&name, bytes) {
            let (sr, dur_secs) = match &src {
                crate::stream::MediaSource::Craft(s) => {
                    let info = s.info();
                    (info.audio().map(|a| a.sample_rate).unwrap_or(0), info.duration.seconds())
                }
                crate::stream::MediaSource::Film(s) => {
                    let info = s.info();
                    (info.audio().map(|a| a.sample_rate).unwrap_or(0), info.duration.seconds())
                }
            };
            if sr > 0 {
                tracks.push(HtmlAudioTrack { src, start_secs: aref.start_secs, duration_secs: dur_secs.max(0.0) });
            }
        }
    }
    tracks
}

/// Probes an HTML document as either Still or Video Footage (+ optional audio track mix).
pub fn probe(path: &str, bytes: &[u8]) -> Footage {
    let disk_path = Path::new(path);
    let mut spec = parse_html_spec(path, bytes);
    let tracks = open_html_audio_tracks(disk_path.is_file().then_some(disk_path), &spec.audio_refs);
    let has_audio = !tracks.is_empty();
    let max_audio_secs = tracks.iter().map(|t| t.start_secs + t.duration_secs).fold(0.0f64, f64::max);
    if spec.kind == HtmlKind::Video && max_audio_secs > spec.duration_secs {
        spec.duration_secs = max_audio_secs.clamp(MIN_VIDEO_SECS, MAX_VIDEO_SECS);
    }

    let kind = match spec.kind {
        HtmlKind::Still => FootageKind::Still,
        HtmlKind::Video => FootageKind::Video,
    };
    let rate = FrameRate::from_f64(spec.fps);
    let duration = match spec.kind {
        HtmlKind::Still => Tick::ZERO,
        HtmlKind::Video => Tick::from_seconds_f64(spec.duration_secs),
    };

    Footage {
        path: path.to_string(),
        kind,
        width: spec.width,
        height: spec.height,
        frame_rate: rate,
        duration,
        has_video: true,
        has_audio,
        alpha: if spec.opaque { AlphaMode::Ignore } else { AlphaMode::Straight },
        codec: CODEC_NAME.to_string(),
        ..Default::default()
    }
}

/// Audio stream adapter exposing HTML `<audio>` / `<video>` / `<meta name="craft:audio">` tracks
/// as standard `filmcraft_media::MediaSource` for EffectCraft's audio feeder, waveforms & conform.
pub struct HtmlAudioSource {
    info: MediaInfo,
    tracks: Vec<HtmlAudioTrack>,
}

impl HtmlAudioSource {
    pub fn open(name_or_path: &str, bytes: &[u8]) -> Result<Self> {
        let p = Path::new(name_or_path);
        let spec = parse_html_spec(name_or_path, bytes);
        let tracks = open_html_audio_tracks(p.is_file().then_some(p), &spec.audio_refs);
        let max_audio_secs = tracks.iter().map(|t| t.start_secs + t.duration_secs).fold(spec.duration_secs, f64::max);
        let audio_streams = if tracks.is_empty() {
            Vec::new()
        } else {
            vec![AudioStreamInfo { sample_rate: 48_000, channels: 2, codec: "HTML Audio Mix".into(), bits_per_sample: Some(32) }]
        };
        let info = MediaInfo {
            name: spec.title,
            kind: if spec.kind == HtmlKind::Video { MediaKind::Movie } else { MediaKind::Still },
            duration: filmcraft_time::Tick::from_seconds_f64(max_audio_secs.max(0.1)),
            video: None,
            audio_streams,
            container: "HTML5".into(),
            start_timecode: None,
            file_size: p.metadata().ok().map(|m| m.len()),
        };
        Ok(Self { info, tracks })
    }
}

impl FcMediaSource for HtmlAudioSource {
    fn info(&self) -> &MediaInfo {
        &self.info
    }

    fn video_frame(&self, _req: filmcraft_media::FrameRequest) -> filmcraft_media::Result<Arc<filmcraft_frame::VideoFrame>> {
        Err(FcMediaError::NoStream("video"))
    }

    fn audio(&self, start: i64, frames: usize, sample_rate: u32) -> filmcraft_media::Result<AudioBuffer> {
        if self.tracks.is_empty() {
            return Err(FcMediaError::NoStream("audio"));
        }
        filmcraft_media::validate_audio_buffer_shape(2, frames)?;
        let mut mixed = AudioBuffer::silence(sample_rate, 2, frames);
        let sr = sample_rate.max(1);
        for track in &self.tracks {
            let offset_samples = (track.start_secs * f64::from(sr)).round() as i64;
            let req_start = start.saturating_sub(offset_samples);
            if req_start < 0 {
                let skip = usize::try_from((-req_start) as u64).unwrap_or(frames);
                if skip < frames
                    && let Ok(chans) = track.src.audio(0, frames - skip, sr)
                    && !chans.is_empty()
                {
                    for c in 0..2 {
                        let s_ch = &chans[c.min(chans.len() - 1)];
                        for (k, &v) in s_ch.iter().enumerate() {
                            if let Some(d) = mixed.channels[c].get_mut(skip + k) {
                                *d += v;
                            }
                        }
                    }
                }
            } else if let Ok(chans) = track.src.audio(req_start, frames, sr)
                && !chans.is_empty()
            {
                for c in 0..2 {
                    let s_ch = &chans[c.min(chans.len() - 1)];
                    for (k, &v) in s_ch.iter().enumerate() {
                        if let Some(d) = mixed.channels[c].get_mut(k) {
                            *d += v;
                        }
                    }
                }
            }
        }
        Ok(mixed)
    }
}

fn fallback_rgba_image(width: u32, height: u32, t_secs: f64, opaque: bool, kind: HtmlKind) -> RgbaImage {
    let w = width.max(2) as usize;
    let h = height.max(2) as usize;
    let mut rgba = vec![0u8; w.saturating_mul(h).saturating_mul(4)];
    let bg_alpha = if opaque { 255u8 } else { 220u8 };
    for y in 0..h {
        let edge_y = y == 0 || y + 1 == h;
        for x in 0..w {
            let edge = edge_y || x == 0 || x + 1 == w;
            let idx = (y * w + x) * 4;
            if let Some(px) = rgba.get_mut(idx..idx + 4) {
                if edge {
                    px.copy_from_slice(&[0xff, 0x8c, 0x00, 255]);
                } else {
                    let stripe = if kind == HtmlKind::Video {
                        let phase = ((x as f64 / w.max(1) as f64) + t_secs * 0.25).fract();
                        if phase < 0.08 { 32u8 } else { 0u8 }
                    } else {
                        0u8
                    };
                    px.copy_from_slice(&[24u8.saturating_add(stripe), 26, 30, bg_alpha]);
                }
            }
        }
    }
    RgbaImage::from_raw(width.max(2), height.max(2), rgba).unwrap_or_else(|| RgbaImage::new(2, 2))
}

#[cfg(not(target_arch = "wasm32"))]
mod cdp {
    use std::io::{BufRead, BufReader, Read, Write};
    use std::net::TcpStream;
    use std::path::{Path, PathBuf};
    use std::process::{Child, Command, Stdio};
    use std::sync::atomic::{AtomicU64, Ordering};
    use std::time::{Duration, Instant};

    use image::RgbaImage;

    use super::decode_base64;

    static TMP_COUNTER: AtomicU64 = AtomicU64::new(1);

    pub fn find_browser() -> Option<PathBuf> {
        if let Some(custom) = std::env::var_os("CRAFT_HTML_BROWSER") {
            let p = PathBuf::from(custom);
            if p.is_file() {
                return Some(p);
            }
        }
        let candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/usr/bin/microsoft-edge",
            "/usr/bin/google-chrome",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
        ];
        for cand in candidates {
            let p = PathBuf::from(cand);
            if p.is_file() {
                return Some(p);
            }
        }
        None
    }

    fn path_to_file_url(path: &Path) -> String {
        let norm = path.to_string_lossy().replace('\\', "/");
        let mut url = String::from("file:///");
        let trimmed = norm.trim_start_matches('/');
        for b in trimmed.as_bytes() {
            match *b {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' | b'/' | b':' => url.push(*b as char),
                b' ' => url.push_str("%20"),
                other => url.push_str(&format!("%{other:02X}")),
            }
        }
        url
    }

    pub fn json_escape(s: &str) -> String {
        let mut out = String::with_capacity(s.len() + 2);
        out.push('"');
        for ch in s.chars() {
            match ch {
                '"' => out.push_str("\\\""),
                '\\' => out.push_str("\\\\"),
                '\n' => out.push_str("\\n"),
                '\r' => out.push_str("\\r"),
                '\t' => out.push_str("\\t"),
                c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
                c => out.push(c),
            }
        }
        out.push('"');
        out
    }

    fn extract_json_string(json: &str, key: &str) -> Option<String> {
        let needle = format!("\"{key}\"");
        let idx = json.find(&needle)?;
        let rest = &json[idx + needle.len()..];
        let colon = rest.find(':')?;
        let mut chars = rest[colon + 1..].trim_start().chars();
        if chars.next()? != '"' {
            return None;
        }
        let mut out = String::new();
        while let Some(c) = chars.next() {
            match c {
                '"' => return Some(out),
                '\\' => match chars.next()? {
                    '"' => out.push('"'),
                    '\\' => out.push('\\'),
                    '/' => out.push('/'),
                    'n' => out.push('\n'),
                    'r' => out.push('\r'),
                    't' => out.push('\t'),
                    'u' => {
                        let mut hex = String::with_capacity(4);
                        for _ in 0..4 {
                            hex.push(chars.next()?);
                        }
                        if let Ok(code) = u32::from_str_radix(&hex, 16)
                            && let Some(uc) = char::from_u32(code)
                        {
                            out.push(uc);
                        }
                    }
                    other => out.push(other),
                },
                other => out.push(other),
            }
        }
        None
    }

    struct WsConn {
        reader: BufReader<TcpStream>,
        writer: TcpStream,
        next_id: u64,
    }

    impl WsConn {
        fn connect(host: &str, port: u16, path: &str) -> Result<Self, String> {
            let stream = TcpStream::connect((host, port)).map_err(|e| format!("CDP TCP connect: {e}"))?;
            let _ = stream.set_read_timeout(Some(Duration::from_secs(12)));
            let _ = stream.set_write_timeout(Some(Duration::from_secs(12)));
            let mut writer = stream.try_clone().map_err(|e| format!("CDP TCP clone: {e}"))?;
            let req = format!(
                "GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n"
            );
            writer.write_all(req.as_bytes()).map_err(|e| format!("CDP handshake write: {e}"))?;
            writer.flush().map_err(|e| format!("CDP handshake flush: {e}"))?;

            let mut reader = BufReader::new(stream);
            let mut status = String::new();
            reader.read_line(&mut status).map_err(|e| format!("CDP status: {e}"))?;
            if !status.contains("101") {
                return Err(format!("CDP unexpected status: {status}"));
            }
            loop {
                let mut line = String::new();
                reader.read_line(&mut line).map_err(|e| format!("CDP header: {e}"))?;
                if line == "\r\n" || line == "\n" || line.is_empty() {
                    break;
                }
            }
            Ok(Self { reader, writer, next_id: 1 })
        }

        fn send_frame(&mut self, opcode: u8, payload: &[u8]) -> Result<(), String> {
            let mut hdr = Vec::with_capacity(14);
            hdr.push(0x80 | (opcode & 0x0f));
            let mask_key: [u8; 4] = [0x37, 0x91, 0x4b, 0xc2];
            let len = payload.len();
            if len < 126 {
                hdr.push(0x80 | (len as u8));
            } else if len <= 0xffff {
                hdr.push(0x80 | 126);
                hdr.extend_from_slice(&(len as u16).to_be_bytes());
            } else {
                hdr.push(0x80 | 127);
                hdr.extend_from_slice(&(len as u64).to_be_bytes());
            }
            hdr.extend_from_slice(&mask_key);
            let mut masked = Vec::with_capacity(len);
            for (i, b) in payload.iter().enumerate() {
                masked.push(*b ^ mask_key[i & 3]);
            }
            self.writer.write_all(&hdr).map_err(|e| format!("WS hdr: {e}"))?;
            self.writer.write_all(&masked).map_err(|e| format!("WS payload: {e}"))?;
            self.writer.flush().map_err(|e| format!("WS flush: {e}"))
        }

        fn read_frame(&mut self) -> Result<(u8, Vec<u8>), String> {
            let mut msg = Vec::new();
            let mut first_op = 0u8;
            loop {
                let mut b2 = [0u8; 2];
                self.reader.read_exact(&mut b2).map_err(|e| format!("WS read hdr: {e}"))?;
                let fin = (b2[0] & 0x80) != 0;
                let op = b2[0] & 0x0f;
                let masked = (b2[1] & 0x80) != 0;
                let mut len = u64::from(b2[1] & 0x7f);
                if len == 126 {
                    let mut b = [0u8; 2];
                    self.reader.read_exact(&mut b).map_err(|e| format!("WS read len16: {e}"))?;
                    len = u64::from(u16::from_be_bytes(b));
                } else if len == 127 {
                    let mut b = [0u8; 8];
                    self.reader.read_exact(&mut b).map_err(|e| format!("WS read len64: {e}"))?;
                    len = u64::from_be_bytes(b);
                }
                if len > 64 * 1024 * 1024 {
                    return Err("WS frame exceeds 64 MiB".into());
                }
                let mut mask = [0u8; 4];
                if masked {
                    self.reader.read_exact(&mut mask).map_err(|e| format!("WS read mask: {e}"))?;
                }
                let mut payload = vec![0u8; len as usize];
                self.reader.read_exact(&mut payload).map_err(|e| format!("WS read body: {e}"))?;
                if masked {
                    for (i, byte) in payload.iter_mut().enumerate() {
                        *byte ^= mask[i & 3];
                    }
                }
                if op == 0x9 {
                    let _ = self.send_frame(0xA, &payload);
                    continue;
                }
                if op == 0x8 {
                    return Err("CDP socket closed".into());
                }
                if first_op == 0 {
                    first_op = op;
                }
                msg.extend_from_slice(&payload);
                if fin {
                    return Ok((first_op, msg));
                }
            }
        }

        fn call(&mut self, method: &str, params_json: &str) -> Result<String, String> {
            let id = self.next_id;
            self.next_id += 1;
            let req = format!("{{\"id\":{id},\"method\":{},\"params\":{params_json}}}", json_escape(method));
            self.send_frame(0x1, req.as_bytes())?;
            let id_prefix = format!("{{\"id\":{id},");
            let id_alt = format!("\"id\":{id},");
            let id_end = format!("\"id\":{id}}}");
            let deadline = Instant::now() + Duration::from_secs(12);
            while Instant::now() < deadline {
                let (op, data) = self.read_frame()?;
                if op != 0x1 {
                    continue;
                }
                let text = String::from_utf8_lossy(&data);
                if text.starts_with(&id_prefix) || text.contains(&id_alt) || text.contains(&id_end) {
                    if let Some(err) = text.find("\"error\":") {
                        return Err(format!("CDP {method}: {}", &text[err..text.len().min(err + 180)]));
                    }
                    return Ok(text.into_owned());
                }
            }
            Err(format!("CDP timeout waiting for {method}"))
        }
    }

    pub struct HtmlBrowserSession {
        child: Child,
        profile_dir: PathBuf,
        temp_html: Option<PathBuf>,
        page: WsConn,
        pub width: u32,
        pub height: u32,
        pub opaque: bool,
    }

    impl Drop for HtmlBrowserSession {
        fn drop(&mut self) {
            let _ = self.child.kill();
            let _ = self.child.wait();
            let _ = std::fs::remove_dir_all(&self.profile_dir);
            if let Some(tmp) = &self.temp_html {
                let _ = std::fs::remove_file(tmp);
            }
        }
    }

    impl HtmlBrowserSession {
        pub fn start(html_path: Option<&Path>, html_bytes: Option<&[u8]>, width: u32, height: u32, opaque: bool) -> Result<Self, String> {
            let exe = find_browser().ok_or_else(|| "no Chromium/Edge executable found".to_string())?;
            let n = TMP_COUNTER.fetch_add(1, Ordering::Relaxed);
            let profile_dir = std::env::temp_dir().join(format!("ec47-html-{}-{n}", std::process::id()));
            std::fs::create_dir_all(&profile_dir).map_err(|e| format!("profile mkdir: {e}"))?;

            let (url, temp_html) = match html_path.filter(|p| p.is_file()) {
                Some(p) => (path_to_file_url(p), None),
                None => {
                    let bytes = html_bytes.ok_or_else(|| "missing HTML source".to_string())?;
                    let f = std::env::temp_dir().join(format!("ec47-html-src-{}-{n}.html", std::process::id()));
                    std::fs::write(&f, bytes).map_err(|e| format!("temp html: {e}"))?;
                    (path_to_file_url(&f), Some(f))
                }
            };

            let mut cmd = Command::new(&exe);
            cmd.args([
                "--headless=new",
                "--mute-audio",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",
                "--disable-dev-shm-usage",
                "--allow-file-access-from-files",
                "--remote-debugging-port=0",
            ])
            .arg(format!("--window-size={width},{height}"))
            .arg(format!("--user-data-dir={}", profile_dir.display()))
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::piped());
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                cmd.creation_flags(0x08000000);
            }

            let mut child = cmd.spawn().map_err(|e| format!("spawn browser: {e}"))?;
            let stderr = child.stderr.take().ok_or_else(|| "missing browser stderr".to_string())?;
            let (tx, rx) = std::sync::mpsc::channel::<(u16, String)>();
            std::thread::spawn(move || {
                let mut br = BufReader::new(stderr);
                let mut line = String::new();
                for _ in 0..80 {
                    line.clear();
                    if br.read_line(&mut line).unwrap_or(0) == 0 {
                        break;
                    }
                    if let Some(ws_idx) = line.find("ws://127.0.0.1:") {
                        let after = &line[ws_idx + "ws://127.0.0.1:".len()..];
                        if let Some(slash) = after.find('/') {
                            if let Ok(port) = after[..slash].trim().parse::<u16>() {
                                let path = after[slash..].trim().to_string();
                                let _ = tx.send((port, path));
                                break;
                            }
                        }
                    }
                }
            });

            let (port, browser_ws_path) = match rx.recv_timeout(Duration::from_secs(8)) {
                Ok(v) => v,
                Err(_) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    let _ = std::fs::remove_dir_all(&profile_dir);
                    if let Some(tmp) = temp_html {
                        let _ = std::fs::remove_file(tmp);
                    }
                    return Err("timeout waiting for headless DevTools port".into());
                }
            };

            let mut browser = WsConn::connect("127.0.0.1", port, &browser_ws_path)?;
            let created = browser.call("Target.createTarget", "{\"url\":\"about:blank\"}")?;
            let target_id = extract_json_string(&created, "targetId").ok_or_else(|| "missing CDP targetId".to_string())?;
            let mut page = WsConn::connect("127.0.0.1", port, &format!("/devtools/page/{target_id}"))?;

            let _ = page.call("Page.enable", "{}");
            let _ = page.call("Runtime.enable", "{}");
            let metrics = format!("{{\"width\":{width},\"height\":{height},\"deviceScaleFactor\":1,\"mobile\":false}}");
            page.call("Emulation.setDeviceMetricsOverride", &metrics)?;
            if !opaque {
                let _ = page.call("Emulation.setDefaultBackgroundColorOverride", "{\"color\":{\"r\":0,\"g\":0,\"b\":0,\"a\":0}}");
            }
            page.call("Page.navigate", &format!("{{\"url\":{}}}", json_escape(&url)))?;
            let ready_js = "new Promise(res => { const done = () => { const f = document.fonts ? document.fonts.ready : Promise.resolve(); Promise.resolve(f).finally(() => setTimeout(res, 16)); }; if (document.readyState === 'complete') done(); else window.addEventListener('load', done, { once: true }); setTimeout(res, 4000); })";
            let _ = page.call("Runtime.evaluate", &format!("{{\"expression\":{},\"awaitPromise\":true,\"returnByValue\":true}}", json_escape(ready_js)));

            Ok(Self { child, profile_dir, temp_html, page, width, height, opaque })
        }

        pub fn render_at(&mut self, t_secs: f64, fps: f64, frame: i64, duration_secs: f64) -> Result<RgbaImage, String> {
            let seek_js = format!(
                "(async () => {{
                    const t = {t_secs:.6}, fps = {fps:.6}, frame = {frame}, duration = {duration_secs:.6};
                    window.__CRAFT_TIME__ = t;
                    window.__CRAFT_FPS__ = fps;
                    window.__CRAFT_FRAME__ = frame;
                    window.__CRAFT_DURATION__ = duration;
                    if (document.getAnimations) {{
                        for (const a of document.getAnimations()) {{
                            try {{ a.pause(); a.currentTime = t * 1000.0; }} catch (_) {{}}
                        }}
                    }}
                    for (const svg of document.querySelectorAll('svg')) {{
                        try {{ if (svg.pauseAnimations) svg.pauseAnimations(); if (svg.setCurrentTime) svg.setCurrentTime(t); }} catch (_) {{}}
                    }}
                    for (const m of document.querySelectorAll('video, audio')) {{
                        try {{ m.pause(); m.currentTime = t; }} catch (_) {{}}
                    }}
                    if (typeof window.__CRAFT_SEEK__ === 'function') {{
                        await window.__CRAFT_SEEK__(t, {{ time: t, fps, frame, duration }});
                    }}
                    window.dispatchEvent(new CustomEvent('craft:seek', {{ detail: {{ time: t, fps, frame, duration }} }}));
                    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                    return true;
                }})()"
            );
            self.page.call("Runtime.evaluate", &format!("{{\"expression\":{},\"awaitPromise\":true,\"returnByValue\":true}}", json_escape(&seek_js)))?;
            let shot = self.page.call("Page.captureScreenshot", "{\"format\":\"png\",\"fromSurface\":true}")?;
            let b64 = extract_json_string(&shot, "data").ok_or_else(|| "missing screenshot base64".to_string())?;
            let png = decode_base64(b64.as_bytes()).ok_or_else(|| "invalid screenshot base64".to_string())?;
            let img = image::load_from_memory(&png).map_err(|e| format!("PNG decode: {e}"))?;
            let rgba = img.into_rgba8();
            if rgba.dimensions() != (self.width, self.height) {
                Ok(image::imageops::resize(&rgba, self.width, self.height, image::imageops::FilterType::CatmullRom))
            } else {
                Ok(rgba)
            }
        }
    }
}

fn decode_base64(input: &[u8]) -> Option<Vec<u8>> {
    fn val(b: u8) -> Option<u8> {
        match b {
            b'A'..=b'Z' => Some(b - b'A'),
            b'a'..=b'z' => Some(b - b'a' + 26),
            b'0'..=b'9' => Some(b - b'0' + 52),
            b'+' | b'-' => Some(62),
            b'/' | b'_' => Some(63),
            _ => None,
        }
    }
    let mut out = Vec::with_capacity((input.len() / 4) * 3);
    let mut buf = 0u32;
    let mut bits = 0u8;
    for &b in input {
        if b.is_ascii_whitespace() || b == b'=' {
            continue;
        }
        let v = val(b)?;
        buf = (buf << 6) | u32::from(v);
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push(((buf >> bits) & 0xff) as u8);
        }
    }
    Some(out)
}

#[derive(Default)]
struct HtmlRenderState {
    #[cfg(not(target_arch = "wasm32"))]
    sessions: HashMap<String, cdp::HtmlBrowserSession>,
    frames: HashMap<(String, i64), RgbaImage>,
    order: VecDeque<(String, i64)>,
}

static RENDER_STATE: LazyLock<Mutex<HtmlRenderState>> = LazyLock::new(|| Mutex::new(HtmlRenderState::default()));

/// Invalidates cached CDP browser pages and rendered frames when an HTML file changes on disk.
pub(crate) fn forget(path: &str) {
    let mut st = RENDER_STATE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    #[cfg(not(target_arch = "wasm32"))]
    st.sessions.remove(path);
    st.frames.retain(|(p, _), _| p != path);
    st.order.retain(|(p, _)| p != path);
}

fn render_at(path: &str, html_bytes: Option<&[u8]>, width: u32, height: u32, fps: f64, frame: i64, duration_secs: f64, opaque: bool, kind: HtmlKind) -> DynamicImage {
    let key = (path.to_string(), frame);
    {
        let st = RENDER_STATE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        if let Some(img) = st.frames.get(&key) {
            return DynamicImage::ImageRgba8(img.clone());
        }
    }

    let t_secs = if kind == HtmlKind::Still { 0.0 } else { (frame as f64 / fps.max(1.0)).max(0.0) };
    let mut rendered: Option<RgbaImage> = None;

    #[cfg(not(target_arch = "wasm32"))]
    {
        let mut st = RENDER_STATE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let p = Path::new(path);
        let needs_spawn = match st.sessions.get(path) {
            Some(sess) => sess.width != width || sess.height != height || sess.opaque != opaque,
            None => true,
        };
        if needs_spawn {
            st.sessions.remove(path);
            if st.sessions.len() >= 4
                && let Some(oldest) = st.sessions.keys().next().cloned()
            {
                st.sessions.remove(&oldest);
            }
            if let Ok(sess) = cdp::HtmlBrowserSession::start(p.is_file().then_some(p), html_bytes, width, height, opaque) {
                st.sessions.insert(path.to_string(), sess);
            }
        }
        if let Some(sess) = st.sessions.get_mut(path) {
            match sess.render_at(t_secs, fps, frame, duration_secs) {
                Ok(img) => rendered = Some(img),
                Err(_) => {
                    st.sessions.remove(path);
                }
            }
        }
    }

    let rgba = rendered.unwrap_or_else(|| fallback_rgba_image(width, height, t_secs, opaque, kind));
    let mut st = RENDER_STATE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    if !st.frames.contains_key(&key) {
        if st.order.len() >= MAX_CACHED_FRAMES
            && let Some(evict) = st.order.pop_front()
        {
            st.frames.remove(&evict);
        }
        st.order.push_back(key.clone());
        st.frames.insert(key, rgba.clone());
    }
    DynamicImage::ImageRgba8(rgba)
}

/// Decodes a static HTML still frame (`t = 0.0`).
pub(crate) fn decode_still(path: &str, bytes: &[u8]) -> Result<DynamicImage> {
    let spec = parse_html_spec(path, bytes);
    Ok(render_at(path, Some(bytes), spec.width, spec.height, spec.fps, 0, spec.duration_secs, spec.opaque, HtmlKind::Still))
}

/// Decodes an HTML video frame at source time `t`.
pub(crate) fn decode_video_frame(footage: &Footage, t: Tick, bytes: Option<&[u8]>) -> Result<DynamicImage> {
    let fps = footage.frame_rate.as_f64().clamp(1.0, 120.0);
    let frame = ((t.seconds().max(0.0)) * fps).round() as i64;
    let duration_secs = footage.duration.seconds().max(MIN_VIDEO_SECS);
    let opaque = footage.alpha == AlphaMode::Ignore;
    Ok(render_at(&footage.path, bytes, footage.width.max(2), footage.height.max(2), fps, frame, duration_secs, opaque, HtmlKind::Video))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn static_html_probes_as_still_without_audio() {
        let html = br#"<!DOCTYPE html><html><head><meta name="craft:width" content="1280"><meta name="craft:height" content="720"></head><body><div class="card">Poster</div></body></html>"#;
        let f = probe("poster.html", html);
        assert_eq!(f.kind, FootageKind::Still);
        assert_eq!((f.width, f.height), (1280, 720));
        assert!(!f.has_audio);
        assert_eq!(f.codec, CODEC_NAME);
    }

    #[test]
    fn animated_html_probes_as_video_with_duration_and_fps() {
        let html = br#"<html><head><meta name="craft:fps" content="24"><meta name="craft:duration" content="6.0"><script>requestAnimationFrame(()=>{});</script></head><body></body></html>"#;
        let f = probe("anim.html", html);
        assert_eq!(f.kind, FootageKind::Video);
        assert_eq!(f.frame_rate.num, 24);
        assert!((f.duration.seconds() - 6.0).abs() < 1e-3);
    }
}
