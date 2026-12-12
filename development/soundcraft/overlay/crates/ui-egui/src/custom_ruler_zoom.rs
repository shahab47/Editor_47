//! Studio One–style unified 2D timeline navigation by clicking and dragging on any timebase ruler:
//! - Pins the clicked **timeline timestamp** (e.g. minute 2:00) directly under the freely moving
//!   mouse cursor — the OS cursor is never trapped on screen, while the grabbed timestamp stays
//!   locked under the pointer throughout simultaneous panning and zooming.
//! - Dragging left pulls the timeline left (moving forward toward the end of the project); dragging
//!   right pulls the timeline right (moving backward toward the start).
//! - Dragging down zooms in horizontally; dragging up zooms out horizontally (+20% sensitivity).
//! - Distinct Windows-native cursor feedback per state:
//!   - Hovering (ready to click & place the playhead/trigger): normal arrow (`Default`).
//!   - Dragging horizontally (transferring/panning across the timeline): Hand (`PointingHand` / `IDC_HAND`).
//!   - Dragging vertically (zooming in/out): vertical resize arrows (`ResizeVertical` / `IDC_SIZENS`).
//! - Plain clicks (below the drag slop threshold) locate the playhead normally.

use crate::SoundApp;
use serde_json::json;

/// Pixels a ruler drag has to move before it counts as navigation rather than a click.
const RULER_DRAG_SLOP: f32 = 4.0;
/// How far one point of vertical drag zooms (exponent per point; +20% over the initial 0.012 rate).
const RULER_ZOOM_RATE: f64 = 0.0144;
/// Clamp bounds matching `soundcraft_engine::cmd::view` (`MIN_SPP..=MAX_SPP`).
const MIN_SPP: f64 = 0.25;
const MAX_SPP: f64 = 1_000_000.0;

#[derive(Clone, Copy, Default, PartialEq, Eq)]
enum DragCursor {
    #[default]
    Pan,
    Zoom,
}

#[derive(Clone, Default)]
struct RulerNavState {
    active: bool,
    /// Timeline position (in samples) grabbed when the mouse button went down.
    anchor_sample: f64,
    cursor: DragCursor,
}

/// Returns `true` once pointer displacement from the press origin exceeds the click slop threshold.
pub fn past_drag_slop(delta: egui::Vec2) -> bool {
    delta.x.abs().max(delta.y.abs()) >= RULER_DRAG_SLOP
}

/// The zoom factor for `dy` points of downward drag: down (>0) zooms in, up (<0) zooms out.
pub fn zoom_factor(dy: f32) -> f64 {
    (f64::from(dy) * RULER_ZOOM_RATE).exp()
}

/// Computes `(new_spp, new_scroll, updated_anchor)` so that `anchor_sample` stays glued directly
/// under `cursor_x_px` as the user simultaneously zooms (`dy`) and pans (`cursor_x_px`).
/// If clamping `scroll` at `0` (start of timeline) occurs, `anchor_sample` re-anchors smoothly so
/// reversing direction has zero dead-zone.
pub fn step_navigation(anchor_sample: f64, current_spp: f64, dy: f32, cursor_x_px: f64) -> (f64, i64, f64) {
    let new_spp = if dy != 0.0 {
        (current_spp / zoom_factor(dy)).clamp(MIN_SPP, MAX_SPP)
    } else {
        current_spp.clamp(MIN_SPP, MAX_SPP)
    };
    let raw_scroll = anchor_sample - cursor_x_px * new_spp;
    if raw_scroll < 0.0 {
        (new_spp, 0, (cursor_x_px * new_spp).max(0.0))
    } else {
        let scroll = soundcraft_time::to_samples(raw_scroll).clamp(0, soundcraft_time::MAX_POSITION);
        (new_spp, scroll, anchor_sample)
    }
}

