//! UI presentation for the persistent export range (`P` = Set Export Range from Selection):
//! - Draws a green export-range bar on the main timeline ruler.
//! - Shows the active export range (with a one-click Clear button) inside the Bounce Mix dialog.

use crate::SoundApp;
use serde_json::json;

const EXPORT_FILL: egui::Color32 = egui::Color32::from_rgba_premultiplied(20, 58, 35, 72);
const EXPORT_EDGE: egui::Color32 = egui::Color32::from_rgb(70, 200, 120);

/// Draws the export range (set via `P`) on the main ruler row as a green band with edge markers.
pub fn draw_export_range(ui: &egui::Ui, s: &soundcraft_model::Session, tl: egui::Rect, row: egui::Rect) {
    let Some(r) = soundcraft_engine::cmd::export_range(s) else { return };
    let x = |at: i64| tl.min.x + ((at - s.edit.zoom.scroll) as f64 / s.edit.zoom.samples_per_px.max(0.01)) as f32;
    let raw0 = x(r.start);
    let raw1 = x(r.end);
    let x0 = raw0.max(row.min.x);
    let x1 = raw1.min(row.max.x);
    if x1 <= x0 {
        return;
    }
    let p = ui.painter().with_clip_rect(row);
    let band = egui::Rect::from_min_max(egui::pos2(x0, row.min.y), egui::pos2(x1, row.max.y));
    p.rect_filled(band, 0.0, EXPORT_FILL);
    p.rect_filled(egui::Rect::from_min_max(band.min, egui::pos2(band.max.x, band.min.y + 2.5)), 0.0, EXPORT_EDGE);
    let edge = egui::Stroke::new(2.0, EXPORT_EDGE);
    if raw0 >= row.min.x && raw0 <= row.max.x {
        p.line_segment([egui::pos2(raw0, row.min.y), egui::pos2(raw0, row.max.y)], edge);
    }
    if raw1 >= row.min.x && raw1 <= row.max.x {
        p.line_segment([egui::pos2(raw1, row.min.y), egui::pos2(raw1, row.max.y)], edge);
    }
}

/// Renders the range hint in the Bounce Mix dialog: shows the active export range (with a Clear
/// button) when set, otherwise falls back to SoundCraft's default selection/full-session hint.
pub fn bounce_range_hint(app: &mut SoundApp, ui: &mut egui::Ui) {
    let active = {
        let s = app.engine.session();
        soundcraft_engine::cmd::export_range(s).map(|r| {
            (
                s.format_position(r.start, soundcraft_time::TimeFormat::MinSecs),
                s.format_position(r.end, soundcraft_time::TimeFormat::MinSecs),
            )
        })
    };
    if let Some((start, end)) = active {
        ui.horizontal(|ui| {
            ui.label(
                egui::RichText::new(format!("{}: {start} – {end}", crate::localization::text("Export range")))
                    .small()
                    .color(EXPORT_EDGE),
            );
            if ui.small_button(crate::localization::text("Clear")).clicked() {
                let _ = app.run("edit.clear_export_range", json!({}));
            }
        });
    } else {
        ui.label(
            egui::RichText::new(crate::localization::text("Bounces the edit selection, or the whole session when nothing is selected."))
                .small()
                .color(crate::theme::Tokens::current().text_dim),
        );
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use crate::{Services, SoundApp};
    use serde_json::json;

    #[test]
    fn custom_export_range_survives_deselect_and_clears_cleanly() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("edit.select", json!({"tracks": ["Kick"], "start": 48_000, "end": 144_000})).unwrap();
        app.run("edit.set_export_range", json!({})).unwrap();
        assert_eq!(soundcraft_engine::cmd::export_range(app.engine.session()), Some(soundcraft_time::Range::new(48_000, 144_000)));
        app.run("edit.select_none", json!({})).unwrap();
        assert_eq!(soundcraft_engine::cmd::export_range(app.engine.session()), Some(soundcraft_time::Range::new(48_000, 144_000)));
        app.run("edit.clear_export_range", json!({})).unwrap();
        assert_eq!(soundcraft_engine::cmd::export_range(app.engine.session()), None);
    }
}
