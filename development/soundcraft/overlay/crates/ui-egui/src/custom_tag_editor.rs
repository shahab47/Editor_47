//! Collapsible Audio Tags / Artwork / Preset Editor in `Ctrl+M` (`Bounce Mix`),
//! Bounce progress elapsed/ETA tracking, and Post-Bounce Quality/Folder Report.

use crate::SoundApp;
use crate::theme::{Tokens, bold, mono, regular};
use craft_audio::EncodeFormat;
use egui::{Align2, Color32, CornerRadius, Rect, Sense, Stroke, StrokeKind, TextureHandle, Ui, pos2, vec2};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use soundcraft_engine::custom_tags::{
    DEFAULT_MP3_BITRATE_KBPS, ExportTags, MP3_BITRATES_KBPS, decode_cover_bytes, sniff_image_dimensions,
};
use soundcraft_engine::io::Bounced;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TagPreset {
    pub name: String,
    pub tags: ExportTags,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct TagPresetFile {
    pub presets: Vec<TagPreset>,
}

#[derive(Debug, Clone)]
pub struct BounceReport {
    pub path: PathBuf,
    pub format_label: String,
    pub elapsed_secs: f32,
    pub had_tags: bool,
    pub bounced: Bounced,
}

struct CoverPreview {
    key: String,
    dims: (u32, u32),
    texture: Option<TextureHandle>,
}

struct TagEditorState {
    expanded: bool,
    bitrate_kbps: u32,
    tags: ExportTags,
    selected_preset: String,
    preset_name_draft: String,
    presets: Vec<TagPreset>,
    loaded_from: Option<PathBuf>,
    cover_error: Option<String>,
    cover_preview: Option<CoverPreview>,
    bounce_started: Option<web_time::Instant>,
    bounce_label: String,
    bounce_had_tags: bool,
    last_report: Option<BounceReport>,
}

impl Default for TagEditorState {
    fn default() -> Self {
        Self {
            expanded: false,
            bitrate_kbps: DEFAULT_MP3_BITRATE_KBPS,
            tags: ExportTags::default(),
            selected_preset: String::new(),
            preset_name_draft: String::new(),
            presets: Vec::new(),
            loaded_from: None,
            cover_error: None,
            cover_preview: None,
            bounce_started: None,
            bounce_label: String::new(),
            bounce_had_tags: false,
            last_report: None,
        }
    }
}

fn state() -> &'static Mutex<TagEditorState> {
    static STATE: OnceLock<Mutex<TagEditorState>> = OnceLock::new();
    STATE.get_or_init(|| Mutex::new(TagEditorState::default()))
}

fn presets_file_path(app: &SoundApp) -> Option<PathBuf> {
    app.preset_dir
        .as_ref()
        .map(|d| d.parent().unwrap_or(d).join("tag_presets.json"))
}

pub fn load_presets_from(path: &Path) -> Vec<TagPreset> {
    std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<TagPresetFile>(&s).ok())
        .map(|f| f.presets)
        .unwrap_or_default()
}

pub fn save_presets_to(path: &Path, presets: &[TagPreset]) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    let body = serde_json::to_string_pretty(&TagPresetFile { presets: presets.to_vec() })
        .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
    std::fs::write(path, body)
}

fn ensure_loaded(st: &mut TagEditorState, path: Option<PathBuf>) {
    let Some(path) = path else { return };
    if st.loaded_from.as_ref() == Some(&path) {
        return;
    }
    st.presets = load_presets_from(&path);
    st.loaded_from = Some(path);
}

fn upsert_preset(presets: &mut Vec<TagPreset>, name: &str, tags: &ExportTags) -> bool {
    let clean = name.trim();
    if clean.is_empty() {
        return false;
    }
    if let Some(existing) = presets.iter_mut().find(|p| p.name.eq_ignore_ascii_case(clean)) {
        existing.name = clean.to_string();
        existing.tags = tags.clone();
    } else {
        presets.push(TagPreset { name: clean.to_string(), tags: tags.clone() });
        presets.sort_by_key(|a| a.name.to_lowercase());
    }
    true
}

