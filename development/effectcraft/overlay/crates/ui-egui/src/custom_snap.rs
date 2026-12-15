//! Magnetic layer snap toggle, Alt bypass, target detection, and cyan vertical alignment guide for EffectCraft 47.

use std::sync::atomic::{AtomicBool, Ordering};

use egui::{Color32, Pos2, Rect, Stroke};

static MAGNETIC_LAYER_SNAP_ON: AtomicBool = AtomicBool::new(true);

pub fn is_magnetic_snap_enabled() -> bool {
    MAGNETIC_LAYER_SNAP_ON.load(Ordering::Acquire)
}

pub fn set_magnetic_snap(enabled: bool) {
    MAGNETIC_LAYER_SNAP_ON.store(enabled, Ordering::Release);
}

pub fn toggle_magnetic_snap() -> bool {
    let next = !is_magnetic_snap_enabled();
    set_magnetic_snap(next);
    next
}

/// Layer drag snap state: Shift always snaps; Magnetic Snap snaps automatically unless Alt is held to bypass.
pub fn effective_snap(shift_held: bool, alt_held: bool) -> bool {
    shift_held || (is_magnetic_snap_enabled() && !alt_held)
}

/// Finds the nearest aligned snap delta and target timestamp (seconds) within 8 px of `px`.
pub fn find_snapped_target(px: f64, pps: f64, ends: &[f64], targets: &[f64]) -> Option<f64> {
    let secs = px / pps.max(1e-6);
    ends.iter()
        .flat_map(|e| targets.iter().map(move |t| (t - e, *t)))
        .filter(|(d, _)| ((d - secs) * pps).abs() <= 8.0)
        .min_by(|(a, _), (b, _)| (a - secs).abs().total_cmp(&(b - secs).abs()))
        .map(|(_, t)| t)
}

/// Computes snapped whole-frame delta plus the aligned target timestamp (seconds) when within 8 px.
pub fn snapped_frames_and_target(px: f64, pps: f64, fd: f64, ends: &[f64], targets: &[f64], snap_on: bool) -> (i64, Option<f64>) {
    let secs = px / pps.max(1e-6);
    if snap_on && let Some(target_s) = find_snapped_target(px, pps, ends, targets) {
        if let Some((delta, _)) = ends
            .iter()
            .flat_map(|e| targets.iter().map(move |t| (t - e, *t)))
            .filter(|(d, _)| ((d - secs) * pps).abs() <= 8.0)
            .min_by(|(a, _), (b, _)| (a - secs).abs().total_cmp(&(b - secs).abs()))
        {
            return ((delta / fd).round() as i64, Some(target_s));
        }
    }
    ((secs / fd).trunc() as i64, None)
}

/// Paints a high-visibility cyan vertical snap guide over the timeline track area while dragging aligned edges.
pub(crate) fn paint_cyan_snap_guide(p: &egui::Painter, rows_rect: Rect, ruler: Rect, x: f32, graph_x0: f32) {
    if x < graph_x0 || x > rows_rect.right() {
        return;
    }
    let cyan = Color32::from_rgb(0, 215, 255);
    let top = ruler.max.y.min(rows_rect.top());
    p.line_segment([Pos2::new(x, top), Pos2::new(x, rows_rect.bottom())], Stroke::new(1.5, cyan));
    let tri = vec![Pos2::new(x - 5.0, top), Pos2::new(x + 5.0, top), Pos2::new(x, top + 6.0)];
    p.add(egui::Shape::convex_polygon(tri, cyan, Stroke::NONE));
}

#[cfg(test)]
mod tests {
    use super::{effective_snap, find_snapped_target, is_magnetic_snap_enabled, set_magnetic_snap, snapped_frames_and_target, toggle_magnetic_snap};

    #[test]
    fn magnetic_snap_and_alt_bypass_work() {
        set_magnetic_snap(true);
        assert!(is_magnetic_snap_enabled());
        assert!(effective_snap(false, false));
        assert!(!effective_snap(false, true));
        assert!(effective_snap(true, true));
        assert!(!toggle_magnetic_snap());
        assert!(!effective_snap(false, false));
        set_magnetic_snap(true);
    }

    #[test]
    fn snapped_target_reports_matched_alignment_time() {
        assert_eq!(find_snapped_target(101.0, 100.0, &[1.0], &[2.0, 5.0]), Some(2.0));
        let (frames, hit) = snapped_frames_and_target(101.0, 100.0, 1.0 / 30.0, &[1.0], &[2.0, 5.0], true);
        assert_eq!(frames, 30);
        assert_eq!(hit, Some(2.0));

        let (_, miss) = snapped_frames_and_target(101.0, 100.0, 1.0 / 30.0, &[1.0], &[5.0], true);
        assert_eq!(miss, None);
    }
}
