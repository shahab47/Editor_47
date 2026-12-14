//! Waveform Zoom toolbar handle.
//!
//! Works like the edit-window Clip Gain Info handle:
//! - **Click** the Waveform Zoom button to open/toggle a floating vertical Clip-Gain-style fader
//!   handle (`0.25×..=64.0×` logarithmic scale with a `1.0×` unity tick mark and live readout).
//! - **Click-and-drag directly** on the toolbar button OR inside the open fader popup: drag up to
//!   zoom in, drag down to zoom out; hold `Ctrl`/`Cmd` for fine slow control; `Alt`-click or
//!   double-click the fader to reset to `1.0×`.

use crate::SoundApp;
use egui::{
    Align2, Area, Color32, CursorIcon, Id, LayerId, Order, Painter, Pos2, Rect, Sense, Stroke,
    StrokeKind, pos2, vec2,
};
use serde_json::json;

/// Fader travel in points, matching a compact vertical Clip Gain handle.
const WAVEFORM_ZOOM_FADER_TRAVEL: f32 = 160.0;
/// Drag sensitivity scale while `Ctrl`/`Cmd` is held (fine/slow adjustment).
const WAVEFORM_ZOOM_FINE: f32 = 0.15;
/// Engine clamp for `view.waveform_zoom` (kept in sync with `crates/engine/src/cmd/view.rs`).
const WAVEFORM_ZOOM_MIN: f32 = 0.25;
const WAVEFORM_ZOOM_MAX: f32 = 64.0;
/// Panel horizontal half-width around the fader track center.
const PANEL_HALF_W: f32 = 25.0;
/// Header height inside the fader panel for the numeric `×` readout.
const PANEL_HEADER_H: f32 = 24.0;
/// Bottom padding below the fader track inside the panel.
const PANEL_BOTTOM_PAD: f32 = 10.0;

/// Button size for the Waveform Zoom handle.
const SIZE: egui::Vec2 = vec2(30.0, 22.0);

/// Staged state for one in-progress vertical handle drag (on button or inside popup).
#[derive(Clone, Copy, Default)]
struct ZoomFaderDrag {
    anchor_y: f32,
    start_pos: f32,
}

/// Maps `zoom` (`0.25..=64.0`) logarithmically to normalized fader position `0.0..=1.0`.
/// `0.25×` -> `0.0`, `1.0×` -> `0.25`, `4.0×` -> `0.50`, `16.0×` -> `0.75`, `64.0×` -> `1.0`.
pub(crate) fn zoom_to_pos(zoom: f32) -> f32 {
    let clamped = zoom.clamp(WAVEFORM_ZOOM_MIN, WAVEFORM_ZOOM_MAX);
    ((clamped / WAVEFORM_ZOOM_MIN).log2() / 8.0).clamp(0.0, 1.0)
}

/// Inverse of [`zoom_to_pos`]: maps normalized fader position `0.0..=1.0` back to `0.25..=64.0`.
pub(crate) fn pos_to_zoom(pos: f32) -> f32 {
    (WAVEFORM_ZOOM_MIN * 2.0_f32.powf(pos.clamp(0.0, 1.0) * 8.0))
        .clamp(WAVEFORM_ZOOM_MIN, WAVEFORM_ZOOM_MAX)
}

fn format_zoom_label(zoom: f32) -> String {
    if zoom >= 10.0 {
        format!("{zoom:.1}×")
    } else {
        format!("{zoom:.2}×")
    }
}

