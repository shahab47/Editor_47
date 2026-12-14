//! Waveform Zoom toolbar handle.
//!
//! A grabber on the toolbar's **Waveform Zoom** button: click-and-drag vertically to set the
//! waveform display magnitude (`view.waveform_zoom`). Dragging up zooms in, down zooms out;
//! holding `Ctrl`/`Cmd` makes the change fine (slow, `0.1×` scale). A plain click keeps the
//! existing 2× zoom-in step.
//!
//! The drag anchor and starting zoom are staged in egui temp data so they survive across the
//! frames of a single drag gesture, mirroring `custom_ruler_zoom`.

use crate::SoundApp;
use egui::{pos2, CursorIcon, Pos2, Rect, Sense, Stroke, StrokeKind, vec2};
use serde_json::json;

/// Zoom magnitude gained per pixel of vertical handle drag.
const WAVEFORM_ZOOM_RATE: f32 = 0.02;
/// Drag scale while `Ctrl`/`Cmd` is held (fine/slow adjustment).
const WAVEFORM_ZOOM_FINE: f32 = 0.1;
/// Engine clamp for `view.waveform_zoom` (kept in sync with `crates/engine/src/cmd/view.rs`).
const WAVEFORM_ZOOM_MIN: f32 = 0.25;
const WAVEFORM_ZOOM_MAX: f32 = 64.0;

/// Staged state for one in-progress handle drag.
#[derive(Clone, Default)]
struct WaveformZoomDrag {
    anchor_y: f32,
    start_zoom: f32,
}

/// Button size for the Waveform Zoom handle.
const SIZE: egui::Vec2 = vec2(30.0, 22.0);

