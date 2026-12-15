//! Studio One-style 2D time-pinned vertical ruler drag zoom for FilmCraft 47 Timeline.
//! Clicking on the timeline ruler and dragging down zooms in, dragging up zooms out,
//! keeping the clicked timeline timestamp anchored cleanly under the cursor X coordinate.

use craft::timeline::ui::{TimeAxis, TimelineEdit, TimelineRow};
use craft::timeline::{TimeView, Tick};
use egui::Rect;

use crate::FilmcraftApp;

const DRAG_ACTIVATION_PX: f32 = 4.5;
const ZOOM_SENSITIVITY: f64 = 0.0135;

#[derive(Clone, Copy, Debug)]
struct RulerZoomState {
    anchor_time_s: f64,
    anchor_rel_x: f64,
    start_pps: f64,
    origin_y: f32,
    active: bool,
}

pub fn zoom_pps(start_pps: f64, dy: f32) -> f64 {
    let delta = f64::from(dy).clamp(-450.0, 450.0);
    let factor = (delta * ZOOM_SENSITIVITY).exp();
    (start_pps * factor).clamp(TimeView::MIN_ZOOM, TimeView::MAX_ZOOM)
}

pub fn anchored_start_seconds(anchor_time_s: f64, anchor_rel_x: f64, new_pps: f64) -> f64 {
    (anchor_time_s - anchor_rel_x / new_pps.max(TimeView::MIN_ZOOM)).max(0.0)
}

fn ruler_hit_rect(rect: Rect, rows: &[TimelineRow], header_w: f32) -> Option<Rect> {
    let lane_left = rows.first().map_or(rect.left() + header_w, |r| r.lane_left);
    let top_row_y = rows
        .iter()
        .map(|r| r.visible.top().min(r.rect.top()))
        .reduce(f32::min)
        .unwrap_or(rect.top() + 56.0);
    let bottom = top_row_y.max(rect.top() + 28.0).min(rect.bottom());
    let hit = Rect::from_min_max(egui::pos2(lane_left, rect.top() + 24.0), egui::pos2(rect.right(), bottom));
    (hit.width() > 20.0 && hit.height() > 8.0).then_some(hit)
}

pub(crate) fn handle_ruler_drag_zoom(
    app: &mut FilmcraftApp,
    ui: &egui::Ui,
    rect: Rect,
    axis: Option<TimeAxis>,
    edits: &mut Vec<TimelineEdit>,
) {
    let Some(axis) = axis else { return };
    let Some(ruler_rect) = ruler_hit_rect(rect, &app.tl.rows, app.ui.timeline.header_w) else {
        return;
    };
    let state_id = egui::Id::unique("editor47_fc_ruler_zoom_drag");
    let ctx = ui.ctx();

    let (primary_pressed, primary_down, pos_opt) = ctx.input(|i| (i.pointer.primary_pressed(), i.pointer.primary_down(), i.pointer.interact_pos()));

    if primary_pressed
        && let Some(pos) = pos_opt
        && ruler_rect.contains(pos)
    {
        let rel_x = f64::from((pos.x - ruler_rect.left()).max(0.0));
        let anchor_t = axis.tick_at(pos.x, ruler_rect.left()).max(Tick::ZERO).seconds();
        ctx.data_mut(|d| {
            d.insert_temp(
                state_id,
                RulerZoomState {
                    anchor_time_s: anchor_t,
                    anchor_rel_x: rel_x,
                    start_pps: app.ui.timeline.time.points_per_second.max(TimeView::MIN_ZOOM),
                    origin_y: pos.y,
                    active: false,
                },
            );
        });
    }

    if !primary_down {
        ctx.data_mut(|d| d.remove::<RulerZoomState>(state_id));
        return;
    }

    let Some(mut st) = ctx.data(|d| d.get_temp::<RulerZoomState>(state_id)) else {
        return;
    };
    let Some(pos) = pos_opt else { return };
    let dy = pos.y - st.origin_y;
    if !st.active && dy.abs() >= DRAG_ACTIVATION_PX {
        st.active = true;
    }

    if st.active {
        let new_pps = zoom_pps(st.start_pps, dy);
        let new_start = anchored_start_seconds(st.anchor_time_s, st.anchor_rel_x, new_pps);
        app.ui.timeline.time.points_per_second = new_pps;
        app.ui.timeline.time.start = Tick::from_seconds_f64(new_start);
        app.ui.timeline.fit_empty = None;
        ctx.set_cursor_icon(egui::CursorIcon::ResizeVertical);
        ctx.request_repaint();

        // Keep vertical ruler zoom clean without jumping the playhead mid-drag.
        edits.retain(|e| !matches!(e, TimelineEdit::Playhead(_)));
    }
    ctx.data_mut(|d| d.insert_temp(state_id, st));
}

#[cfg(test)]
mod tests {
    use craft::timeline::TimeView;

    use super::{anchored_start_seconds, zoom_pps};

    #[test]
    fn vertical_drag_down_zooms_in_and_preserves_anchor() {
        let start_pps = 40.0;
        let anchor_t = 12.5;
        let rel_x = 200.0;

        let in_pps = zoom_pps(start_pps, 80.0);
        assert!(in_pps > start_pps);
        let start_s = anchored_start_seconds(anchor_t, rel_x, in_pps);
        let projected_t = start_s + rel_x / in_pps;
        assert!((projected_t - anchor_t).abs() < 1e-6);

        let out_pps = zoom_pps(start_pps, -80.0);
        assert!(out_pps < start_pps);
    }

    #[test]
    fn zoom_is_clamped_to_craft_bounds() {
        assert!((zoom_pps(TimeView::MAX_ZOOM, 500.0) - TimeView::MAX_ZOOM).abs() < 1e-6);
        assert!((zoom_pps(TimeView::MIN_ZOOM, -500.0) - TimeView::MIN_ZOOM).abs() < 1e-6);
    }
}