/// Compute the floating fader panel rect anchored cleanly below (or above if near bottom edge)
/// the toolbar `anchor_rect`, clamped inside the current content rect so it stays fully visible.
fn popup_geometry(ctx: &egui::Context, anchor_rect: Rect) -> (Rect, Rect) {
    let screen = ctx.content_rect();
    let panel_w = PANEL_HALF_W * 2.0;
    let panel_h = PANEL_HEADER_H + WAVEFORM_ZOOM_FADER_TRAVEL + PANEL_BOTTOM_PAD;

    let min_x = (screen.min.x + 4.0).min((screen.max.x - panel_w - 4.0).max(screen.min.x));
    let max_x = (screen.max.x - panel_w - 4.0).max(min_x);
    let panel_x = (anchor_rect.center().x - PANEL_HALF_W).clamp(min_x, max_x);

    let below_y = anchor_rect.max.y + 4.0;
    let above_y = anchor_rect.min.y - panel_h - 4.0;
    let panel_y = if below_y + panel_h <= screen.max.y - 4.0 || above_y < screen.min.y + 4.0 {
        below_y.min((screen.max.y - panel_h - 4.0).max(screen.min.y + 4.0))
    } else {
        above_y.max(screen.min.y + 4.0)
    };

    let panel = Rect::from_min_size(pos2(panel_x, panel_y), vec2(panel_w, panel_h));
    let track_cx = panel.center().x;
    let track_top = panel.min.y + PANEL_HEADER_H;
    let track = Rect::from_min_max(
        pos2(track_cx - 2.0, track_top),
        pos2(track_cx + 2.0, track_top + WAVEFORM_ZOOM_FADER_TRAVEL),
    );
    (panel, track)
}

/// Paints the Clip-Gain-style vertical fader handle inside `panel` / `track` at `pos` (`0.0..=1.0`).
fn paint_zoom_fader(painter: &Painter, panel: Rect, track: Rect, pos: f32) {
    let t = crate::theme::Tokens::current();
    painter.rect(
        panel,
        3.0,
        Color32::from_rgb(38, 38, 40),
        Stroke::new(1.0, Color32::from_rgb(10, 10, 10)),
        StrokeKind::Inside,
    );
    painter.rect_filled(track, 2.0, t.fader_track);

    // 1.0× unity tick mark on the left side of the groove, mirroring Clip Gain's 0.0 dB tick mark.
    let unity_y = track.max.y - WAVEFORM_ZOOM_FADER_TRAVEL * zoom_to_pos(1.0);
    painter.line_segment(
        [pos2(track.min.x - 8.0, unity_y), pos2(track.min.x - 2.0, unity_y)],
        Stroke::new(1.0, Color32::from_rgb(150, 150, 150)),
    );

    let cap_y = track.max.y - WAVEFORM_ZOOM_FADER_TRAVEL * pos.clamp(0.0, 1.0);
    let cap = Rect::from_center_size(pos2(track.center().x, cap_y), vec2(22.0, 9.0));
    painter.rect(
        cap,
        2.0,
        Color32::from_rgb(210, 210, 210),
        Stroke::new(1.0, Color32::from_rgb(20, 20, 20)),
        StrokeKind::Inside,
    );

    let zoom = pos_to_zoom(pos);
    painter.text(
        pos2(panel.center().x, panel.min.y + 12.0),
        Align2::CENTER_CENTER,
        format_zoom_label(zoom),
        crate::theme::regular(10.5),
        t.counter_text,
    );
}

fn apply_zoom(app: &mut SoundApp, zoom: f32) {
    let _ = app.run(
        "view.waveform_zoom",
        json!({"value": zoom.clamp(WAVEFORM_ZOOM_MIN, WAVEFORM_ZOOM_MAX)}),
    );
}