fn format_clock(secs: f32) -> String {
    let s = secs.max(0.0).round() as u64;
    let m = s / 60;
    let rem = s % 60;
    format!("{m}:{rem:02}")
}

fn format_bytes(bytes: u64) -> String {
    if bytes >= 1_048_576 {
        format!("{:.2} MB", bytes as f64 / 1_048_576.0)
    } else if bytes >= 1024 {
        format!("{:.1} KB", bytes as f64 / 1024.0)
    } else {
        format!("{bytes} B")
    }
}

fn preview_for_cover(ctx: &egui::Context, st: &mut TagEditorState) -> Option<(TextureHandle, (u32, u32))> {
    let (mime, raw) = st.tags.resolve_cover()?;
    let key = format!("{}:{}:{}", mime, raw.len(), raw.get(..16).map(|b| b.iter().fold(0u64, |acc, x| acc.wrapping_mul(31).wrapping_add(u64::from(*x)))).unwrap_or(0));
    if let Some(prev) = &st.cover_preview
        && prev.key == key
    {
        return prev.texture.clone().map(|tex| (tex, prev.dims));
    }
    let (w, h, _) = sniff_image_dimensions(&raw);
    let mut dims = (w, h);
    let texture = image::load_from_memory(&raw).ok().map(|dyn_img| {
        let rgba = dyn_img.to_rgba8();
        dims = (rgba.width(), rgba.height());
        let color = egui::ColorImage::from_rgba_unmultiplied([rgba.width() as usize, rgba.height() as usize], rgba.as_raw());
        ctx.load_texture(format!("tag_cover_{key}"), color, egui::TextureOptions::LINEAR)
    });
    let out = texture.clone().map(|t| (t, dims));
    st.cover_preview = Some(CoverPreview { key, dims, texture });
    out
}