/// Paints the Waveform Zoom button with a drag handle and drives vertical drags that adjust the
/// waveform display magnitude through the `view.waveform_zoom` command.
pub fn show(app: &mut SoundApp, ui: &mut egui::Ui) {
    let t = crate::theme::Tokens::current();
    let mac = ui.ctx().os() == egui::os::OperatingSystem::Mac;
    let (rect, resp) = ui.allocate_exact_size(SIZE, Sense::click_and_drag());
    let id = resp.id;
    resp.widget_info(|| {
        egui::WidgetInfo::labeled(egui::Role::Slider, ui.is_enabled(), "Waveform Zoom")
    });

    // Button face.
    let fill = if resp.hovered() { t.button_hi } else { t.button };
    ui.painter().rect_filled(rect, 2.0, fill);
    ui.painter().rect_stroke(rect, 2.0, Stroke::new(1.0, t.button_border), StrokeKind::Inside);

    // Waveform icon.
    let s = SIZE.y.min(SIZE.x) * 0.72;
    crate::icons::draw(ui.painter(), Rect::from_center_size(rect.center(), vec2(s, s)), "wave", t.text);

    // Drag-handle hint: two short horizontal lines (draggable up/down).
    let gw = SIZE.x * 0.5;
    let gy0 = rect.center().y + SIZE.y * 0.2;
    let gy1 = rect.center().y + SIZE.y * 0.4;
    let gx = rect.center().x - gw * 0.5;
    let gstroke = Stroke::new(1.5, t.text_dim);
    ui.painter().line_segment([pos2(gx, gy0), pos2(gx + gw, gy0)], gstroke);
    ui.painter().line_segment([pos2(gx, gy1), pos2(gx + gw, gy1)], gstroke);

    // Capture the drag anchor and starting zoom when the press begins.
    if resp.drag_started() {
        let origin_y = ui
            .input(|i| i.pointer.press_origin().map_or(rect.center().y, |p| p.y));
        let start = app.engine.session().edit.zoom.waveform_zoom;
        ui.ctx()
            .data_mut(|d| d.insert_temp(id.with("waveform_zoom_drag"), WaveformZoomDrag { anchor_y: origin_y, start_zoom: start }));
    }

    let dragging = resp.dragged();

    if dragging {
        // Apply vertical travel from the press anchor: up = zoom in, down = zoom out.
        let st = ui
            .ctx()
            .data(|d| d.get_temp::<WaveformZoomDrag>(id.with("waveform_zoom_drag")))
            .unwrap_or_default();
        let now_y = ui
            .input(|i| {
                i.pointer
                    .interact_pos()
                    .unwrap_or(Pos2::new(rect.center().x, st.anchor_y))
                    .y
            });
        let dy = st.anchor_y - now_y;
        let fine = ui.input(|i| i.modifiers.command || i.modifiers.ctrl);
        let scale = if fine { WAVEFORM_ZOOM_FINE } else { 1.0 };
        let new_zoom = (st.start_zoom + dy * WAVEFORM_ZOOM_RATE * scale).clamp(WAVEFORM_ZOOM_MIN, WAVEFORM_ZOOM_MAX);
        if (new_zoom - st.start_zoom).abs() > 1e-4 {
            let _ = app.run("view.waveform_zoom", json!({"value": new_zoom}));
        }
        ui.ctx().set_cursor_icon(CursorIcon::ResizeVertical);
        ui.ctx()
            .data_mut(|d| d.insert_temp(id.with("waveform_zoom_drag"), st));
    } else if !resp.drag_started() {
        // Drag ended (or idle): release any staged state. A plain click steps the zoom in 2×.
        ui.ctx()
            .data_mut(|d| d.remove_temp::<WaveformZoomDrag>(id.with("waveform_zoom_drag")));
        if resp.clicked() {
            let _ = app.run("view.waveform_zoom", json!({"factor": 2.0}));
        }
    }

    // Concise English hover info: the two zoom shortcuts plus the fine (Ctrl) modifier.
    let zoom_in = crate::shortcuts::shortcut_label("Cmd+Alt+]", mac);
    let zoom_out = crate::shortcuts::shortcut_label("Cmd+Alt+[", mac);
    resp.on_hover_text(format!(
        "Waveform Zoom — drag handle up/down to set waveform magnitude (Ctrl = fine).\nZoom in: {zoom_in}    Zoom out: {zoom_out}"
    ));
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::{Services, SoundApp};
    use egui::{Event, Key, Modifiers, PointerButton, Pos2, RawInput, Rect, vec2};

    fn frame(ctx: &egui::Context, app: &mut SoundApp, modifiers: Modifiers, mut events: Vec<Event>) {
        events.insert(0, Event::ModifiersChanged(modifiers));
        let raw = RawInput { screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))), events, ..Default::default() };
        ctx.run_ui(raw, |ui| {
            app.logic(ui.ctx());
            super::show(app, ui);
        })
        .textures_delta
        .clear();
    }

    fn button(pos: Pos2, pressed: bool, modifiers: Modifiers) -> Event {
        Event::PointerButton { pos, button: PointerButton::Primary, pressed, modifiers }
    }

    /// Move pointer to `at`, press, drag incrementally to `to`, release, then settle.
    fn drag_to(ctx: &egui::Context, app: &mut SoundApp, from: Pos2, to: Pos2, modifiers: Modifiers) {
        frame(ctx, app, modifiers, vec![Event::PointerMoved(from)]);
        frame(ctx, app, modifiers, vec![button(from, true, modifiers)]);
        for i in 1..=4 {
            let t = i as f32 / 4.0;
            let p = pos2(from.x + (to.x - from.x) * t, from.y + (to.y - from.y) * t);
            frame(ctx, app, modifiers, vec![Event::PointerMoved(p)]);
        }
        frame(ctx, app, modifiers, vec![button(to, false, modifiers)]);
        frame(ctx, app, Modifiers::NONE, vec![]);
    }

    /// Move pointer to `at`, press, release without dragging.
    fn click(ctx: &egui::Context, app: &mut SoundApp, at: Pos2, modifiers: Modifiers) {
        frame(ctx, app, modifiers, vec![Event::PointerMoved(at)]);
        frame(ctx, app, modifiers, vec![button(at, true, modifiers)]);
        frame(ctx, app, modifiers, vec![button(at, false, modifiers)]);
        frame(ctx, app, Modifiers::NONE, vec![]);
    }

    fn zoom(app: &SoundApp) -> f32 {
        app.engine.session().edit.zoom.waveform_zoom
    }

    #[test]
    fn waveform_zoom_handle_drag_up_zooms_in_and_down_zooms_out() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        let start = zoom(&app);

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        // Widget rect is (0,0)-(30,22) from `allocate_exact_size`; interact at its center.
        let center = pos2(15.0, 11.0);

        // Drag up (smaller y = up = zoom in).
        drag_to(&ctx, &mut app, center, pos2(15.0, 1.0), Modifiers::NONE);
        assert!(zoom(&app) > start, "dragging the handle up must zoom in, got {}", zoom(&app));

        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        let start = zoom(&app);

        // Drag down (larger y = down = zoom out).
        drag_to(&ctx, &mut app, center, pos2(15.0, 21.0), Modifiers::NONE);
        assert!(zoom(&app) < start, "dragging the handle down must zoom out, got {}", zoom(&app));
    }

    #[test]
    fn waveform_zoom_handle_ctrl_is_fine_slow() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        let start = zoom(&app);

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        let center = pos2(15.0, 11.0);
        let far = pos2(15.0, 0.0); // 11 px up

        // Same drag distance: coarse vs fine (Ctrl).
        drag_to(&ctx, &mut app, center, far, Modifiers::NONE);
        let coarse = zoom(&app);

        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        drag_to(&ctx, &mut app, center, far, Modifiers::CTRL);
        let fine = zoom(&app);

        assert!((coarse - start).abs() > (fine - start).abs(), "Ctrl drag must change less than coarse drag (coarse={coarse}, fine={fine}, start={start})");
    }

    #[test]
    fn waveform_zoom_handle_plain_click_steps_in() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        let start = zoom(&app);

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        let center = pos2(15.0, 11.0);
        // Plain click without drag.
        click(&ctx, &mut app, center, Modifiers::NONE);
        assert!((zoom(&app) - (start * 2.0)).abs() < 1e-4, "plain click must step zoom in 2×, got {}", zoom(&app));
    }

    #[test]
    fn waveform_zoom_handle_stays_in_engine_clamp() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.waveform_zoom", json!({"value": 0.25})).unwrap();

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        let center = pos2(15.0, 11.0);
        // Drag far up past the max clamp.
        drag_to(&ctx, &mut app, center, pos2(15.0, -9000.0), Modifiers::NONE);
        let z = zoom(&app);
        assert!((WAVEFORM_ZOOM_MIN..=WAVEFORM_ZOOM_MAX).contains(&z), "zoom must stay clamped, got {z}");
        let _ = Key::Escape;
    }
}