fn run_popup_area(
    app: &mut SoundApp,
    ctx: &egui::Context,
    btn_id: Id,
    anchor_rect: Rect,
    opened_this_frame: bool,
) {
    let open_id = btn_id.with("zoom_popup_open");
    let popup_drag_id = btn_id.with("zoom_popup_drag");
    let (panel, track) = popup_geometry(ctx, anchor_rect);
    let mut should_close = ctx.input(|i| i.key_pressed(egui::Key::Escape));

    let area_resp = Area::new(btn_id.with("zoom_popup_area"))
        .order(Order::Foreground)
        .fixed_pos(panel.min)
        .show(ctx, |ui| {
            let (local_panel, resp) =
                ui.allocate_exact_size(panel.size(), Sense::click_and_drag());
            // Shift `track` by any subtle offset if egui shifted layout, though fixed_pos matches `panel.min`.
            let delta = local_panel.min - panel.min;
            let local_track = track.translate(delta);
            let cur_zoom = app.engine.session().edit.zoom.waveform_zoom;
            let cur_pos = zoom_to_pos(cur_zoom);

            if resp.drag_started() {
                let origin_y = ui.input(|i| {
                    i.pointer
                        .press_origin()
                        .map_or(local_track.center().y, |p| p.y)
                });
                ui.ctx().data_mut(|d| {
                    d.insert_temp(
                        popup_drag_id,
                        ZoomFaderDrag { anchor_y: origin_y, start_pos: cur_pos },
                    );
                });
            }

            let mut shown_pos = cur_pos;
            if resp.dragged() {
                let st = ui
                    .ctx()
                    .data(|d| d.get_temp::<ZoomFaderDrag>(popup_drag_id))
                    .unwrap_or(ZoomFaderDrag { anchor_y: local_track.center().y, start_pos: cur_pos });
                let now_y = ui.input(|i| {
                    i.pointer
                        .interact_pos()
                        .unwrap_or(pos2(local_track.center().x, st.anchor_y))
                        .y
                });
                let dy = st.anchor_y - now_y;
                let fine = ui.input(|i| i.modifiers.command || i.modifiers.ctrl);
                let scale = if fine { WAVEFORM_ZOOM_FINE } else { 1.0 };
                let new_pos = (st.start_pos + dy / WAVEFORM_ZOOM_FADER_TRAVEL * scale).clamp(0.0, 1.0);
                shown_pos = new_pos;
                let new_zoom = pos_to_zoom(new_pos);
                if (new_zoom - cur_zoom).abs() > 1e-4 {
                    apply_zoom(app, new_zoom);
                }
                ui.ctx().set_cursor_icon(CursorIcon::ResizeVertical);
                ui.ctx().data_mut(|d| d.insert_temp(popup_drag_id, st));
            } else {
                ui.ctx().data_mut(|d| d.remove_temp::<ZoomFaderDrag>(popup_drag_id));
                let alt = ui.input(|i| i.modifiers.alt);
                if resp.double_clicked() || (resp.clicked() && alt) {
                    apply_zoom(app, 1.0);
                    shown_pos = zoom_to_pos(1.0);
                } else if resp.clicked()
                    && let Some(p) = resp.interact_pointer_pos()
                {
                    let new_pos = ((local_track.max.y - p.y) / WAVEFORM_ZOOM_FADER_TRAVEL).clamp(0.0, 1.0);
                    shown_pos = new_pos;
                    apply_zoom(app, pos_to_zoom(new_pos));
                }
                if resp.hovered() {
                    let wheel = ui.input(|i| i.smooth_scroll_delta.y);
                    if wheel.abs() > 0.1 {
                        let new_pos = (cur_pos + wheel * 0.0025).clamp(0.0, 1.0);
                        shown_pos = new_pos;
                        apply_zoom(app, pos_to_zoom(new_pos));
                    }
                    ui.ctx().set_cursor_icon(CursorIcon::ResizeVertical);
                }
            }

            paint_zoom_fader(ui.painter(), local_panel, local_track, shown_pos);
        });

    if !opened_this_frame {
        let clicked_outside = ctx.input(|i| {
            i.pointer.any_pressed()
                && i.pointer.interact_pos().is_some_and(|p| {
                    !area_resp.response.rect.contains(p) && !anchor_rect.contains(p)
                })
        });
        if clicked_outside {
            should_close = true;
        }
    }

    if should_close {
        ctx.data_mut(|d| d.insert_temp(open_id, false));
    }
}