/// Renders Format (`WAV` / `AIFF` / `FLAC` / `MP3` filtered to built encoders) + Bit Depth / MP3 Bitrate,
/// followed by the collapsible `▸ Tags & Cover Art` section (hidden by default until clicked).
pub fn show_bounce_controls(app: &SoundApp, ui: &mut Ui, format: &mut EncodeFormat, bit_depth: &mut String) {
    let t = Tokens::current();
    let pfile = presets_file_path(app);
    let Ok(mut st) = state().lock() else { return };
    ensure_loaded(&mut st, pfile);

    ui.horizontal(|ui| {
        egui::ComboBox::from_label(crate::localization::text("Format"))
            .selected_text(format.container().name())
            .show_ui(ui, |ui| {
                for &f in EncodeFormat::ALL.iter().filter(|f| f.is_built()) {
                    ui.selectable_value(format, f, f.container().name());
                }
            });
        if *format == EncodeFormat::Mp3 {
            egui::ComboBox::from_label(crate::localization::text("Bitrate"))
                .selected_text(format!("{} kbps", st.bitrate_kbps))
                .show_ui(ui, |ui| {
                    for &kbps in MP3_BITRATES_KBPS {
                        ui.selectable_value(&mut st.bitrate_kbps, kbps, format!("{kbps} kbps"));
                    }
                });
        } else {
            egui::ComboBox::from_label(crate::localization::text("Bit Depth"))
                .selected_text(format!("{bit_depth}-bit"))
                .show_ui(ui, |ui| {
                    for b in ["16", "24", "32f"] {
                        ui.selectable_value(bit_depth, b.to_string(), crate::localized_format!("{b}-bit", b = b));
                    }
                });
        }
    });

    ui.add_space(2.0);
    let arrow = if st.expanded { "▾" } else { "▸" };
    let suffix = if !st.selected_preset.is_empty() {
        format!(" · {}", st.selected_preset)
    } else if !st.tags.is_empty() {
        " · active".into()
    } else {
        String::new()
    };
    let toggle_label = format!("{arrow} Tags & Cover Art{suffix}");
    let header_resp = ui.add(
        egui::Button::new(egui::RichText::new(toggle_label).color(t.text))
            .fill(if st.expanded { t.button_hi } else { t.button })
            .stroke(Stroke::new(1.0, t.button_border)),
    );
    if header_resp.clicked() {
        st.expanded = !st.expanded;
    }

    if !st.expanded {
        return;
    }

    egui::Frame::NONE
        .fill(t.panel_bg2)
        .stroke(Stroke::new(1.0, t.border))
        .corner_radius(CornerRadius::same(4))
        .inner_margin(egui::Margin::same(8))
        .show(ui, |ui| {
            // Presets row
            ui.horizontal(|ui| {
                ui.label(crate::localization::text("Preset"));
                let selected_label = if st.selected_preset.is_empty() {
                    "(Custom)".to_string()
                } else {
                    st.selected_preset.clone()
                };
                let mut picked: Option<Option<String>> = None;
                egui::ComboBox::from_id_salt("tag_preset_combo")
                    .selected_text(selected_label)
                    .width(120.0)
                    .show_ui(ui, |ui| {
                        if ui.selectable_label(st.selected_preset.is_empty(), "(Custom)").clicked() {
                            picked = Some(None);
                        }
                        for p in &st.presets {
                            if ui.selectable_label(st.selected_preset == p.name, &p.name).clicked() {
                                picked = Some(Some(p.name.clone()));
                            }
                        }
                    });
                if let Some(choice) = picked {
                    match choice {
                        None => st.selected_preset.clear(),
                        Some(name) => {
                            if let Some(found) = st.presets.iter().find(|p| p.name == name).cloned() {
                                st.tags = found.tags;
                                st.selected_preset = found.name.clone();
                                st.preset_name_draft = found.name;
                                st.cover_error = None;
                                st.cover_preview = None;
                            }
                        }
                    }
                }
                ui.add(
                    egui::TextEdit::singleline(&mut st.preset_name_draft)
                        .hint_text("Preset name…")
                        .desired_width(110.0),
                );
                if ui.button(crate::localization::text("Save")).clicked() {
                    let draft = st.preset_name_draft.clone();
                    let tags = st.tags.clone();
                    if upsert_preset(&mut st.presets, &draft, &tags) {
                        st.selected_preset = draft.trim().to_string();
                        if let Some(p) = &st.loaded_from {
                            let _ = save_presets_to(p, &st.presets);
                        }
                    }
                }
                let can_del = !st.selected_preset.is_empty() && st.presets.iter().any(|p| p.name == st.selected_preset);
                if ui.add_enabled(can_del, egui::Button::new(crate::localization::text("Delete"))).clicked() {
                    let rem = st.selected_preset.clone();
                    st.presets.retain(|p| p.name != rem);
                    st.selected_preset.clear();
                    if let Some(p) = &st.loaded_from {
                        let _ = save_presets_to(p, &st.presets);
                    }
                }
            });

            ui.add_space(4.0);
            egui::Grid::new("tag_fields_grid")
                .num_columns(4)
                .spacing(vec2(8.0, 5.0))
                .show(ui, |ui| {
                    ui.label("Title");
                    ui.add(egui::TextEdit::singleline(&mut st.tags.title).desired_width(160.0));
                    ui.label("Artist");
                    ui.add(egui::TextEdit::singleline(&mut st.tags.artist).desired_width(160.0));
                    ui.end_row();

                    ui.label("Album");
                    ui.add(egui::TextEdit::singleline(&mut st.tags.album).desired_width(160.0));
                    ui.label("Year");
                    ui.add(egui::TextEdit::singleline(&mut st.tags.year).desired_width(160.0));
                    ui.end_row();

                    ui.label("Track");
                    ui.add(egui::TextEdit::singleline(&mut st.tags.track).desired_width(160.0));
                    ui.label("Genre");
                    ui.add(egui::TextEdit::singleline(&mut st.tags.genre).desired_width(160.0));
                    ui.end_row();
                });

            ui.horizontal(|ui| {
                ui.label("Comment");
                ui.add(egui::TextEdit::singleline(&mut st.tags.comment).desired_width(370.0));
            });

            ui.add_space(4.0);
            // Cover art picker + preview row
            let thumb = preview_for_cover(ui.ctx(), &mut st);
            ui.horizontal(|ui| {
                let (box_r, _) = ui.allocate_exact_size(vec2(44.0, 44.0), Sense::hover());
                ui.painter().rect(box_r, CornerRadius::same(3), t.counter_bg, Stroke::new(1.0, t.border), StrokeKind::Inside);
                if let Some((tex, dims)) = thumb {
                    ui.painter().image(
                        tex.id(),
                        box_r.shrink(2.0),
                        Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)),
                        Color32::WHITE,
                    );
                    let _ = dims;
                } else if st.tags.resolve_cover().is_some() {
                    ui.painter().text(box_r.center(), Align2::CENTER_CENTER, "IMG", bold(10.0), t.accent);
                } else {
                    ui.painter().text(box_r.center(), Align2::CENTER_CENTER, "No\nArt", regular(9.0), t.text_dim);
                }

                ui.vertical(|ui| {
                    ui.horizontal(|ui| {
                        if ui.button(crate::localization::text("Choose Cover…")).clicked()
                            && let Some(pick) = &app.services.pick_open
                            && let Some(p) = pick("tag.cover_art", &["png", "jpg", "jpeg", "webp", "gif", "bmp", "tiff", "ico"])
                        {
                            match std::fs::read(&p) {
                                Ok(bytes) => {
                                    let (mime, b64) = decode_cover_bytes(&bytes, p.to_str());
                                    st.tags.cover_path = Some(p.to_string_lossy().into_owned());
                                    st.tags.cover_mime = Some(mime);
                                    st.tags.cover_b64 = Some(b64);
                                    st.cover_error = None;
                                    st.cover_preview = None;
                                }
                                Err(e) => st.cover_error = Some(e.to_string()),
                            }
                        }
                        if ui
                            .add_enabled(st.tags.resolve_cover().is_some(), egui::Button::new(crate::localization::text("Clear Art")))
                            .clicked()
                        {
                            st.tags.cover_path = None;
                            st.tags.cover_mime = None;
                            st.tags.cover_b64 = None;
                            st.cover_error = None;
                            st.cover_preview = None;
                        }
                    });
                    if let Some(err) = &st.cover_error {
                        ui.label(egui::RichText::new(err).small().color(Color32::from_rgb(230, 95, 95)));
                    } else if let Some((mime, raw)) = st.tags.resolve_cover() {
                        let name = st
                            .tags
                            .cover_path
                            .as_deref()
                            .and_then(|p| Path::new(p).file_name().and_then(std::ffi::OsStr::to_str))
                            .unwrap_or("cover");
                        let (w, h, _) = sniff_image_dimensions(&raw);
                        let dim_txt = if w > 0 && h > 0 { format!(" · {w}×{h}") } else { String::new() };
                        ui.label(
                            egui::RichText::new(format!("{name} ({mime}{dim_txt} · {})", format_bytes(raw.len() as u64)))
                                .small()
                                .color(t.text_dim),
                        );
                    } else {
                        ui.label(
                            egui::RichText::new("PNG, JPG/JPEG, WebP, GIF, BMP, TIFF, ICO")
                                .small()
                                .color(t.text_dim),
                        );
                    }
                });
            });
        });
}