/// Handles a click-and-drag gesture on a timebase ruler:
/// - Hovering leaves the default arrow cursor so clicking to place the playhead/trigger feels clear.
/// - Dragging past slop pins the grabbed timestamp under the pointer, zooming vertically and
///   panning horizontally with distinct cursor icons (Hand when panning, vertical arrows when zooming).
/// - Returns `true` while navigating (and on release of a navigation drag) so the caller leaves the
///   playhead alone; returns `false` on plain clicks so locating works as usual.
pub fn handle_drag(app: &mut SoundApp, ui: &egui::Ui, resp: &egui::Response, tl: egui::Rect) -> bool {
    let key = resp.id.with("custom_ruler_time_pin");
    let (origin, now) = ui.input(|i| (i.pointer.press_origin(), i.pointer.interact_pos()));

    if resp.drag_started() {
        let z = &app.engine.session().edit.zoom;
        let start_x = f64::from(origin.or(now).map_or(tl.min.x, |p| p.x) - tl.min.x);
        let anchor_sample = (z.scroll as f64 + start_x * z.samples_per_px).max(0.0);
        ui.ctx().data_mut(|d| d.insert_temp(key, RulerNavState { active: false, anchor_sample, cursor: DragCursor::Pan }));
    }

    if !resp.dragged() {
        if let Some(state) = ui.ctx().data_mut(|d| d.remove_temp::<RulerNavState>(key))
            && state.active
        {
            return true;
        }
        return false;
    }

    let mut state = ui.ctx().data(|d| d.get_temp::<RulerNavState>(key)).unwrap_or_default();
    if !state.active {
        if let (Some(o), Some(n)) = (origin, now)
            && past_drag_slop(n - o)
        {
            state.active = true;
            state.cursor = if (n.y - o.y).abs() > (n.x - o.x).abs() * 1.25 { DragCursor::Zoom } else { DragCursor::Pan };
        } else {
            ui.ctx().data_mut(|d| d.insert_temp(key, state));
            return true;
        }
    }

    let delta = resp.drag_delta();
    if delta.y.abs() > delta.x.abs() * 1.25 && delta.y.abs() >= 1.0 {
        state.cursor = DragCursor::Zoom;
    } else if delta.x.abs() > delta.y.abs() * 1.25 && delta.x.abs() >= 1.0 {
        state.cursor = DragCursor::Pan;
    }

    if let Some(pos) = now
        && (delta.x != 0.0 || delta.y != 0.0)
    {
        let current_spp = app.engine.session().edit.zoom.samples_per_px;
        let cursor_x_px = f64::from(pos.x - tl.min.x);
        let (new_spp, new_scroll, next_anchor) = step_navigation(state.anchor_sample, current_spp, delta.y, cursor_x_px);
        state.anchor_sample = next_anchor;
        if delta.y != 0.0 {
            let _ = app.run("view.zoom_set", json!({"samples_per_px": new_spp}));
        }
        let _ = app.run("view.scroll", json!({"to": new_scroll}));
    }

    let icon = match state.cursor {
        DragCursor::Pan => egui::CursorIcon::PointingHand,
        DragCursor::Zoom => egui::CursorIcon::ResizeVertical,
    };
    ui.ctx().set_cursor_icon(icon);
    ui.ctx().data_mut(|d| d.insert_temp(key, state));
    true
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;

    #[test]
    fn custom_ruler_slop_and_zoom_sensitivity() {
        assert!(!past_drag_slop(egui::vec2(1.0, 2.0)), "too small to count as a drag");
        assert!(past_drag_slop(egui::vec2(0.0, 5.0)));
        assert!(past_drag_slop(egui::vec2(-5.0, 0.0)));
        assert!(zoom_factor(20.0) > (20.0_f64 * 0.012).exp(), "20% stronger than original 0.012 rate");
        assert!(zoom_factor(-20.0) < 1.0, "dragging up zooms out");
        assert!((zoom_factor(10.0) * zoom_factor(-10.0) - 1.0).abs() < 1e-9, "down then up returns to the same zoom");
    }

    #[test]
    fn custom_ruler_pins_grabbed_timestamp_under_pointer_during_pan_and_zoom() {
        // User grabs sample 80_000 (at scroll=50_000, spp=100, x=300px).
        let anchor = 80_000.0;

        // Dragging mouse left from x=300 to x=180 (panning forward toward end of podcast):
        let (spp1, scroll1, a1) = step_navigation(anchor, 100.0, 0.0, 180.0);
        assert_eq!(spp1, 100.0);
        assert_eq!(scroll1, 62_000, "pulling left scrolls forward in time");
        assert!((scroll1 as f64 + 180.0 * spp1 - anchor).abs() < 1.0, "grabbed timestamp stays under pointer");

        // Now zoom in (dy=+40) while sliding mouse right to x=260:
        let (spp2, scroll2, a2) = step_navigation(a1, spp1, 40.0, 260.0);
        assert!(spp2 < spp1, "dragging down zooms in");
        assert!((scroll2 as f64 + 260.0 * spp2 - anchor).abs() < 2.0, "grabbed timestamp stays locked under pointer after zoom+pan");
        assert_eq!(a2, anchor);

        // Pulling right past start of timeline clamps cleanly to 0 and re-anchors without dead-zone:
        let (_, scroll3, a3) = step_navigation(a2, 100.0, 0.0, 1200.0);
        assert_eq!(scroll3, 0);
        assert!((a3 - 120_000.0).abs() < 1.0);
    }
}