/// Paints the Waveform Zoom button with a drag handle, interactive Clip-Gain-style vertical
/// fader popup on click, and live handle feedback during vertical drags.
pub fn show(app: &mut SoundApp, ui: &mut egui::Ui) {
    let t = crate::theme::Tokens::current();
    let mac = ui.ctx().os() == egui::os::OperatingSystem::Mac;
    let (rect, resp) = ui.allocate_exact_size(SIZE, Sense::click_and_drag());
    let id = resp.id;
    let open_id = id.with("zoom_popup_open");
    let drag_id = id.with("waveform_zoom_drag");
    let mut popup_open: bool = ui.ctx().data(|d| d.get_temp(open_id)).unwrap_or(false);

    resp.widget_info(|| {
        egui::WidgetInfo::labeled(egui::Role::Slider, ui.is_enabled(), "Waveform Zoom")
    });

    // Button face: accent border when popup handle is open so active state is clear.
    let fill = if popup_open || resp.hovered() {
        t.button_hi
    } else {
        t.button
    };
    let border = if popup_open {
        Stroke::new(1.0, t.accent)
    } else {
        Stroke::new(1.0, t.button_border)
    };
    ui.painter().rect_filled(rect, 2.0, fill);
    ui.painter()
        .rect_stroke(rect, 2.0, border, StrokeKind::Inside);

    // Waveform icon.
    let s = SIZE.y.min(SIZE.x) * 0.72;
    crate::icons::draw(
        ui.painter(),
        Rect::from_center_size(rect.center(), vec2(s, s)),
        "wave",
        if popup_open { t.accent } else { t.text },
    );

    // Drag-handle hint: two short horizontal lines (draggable up/down).
    let gw = SIZE.x * 0.5;
    let gy0 = rect.center().y + SIZE.y * 0.2;
    let gy1 = rect.center().y + SIZE.y * 0.4;
    let gx = rect.center().x - gw * 0.5;
    let gstroke = Stroke::new(1.5, t.text_dim);
    ui.painter()
        .line_segment([pos2(gx, gy0), pos2(gx + gw, gy0)], gstroke);
    ui.painter()
        .line_segment([pos2(gx, gy1), pos2(gx + gw, gy1)], gstroke);

    let cur_zoom = app.engine.session().edit.zoom.waveform_zoom;
    let cur_pos = zoom_to_pos(cur_zoom);

    if resp.drag_started() {
        let origin_y = ui
            .input(|i| i.pointer.press_origin().map_or(rect.center().y, |p| p.y));
        ui.ctx().data_mut(|d| {
            d.insert_temp(
                drag_id,
                ZoomFaderDrag {
                    anchor_y: origin_y,
                    start_pos: cur_pos,
                },
            );
        });
    }

    let dragging = resp.dragged();
    let mut opened_this_frame = false;

    if dragging {
        let st = ui
            .ctx()
            .data(|d| d.get_temp::<ZoomFaderDrag>(drag_id))
            .unwrap_or(ZoomFaderDrag {
                anchor_y: rect.center().y,
                start_pos: cur_pos,
            });
        let now_y = ui.input(|i| {
            i.pointer
                .interact_pos()
                .unwrap_or(Pos2::new(rect.center().x, st.anchor_y))
                .y
        });
        let dy = st.anchor_y - now_y;
        let fine = ui.input(|i| i.modifiers.command || i.modifiers.ctrl);
        let scale = if fine { WAVEFORM_ZOOM_FINE } else { 1.0 };
        let new_pos = (st.start_pos + dy / WAVEFORM_ZOOM_FADER_TRAVEL * scale).clamp(0.0, 1.0);
        let new_zoom = pos_to_zoom(new_pos);
        if (new_zoom - cur_zoom).abs() > 1e-4 {
            apply_zoom(app, new_zoom);
        }
        ui.ctx().set_cursor_icon(CursorIcon::ResizeVertical);
        ui.ctx().data_mut(|d| d.insert_temp(drag_id, st));

        // Paint the Clip-Gain-style vertical fader handle live while dragging the button directly.
        let (panel, track) = popup_geometry(ui.ctx(), rect);
        let p = ui.ctx().layer_painter(LayerId::new(
            Order::Tooltip,
            Id::unique("waveform_zoom_fader_drag_overlay"),
        ));
        paint_zoom_fader(&p, panel, track, new_pos);
    } else if !resp.drag_started() {
        ui.ctx().data_mut(|d| d.remove_temp::<ZoomFaderDrag>(drag_id));
        if resp.clicked() {
            let alt = ui.input(|i| i.modifiers.alt);
            if alt {
                apply_zoom(app, 1.0);
            } else {
                popup_open = !popup_open;
                opened_this_frame = popup_open;
                ui.ctx().data_mut(|d| d.insert_temp(open_id, popup_open));
            }
        }
    }

    if popup_open && !dragging {
        run_popup_area(app, ui.ctx(), id, rect, opened_this_frame);
    }

    if !dragging && !popup_open {
        let zoom_in = crate::shortcuts::shortcut_label("Cmd+Alt+]", mac);
        let zoom_out = crate::shortcuts::shortcut_label("Cmd+Alt+[", mac);
        resp.on_hover_text(format!(
            "Waveform Zoom — click to open fader handle or drag up/down (Ctrl = fine, Alt+click = 1.0×).\nZoom in: {zoom_in}    Zoom out: {zoom_out}"
        ));
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::{Services, SoundApp};
    use egui::{Event, Key, Modifiers, PointerButton, Pos2, RawInput, Rect, vec2};

    fn frame(ctx: &egui::Context, app: &mut SoundApp, modifiers: Modifiers, mut events: Vec<Event>) {
        events.insert(0, Event::ModifiersChanged(modifiers));
        let raw = RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))),
            events,
            ..Default::default()
        };
        ctx.run_ui(raw, |ui| {
            app.logic(ui.ctx());
            super::show(app, ui);
        })
        .textures_delta
        .clear();
    }

    fn button(pos: Pos2, pressed: bool, modifiers: Modifiers) -> Event {
        Event::PointerButton {
            pos,
            button: PointerButton::Primary,
            pressed,
            modifiers,
        }
    }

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
        let center = pos2(15.0, 11.0);

        drag_to(&ctx, &mut app, center, pos2(15.0, 1.0), Modifiers::NONE);
        assert!(zoom(&app) > start, "dragging the handle up must zoom in, got {}", zoom(&app));

        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        let start = zoom(&app);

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
        let far = pos2(15.0, 0.0);

        drag_to(&ctx, &mut app, center, far, Modifiers::NONE);
        let coarse = zoom(&app);

        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        drag_to(&ctx, &mut app, center, far, Modifiers::CTRL);
        let fine = zoom(&app);

        assert!(
            (coarse - start).abs() > (fine - start).abs(),
            "Ctrl drag must change less than coarse drag (coarse={coarse}, fine={fine}, start={start})"
        );
    }

    #[test]
    fn waveform_zoom_handle_click_opens_clip_gain_style_fader_popup_and_drags_zoom() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.waveform_zoom", json!({"value": 2.0})).unwrap();
        let start = zoom(&app);

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        let btn_center = pos2(15.0, 11.0);

        // Plain click opens the floating vertical fader handle below the icon.
        click(&ctx, &mut app, btn_center, Modifiers::NONE);
        assert!((zoom(&app) - start).abs() < 1e-4, "opening the popup handle must keep current zoom");

        // Locate the opened track center and drag up inside the popup to zoom in.
        let btn_rect = Rect::from_min_size(Pos2::ZERO, SIZE);
        let (_panel, track) = popup_geometry(&ctx, btn_rect);
        let track_mid = track.center();
        drag_to(&ctx, &mut app, track_mid, pos2(track_mid.x, track_mid.y - 40.0), Modifiers::NONE);
        assert!(zoom(&app) > start * 1.3, "dragging inside opened popup fader must zoom in, got {}", zoom(&app));

        // Escape closes the popup cleanly.
        frame(
            &ctx,
            &mut app,
            Modifiers::NONE,
            vec![
                Event::Key { key: Key::Escape, physical_key: None, pressed: true, repeat: false, modifiers: Modifiers::NONE },
                Event::Key { key: Key::Escape, physical_key: None, pressed: false, repeat: false, modifiers: Modifiers::NONE },
            ],
        );
    }

    #[test]
    fn waveform_zoom_handle_stays_in_engine_clamp() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.waveform_zoom", json!({"value": 0.25})).unwrap();

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        let center = pos2(15.0, 11.0);
        drag_to(&ctx, &mut app, center, pos2(15.0, -9000.0), Modifiers::NONE);
        let z = zoom(&app);
        assert!((WAVEFORM_ZOOM_MIN..=WAVEFORM_ZOOM_MAX).contains(&z), "zoom must stay clamped, got {z}");
    }
}
