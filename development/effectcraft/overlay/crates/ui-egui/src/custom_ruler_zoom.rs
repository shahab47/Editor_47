//! Studio One-style 2D time-pinned vertical ruler drag zoom for EffectCraft 47 Timeline.
//! Vertical dragging on the timeline ruler zooms in/out while anchoring the clicked timestamp
//! cleanly under the cursor X position; horizontal ruler drags preserve native CTI scrubbing.

use effectcraft_engine::project::Comp;
use egui::Rect;

use crate::EffectcraftApp;
use crate::panels::timeline::set_zoom;

const DRAG_ACTIVATION_PX: f32 = 4.5;
const ZOOM_SENSITIVITY: f64 = 0.0135;
const MAX_PPS: f64 = 4000.0;

#[derive(Clone, Copy, Debug)]
struct EcRulerZoomState {
    anchor_time_s: f64,
    anchor_rel_x: f64,
    start_pps: f64,
    origin_pos: egui::Pos2,
    active: bool,
}

fn state_id() -> egui::Id {
    egui::Id::unique("editor47_ec_ruler_zoom_drag")
}

pub fn zoom_pps(start_pps: f64, fit_pps: f64, dy: f32) -> f64 {
    let delta = f64::from(dy).clamp(-450.0, 450.0);
    let factor = (delta * ZOOM_SENSITIVITY).exp();
    (start_pps * factor).clamp(fit_pps, MAX_PPS.max(fit_pps))
}

pub fn anchored_start_seconds(anchor_time_s: f64, anchor_rel_x: f64, new_pps: f64, comp_duration_s: f64) -> f64 {
    (anchor_time_s - anchor_rel_x / new_pps.max(1e-6)).clamp(0.0, comp_duration_s)
}

pub fn is_vertical_zooming(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<EcRulerZoomState>(state_id())).is_some_and(|st| st.active)
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn handle_ruler_drag_zoom(
    app: &mut EffectcraftApp,
    ui: &egui::Ui,
    ruler_rect: Rect,
    graph_x0: f32,
    pps: f64,
    fit_pps: f64,
    comp: &Comp,
    time_at_x: impl FnOnce(f32) -> f64,
) {
    let ctx = ui.ctx();
    let id = state_id();

    let (primary_pressed, primary_down, pos_opt) = ctx.input(|i| (i.pointer.primary_pressed(), i.pointer.primary_down(), i.pointer.interact_pos()));

    if primary_pressed
        && let Some(pos) = pos_opt
        && ruler_rect.contains(pos)
    {
        let rel_x = f64::from((pos.x - graph_x0 - 6.0).max(0.0));
        let anchor_t = time_at_x(pos.x).clamp(0.0, comp.duration.seconds());
        ctx.data_mut(|d| {
            d.insert_temp(
                id,
                EcRulerZoomState {
                    anchor_time_s: anchor_t,
                    anchor_rel_x: rel_x,
                    start_pps: pps.max(fit_pps),
                    origin_pos: pos,
                    active: false,
                },
            );
        });
    }

    if !primary_down {
        ctx.data_mut(|d| d.remove::<EcRulerZoomState>(id));
        return;
    }

    let Some(mut st) = ctx.data(|d| d.get_temp::<EcRulerZoomState>(id)) else {
        return;
    };
    let Some(pos) = pos_opt else { return };

    let dx = pos.x - st.origin_pos.x;
    let dy = pos.y - st.origin_pos.y;
    if !st.active && dy.abs() >= DRAG_ACTIVATION_PX && dy.abs() >= dx.abs() * 1.15 {
        st.active = true;
    }

    if st.active {
        let new_pps = zoom_pps(st.start_pps, fit_pps, dy);
        set_zoom(&mut app.ui.timeline, comp, new_pps, fit_pps, st.anchor_time_s, st.anchor_rel_x);
        ctx.set_cursor_icon(egui::CursorIcon::ResizeVertical);
        ctx.request_repaint();
    }
    ctx.data_mut(|d| d.insert_temp(id, st));
}

#[cfg(test)]
mod tests {
    use super::{anchored_start_seconds, zoom_pps};

    #[test]
    fn ruler_vertical_drag_zooms_and_anchors_timestamp() {
        let fit = 10.0;
        let start_pps = 80.0;
        let anchor_t = 5.0;
        let rel_x = 160.0;

        let z_in = zoom_pps(start_pps, fit, 90.0);
        assert!(z_in > start_pps);
        let new_start = anchored_start_seconds(anchor_t, rel_x, z_in, 30.0);
        assert!((new_start + rel_x / z_in - anchor_t).abs() < 1e-6);

        let z_out = zoom_pps(start_pps, fit, -90.0);
        assert!(z_out < start_pps);
        assert!(z_out >= fit);
    }
}
