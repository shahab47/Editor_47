//! Pro Tools–style Ruler View Selector in the Edit window header:
//! - Compact `▼` selector button at the right edge of the ruler header (always visible, even when
//!   only one ruler is enabled) opens a stay-open checklist for toggling all 10 timeline rulers,
//!   plus `All` and `Minimal` presets.
//! - Right-clicking anywhere on the ruler label column (`Bars|Beats`, `Min:Secs`, `Tempo`, etc.)
//!   opens the same Rulers menu.
//! - Left-clicking a timebase ruler label switches the Main Timebase (moves the blue square).
//! - Alt-clicking any ruler label hides that ruler immediately (like Pro Tools Option/Alt+Click),
//!   always keeping at least one ruler visible.

use super::layout::track_header_width;
use super::rulers::ruler_height;
use crate::SoundApp;
use crate::theme::Tokens;
use egui::{Rect, Sense, Stroke, StrokeKind, Ui, pos2, vec2};
use serde_json::json;
use soundcraft_time::TimeFormat;

const TIMEBASE_RULERS: &[(&str, &str)] = &[
    ("bars_beats", "Bars|Beats"),
    ("min_secs", "Min:Secs"),
    ("timecode", "Timecode"),
    ("feet_frames", "Feet+Frames"),
    ("samples", "Samples"),
];

const CONDUCTOR_RULERS: &[(&str, &str)] = &[
    ("tempo", "Tempo"),
    ("meter", "Meter"),
    ("markers", "Markers"),
    ("key", "Key Signature"),
    ("chords", "Chord Symbols"),
];

/// Returns `true` if hiding `id` is allowed (at least one other ruler remains visible).
pub fn can_hide_ruler(rulers: &[String], id: &str) -> bool {
    rulers.iter().any(|r| r != id)
}

/// Applies the `Minimal` ruler preset: shows only the session's current Main Timebase ruler.
pub fn set_minimal_rulers(app: &mut SoundApp) {
    let keep = app.engine.session().edit.main_counter.id().to_string();
    let _ = app.run("view.ruler", json!({"ruler": keep, "visible": true}));
    let to_hide: Vec<String> = app.engine.session().edit.rulers.iter().filter(|r| **r != keep).cloned().collect();
    for id in to_hide {
        let _ = app.run("view.ruler", json!({"ruler": id, "visible": false}));
    }
}

/// Applies the `All` ruler preset: shows every built-in timeline ruler.
pub fn set_all_rulers(app: &mut SoundApp) {
    for &(id, _) in TIMEBASE_RULERS.iter().chain(CONDUCTOR_RULERS.iter()) {
        let _ = app.run("view.ruler", json!({"ruler": id, "visible": true}));
    }
}

fn draw_rulers_menu(app: &mut SoundApp, ui: &mut Ui) {
    let (active, main_id) = {
        let e = &app.engine.session().edit;
        (e.rulers.clone(), e.main_counter.id())
    };
    for &(id, label) in TIMEBASE_RULERS {
        let shown = active.iter().any(|r| r == id);
        let text = if id == main_id {
            format!("● {}", crate::localization::text(label))
        } else {
            crate::localization::text(label).to_string()
        };
        let can_toggle = !shown || can_hide_ruler(&active, id);
        if ui.add_enabled(can_toggle, egui::Button::new(text).selected(shown)).clicked() {
            let _ = app.run("view.ruler", json!({"ruler": id, "visible": !shown}));
        }
    }
    ui.separator();
    for &(id, label) in CONDUCTOR_RULERS {
        let shown = active.iter().any(|r| r == id);
        let can_toggle = !shown || can_hide_ruler(&active, id);
        if ui.add_enabled(can_toggle, egui::Button::new(crate::localization::text(label)).selected(shown)).clicked() {
            let _ = app.run("view.ruler", json!({"ruler": id, "visible": !shown}));
        }
    }
    ui.separator();
    if ui.button(crate::localization::text("All")).clicked() {
        set_all_rulers(app);
    }
    if ui.button(crate::localization::text("Minimal")).clicked() {
        set_minimal_rulers(app);
    }
}