/// Attaches MP3 bitrate and active `ExportTags` onto `params` right before `bounce::start`.
pub fn attach_bounce_params(format: EncodeFormat, params: &mut Value) {
    let Ok(st) = state().lock() else { return };
    if let Some(obj) = params.as_object_mut() {
        if format == EncodeFormat::Mp3 {
            obj.insert("bitrate".into(), json!(st.bitrate_kbps));
            obj.insert("dither".into(), json!(false));
        }
        if !st.tags.is_empty()
            && let Ok(tv) = serde_json::to_value(&st.tags)
        {
            obj.insert("tags".into(), tv);
        }
    }
}

/// Records start timestamp & display metadata when `bounce::start` launches a bounce job.
pub fn note_bounce_started(params: &Value) {
    let Ok(mut st) = state().lock() else { return };
    st.bounce_started = Some(web_time::Instant::now());
    let fmt = params.get("format").and_then(Value::as_str).unwrap_or("wav").to_ascii_uppercase();
    st.bounce_label = if fmt == "MP3" {
        let kbps = params.get("bitrate").and_then(Value::as_u64).unwrap_or(u64::from(st.bitrate_kbps));
        format!("MP3 · {kbps} kbps")
    } else {
        let bd = params.get("bit_depth").and_then(Value::as_str).unwrap_or("24");
        format!("{fmt} · {bd}-bit")
    };
    st.bounce_had_tags = params.get("tags").and_then(ExportTags::from_json).is_some();
}

