//! Magnetic clip snap helper & bright cyan alignment guide overlay for FilmCraft 47.

use std::sync::atomic::{AtomicBool, Ordering};

use craft::timeline::ui::{TimeAxis, TimelineRow};
use filmcraft_project::{ClipId, Sequence};
use filmcraft_time::Tick;
use egui::{Color32, Pos2, Rect, Stroke, Ui};

static MAGNETIC_SNAP_ON: AtomicBool = AtomicBool::new(true);

pub fn is_magnetic_snap_enabled() -> bool {
    MAGNETIC_SNAP_ON.load(Ordering::Acquire)
}

pub fn set_magnetic_snap(enabled: bool) {
    MAGNETIC_SNAP_ON.store(enabled, Ordering::Release);
}

pub fn toggle_magnetic_snap() -> bool {
    let next = !is_magnetic_snap_enabled();
    set_magnetic_snap(next);
    next
}

/// Effective timeline snap combining session snapping with the Editor_47 Magnetic Snap toggle.
pub fn effective_snap(session_snap: bool, _ui: &Ui) -> bool {
    session_snap && is_magnetic_snap_enabled()
}

/// Finds if any dragged preview clip edge aligns within 2 ticks of another timeline target (cut, marker, playhead),
/// excluding the dragged clips' own previous positions.
pub fn find_aligned_snap_tick(seq: &Sequence, dragged: &[(ClipId, Tick, Tick)], playhead: Tick) -> Option<Tick> {
    if dragged.is_empty() {
        return None;
    }
    let mut targets = Vec::new();
    targets.push(Tick::ZERO);
    targets.push(playhead);
    for m in &seq.markers {
        targets.push(m.start);
    }
    for tr in seq.all_tracks() {
        for it in &tr.items {
            if dragged.iter().any(|(id, _, _)| *id == it.id) {
                continue;
            }
            targets.push(it.start);
            targets.push(it.end());
        }
    }
    for &(_, start, end) in dragged {
        for edge in [start, end] {
            if let Some(&hit) = targets.iter().find(|&&t| (t - edge).abs() <= Tick(2)) {
                return Some(hit);
            }
        }
    }
    None
}

/// Draws a high-visibility cyan vertical guide line over the timeline tracks while snapping during a drag.
pub(crate) fn paint_cyan_snap_guide(ui: &Ui, rect: Rect, axis: Option<TimeAxis>, rows: &[TimelineRow], snap_tick: Option<Tick>) {
    let (Some(axis), Some(snap_t)) = (axis, snap_tick) else { return };
    let lane_left = rows.first().map_or(rect.left() + 204.0, |r| r.lane_left);
    let x = axis.x_of(snap_t, lane_left);
    if x < lane_left || x > rect.right() {
        return;
    }
    let top = rows.first().map_or(rect.top() + 48.0, |r| r.visible.top().max(rect.top()));
    let bottom = rows.last().map_or(rect.bottom(), |r| r.visible.bottom().min(rect.bottom()));
    if bottom <= top {
        return;
    }
    let cyan = Color32::from_rgb(0, 215, 255);
    let painter = ui.painter_at(rect);
    painter.line_segment([Pos2::new(x, top), Pos2::new(x, bottom)], Stroke::new(1.5, cyan));
    let tri = vec![Pos2::new(x - 5.0, top), Pos2::new(x + 5.0, top), Pos2::new(x, top + 6.0)];
    painter.add(egui::Shape::convex_polygon(tri, cyan, Stroke::NONE));
}

#[cfg(test)]
mod tests {
    use filmcraft_project::ClipId;
    use filmcraft_time::Tick;

    use super::{find_aligned_snap_tick, is_magnetic_snap_enabled, set_magnetic_snap, toggle_magnetic_snap};

    #[test]
    fn magnetic_snap_toggles_cleanly() {
        set_magnetic_snap(true);
        assert!(is_magnetic_snap_enabled());
        assert!(!toggle_magnetic_snap());
        assert!(!is_magnetic_snap_enabled());
        set_magnetic_snap(true);
    }

    #[test]
    fn finds_aligned_playhead_without_self_snap() {
        let mut s = filmcraft_engine::Session::default();
        s.execute("file.openDemoProject", serde_json::json!({})).unwrap();
        s.execute("file.newSequence", serde_json::json!({ "name": "Snap47" })).unwrap();
        let seq = s.active_sequence().unwrap();
        let hit = find_aligned_snap_tick(seq, &[(ClipId(99), Tick(10_000), Tick(20_000))], Tick(10_000));
        assert_eq!(hit, Some(Tick(10_000)));
        assert_eq!(
            find_aligned_snap_tick(seq, &[(ClipId(99), Tick(5_000), Tick(8_000))], Tick(10_000)),
            None
        );
    }
}