/// Draws the Pro Tools–style `▼` Ruler View Selector button and makes each ruler label row
/// interactive (left-click timebase = Main Counter, Alt+click = hide ruler, right-click = Rulers menu).
pub(super) fn ruler_controls(app: &mut SoundApp, ui: &mut Ui, area: Rect, tl: Rect, rulers: &[String]) {
    let t = Tokens::current();
    let head_w = track_header_width(app.engine.session());

    // Place the compact `▼` Ruler View Selector at the right edge of the ruler header strip,
    // clear of both `Views ▼` (left) and the ruler label text (right-aligned at `head_w - 12`).
    let btn_rect = if tl.min.x >= area.min.x + head_w + 18.0 {
        Rect::from_min_size(pos2(tl.min.x - 16.0, area.min.y + 4.0), vec2(14.0, 16.0))
    } else {
        Rect::from_min_size(pos2(area.min.x + head_w - 12.0, area.min.y + 4.0), vec2(12.0, 16.0))
    };

    // Per-row label interactions (avoiding the `Views ▼` button at top-left `[6..56, 5..23]` and `btn_rect`).
    let views_rect = Rect::from_min_size(area.min + vec2(6.0, 5.0), vec2(50.0, 18.0));
    let mut y0 = area.min.y + 3.0;
    for id in rulers {
        let h = ruler_height(id);
        let mut lab = Rect::from_min_max(pos2(area.min.x, y0), pos2(area.min.x + head_w, y0 + h));
        y0 += h;
        if id == "tempo_editor" {
            continue;
        }
        if lab.intersects(views_rect) {
            lab.min.x = views_rect.max.x + 2.0;
        }
        if lab.intersects(btn_rect) {
            lab.max.x = btn_rect.min.x - 1.0;
        }
        if lab.width() < 8.0 {
            continue;
        }
        let resp = ui.interact(lab, ui.scope_id().with(("custom_ruler_label", id.as_str())), Sense::click());
        if resp.hovered() {
            ui.painter().rect_filled(lab.shrink2(vec2(1.0, 1.0)), 2.0, t.button_hi.gamma_multiply(0.35));
        }
        let is_timebase = TimeFormat::from_id(id).is_some();
        let hint = if is_timebase {
            "Click: Main Timebase · Alt+Click: Hide · Right-click: Rulers"
        } else {
            "Alt+Click: Hide · Right-click: Rulers"
        };
        let resp = resp.on_hover_text(hint);
        if resp.clicked() {
            let alt = ui.input(|i| i.modifiers.alt);
            if alt {
                if can_hide_ruler(&app.engine.session().edit.rulers, id) {
                    let _ = app.run("view.ruler", json!({"ruler": id, "visible": false}));
                }
            } else if is_timebase {
                let _ = app.run("view.main_counter", json!({"format": id}));
            }
        }
        egui::Popup::context_menu(&resp)
            .close_behavior(egui::PopupCloseBehavior::CloseOnClickOutside)
            .show(|ui| draw_rulers_menu(app, ui));
    }

    // Draw the compact Pro Tools `▼` Ruler View Selector button on top.
    let resp = ui.interact(btn_rect, ui.scope_id().with("custom_rulers_selector"), Sense::click());
    let bg = if resp.hovered() || resp.is_pointer_button_down_on() { t.button_hi } else { t.button };
    ui.painter().rect(btn_rect, 2.0, bg, Stroke::new(1.0, t.button_border), StrokeKind::Inside);
    crate::icons::draw(ui.painter(), Rect::from_center_size(btn_rect.center(), vec2(8.0, 8.0)), "triangle_down", t.text);
    let resp = resp.on_hover_text(crate::localization::text("Rulers — show or hide timeline rulers"));
    egui::Popup::menu(&resp)
        .close_behavior(egui::PopupCloseBehavior::CloseOnClickOutside)
        .show(|ui| draw_rulers_menu(app, ui));
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::Services;

    #[test]
    fn custom_rulers_minimal_and_all_presets_toggle_cleanly() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.main_counter", json!({"format": "min_secs"})).unwrap();

        set_minimal_rulers(&mut app);
        assert_eq!(app.engine.session().edit.rulers, vec!["min_secs".to_string()]);
        assert!(!can_hide_ruler(&app.engine.session().edit.rulers, "min_secs"), "never hides the last remaining ruler");

        set_all_rulers(&mut app);
        let r = &app.engine.session().edit.rulers;
        assert_eq!(r.len(), 10);
        assert!(can_hide_ruler(r, "tempo"));
    }
}