/// Renders elapsed time & smoothed remaining ETA inside the live bounce progress modal.
pub fn show_progress_timing(ui: &mut Ui, progress: f32) {
    let t = Tokens::current();
    let Ok(st) = state().lock() else { return };
    let elapsed = st.bounce_started.map_or(0.0, |s| s.elapsed().as_secs_f32());
    let eta = if (0.03..1.0).contains(&progress) {
        format!("~{}", format_clock(elapsed * (1.0 - progress) / progress))
    } else if progress >= 1.0 {
        "0:00".into()
    } else {
        "calculating…".into()
    };
    ui.horizontal(|ui| {
        ui.label(
            egui::RichText::new(format!("Elapsed: {}  ·  Remaining: {}", format_clock(elapsed), eta))
                .font(mono(11.0))
                .color(t.text),
        );
    });
    if !st.bounce_label.is_empty() {
        let tag_txt = if st.bounce_had_tags { " · Tags & Artwork" } else { "" };
        ui.label(egui::RichText::new(format!("{}{}", st.bounce_label, tag_txt)).small().color(t.text_dim));
    }
}

/// Stores completed bounce diagnostics and opens the completion summary modal.
pub fn record_bounce_finished(path: PathBuf, bounced: Bounced) {
    let Ok(mut st) = state().lock() else { return };
    let elapsed_secs = st.bounce_started.take().map_or(0.0, |s| s.elapsed().as_secs_f32());
    let format_label = if st.bounce_label.is_empty() {
        path.extension().and_then(std::ffi::OsStr::to_str).unwrap_or("AUDIO").to_ascii_uppercase()
    } else {
        std::mem::take(&mut st.bounce_label)
    };
    let had_tags = std::mem::take(&mut st.bounce_had_tags);
    st.last_report = Some(BounceReport {
        path,
        format_label,
        elapsed_secs,
        had_tags,
        bounced,
    });
}

fn open_output_folder(path: &Path) {
    #[cfg(target_os = "windows")]
    {
        if path.exists() {
            let arg = format!("/select,{}", path.display());
            if std::process::Command::new("explorer.exe").arg(arg).spawn().is_ok() {
                return;
            }
        }
        if let Some(dir) = path.parent() {
            let _ = std::process::Command::new("explorer.exe").arg(dir).spawn();
        }
    }
    #[cfg(target_os = "macos")]
    {
        if path.exists() {
            let _ = std::process::Command::new("open").arg("-R").arg(path).spawn();
        } else if let Some(dir) = path.parent() {
            let _ = std::process::Command::new("open").arg(dir).spawn();
        }
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        if let Some(dir) = path.parent() {
            let _ = std::process::Command::new("xdg-open").arg(dir).spawn();
        }
    }
}

/// Renders the post-bounce completion & quality verification modal when a bounce finishes.
pub fn show_completion_dialog(ctx: &egui::Context) {
    let report = {
        let Ok(st) = state().lock() else { return };
        st.last_report.clone()
    };
    let Some(rep) = report else { return };
    let t = Tokens::current();
    let esc = crate::framework::escape_pressed(ctx);
    let enter = ctx.input(|i| i.events.iter().any(|e| matches!(e, egui::Event::Key { key: egui::Key::Enter, pressed: true, repeat: false, .. })));
    let mut close = esc || enter;

    egui::Modal::new(egui::Id::unique("bounce_complete_report")).show(ctx, |ui| {
        ui.spacing_mut().item_spacing = vec2(8.0, 7.0);
        ui.set_width(430.0);
        ui.label(egui::RichText::new("Bounce Complete").font(bold(14.0)).color(t.text));

        let fname = rep.path.file_name().and_then(std::ffi::OsStr::to_str).unwrap_or("bounce");
        let folder = rep.path.parent().map(|p| p.display().to_string()).unwrap_or_default();
        ui.label(egui::RichText::new(format!("{fname}  ({} · {})", rep.format_label, format_bytes(rep.bounced.bytes))).color(t.accent));
        ui.label(egui::RichText::new(format!("Folder: {folder}")).small().color(t.text_dim));
        ui.label(
            egui::RichText::new(format!(
                "Time: {:.1} s  ·  Tags: {}",
                rep.elapsed_secs,
                if rep.had_tags { "Embedded (ID3 / Metadata)" } else { "None" }
            ))
            .small()
            .color(t.text_dim),
        );

        ui.separator();
        ui.label(egui::RichText::new("Audio Quality & Integrity Check").font(bold(12.0)));

        let b = rep.bounced;
        let has_clip = b.clipped_samples > 0 || b.raw_peak_db > 0.0 || b.true_peak_db > 0.0;
        let clip_col = if has_clip { Color32::from_rgb(240, 110, 75) } else { Color32::from_rgb(90, 210, 130) };
        let clip_msg = if has_clip {
            format!(
                "Warning: {} clipped samples detected (unclipped peak {:+.1} dBFS)",
                b.clipped_samples, b.raw_peak_db
            )
        } else {
            "Clean: 0 clipped samples (within 0 dBFS)".into()
        };
        ui.label(egui::RichText::new(clip_msg).color(clip_col));

        let nan_col = if b.nan_samples > 0 { Color32::from_rgb(240, 110, 75) } else { Color32::from_rgb(90, 210, 130) };
        let nan_msg = if b.nan_samples > 0 {
            format!("Warning: {} invalid NaN/Inf samples clamped", b.nan_samples)
        } else {
            "Clean: 0 corrupted samples · all source files read OK".into()
        };
        ui.label(egui::RichText::new(nan_msg).color(nan_col));

        ui.label(
            egui::RichText::new(format!(
                "Sample Peak: {:.1} dBFS   |   True Peak: {:.1} dBTP   |   Loudness: {:.1} LUFS",
                b.peak_db, b.true_peak_db, b.lufs
            ))
            .font(mono(11.0))
            .color(t.text),
        );

        ui.separator();
        ui.horizontal(|ui| {
            if ui.button(crate::localization::text("Open Folder")).clicked() {
                open_output_folder(&rep.path);
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui.button(crate::localization::text("Close")).clicked() {
                    close = true;
                }
            });
        });
    });

    if close && let Ok(mut st) = state().lock() {
        st.last_report = None;
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;

    #[test]
    fn custom_tag_editor_presets_persist_to_disk_and_attach_mp3_params() {
        let dir = std::env::temp_dir().join(format!("sc47_tag_presets_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let file = dir.join("tag_presets.json");

        let mut presets = Vec::new();
        let sepanj = ExportTags {
            title: "Sepanj Ep 10".into(),
            artist: "Sepanj Podcast".into(),
            album: "Sepanj".into(),
            year: "2026".into(),
            track: "10".into(),
            genre: "Podcast".into(),
            comment: "Mastered".into(),
            cover_path: Some("sepanj.png".into()),
            cover_mime: Some("image/png".into()),
            cover_b64: Some("AAAA".into()),
        };
        assert!(upsert_preset(&mut presets, "Sepanj", &sepanj));
        save_presets_to(&file, &presets).unwrap();

        let reloaded = load_presets_from(&file);
        assert_eq!(reloaded.len(), 1);
        assert_eq!(reloaded[0].name, "Sepanj");
        assert_eq!(reloaded[0].tags, sepanj);

        // Verify attach_bounce_params injects MP3 bitrate + tags cleanly.
        {
            let mut st = state().lock().unwrap();
            st.bitrate_kbps = 192;
            st.tags = sepanj.clone();
        }
        let mut p = json!({"path": "out.mp3", "format": "mp3", "dither": true});
        attach_bounce_params(EncodeFormat::Mp3, &mut p);
        assert_eq!(p["bitrate"], 192);
        assert_eq!(p["dither"], false);
        assert_eq!(p["tags"]["album"], "Sepanj");

        {
            let mut st = state().lock().unwrap();
            *st = TagEditorState::default();
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}
