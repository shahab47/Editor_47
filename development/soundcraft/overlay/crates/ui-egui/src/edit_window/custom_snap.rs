//! Studio One / Premiere–style soft magnetic clip snapping in Slip mode:
//! - Active only in `EditMode::Slip` when enabled (`Options › Magnetic Clip Snap`, on by default),
//!   and cleanly suspended while holding `Alt` (temporary bypass) or `Ctrl` (Grid flip).
//! - Snaps BOTH the leftmost start AND the rightmost end of a dragged clip (or multi-clip group),
//!   as well as trimmed clip edges, when within 8 screen pixels of any non-moving clip edge,
//!   marker, or timeline start (`0`).
//! - Prefers edges on the destination track(s) on close ties, and draws a crisp vertical cyan
//!   snap guide line across the timeline whenever snapped.

use super::drag::DragPlan;
use super::layout::x_of;
use super::tracks::in_edit_window;
use egui::{Color32, Rect, Stroke, Ui, pos2};
use soundcraft_engine::edit as ops;
use soundcraft_model::{ClipId, EditMode, MarkerKind, Session, TrackId};
use soundcraft_time::Samples;
use std::collections::HashSet;

/// Screen-space magnetic capture radius (in logical points), independent of zoom level.
const MAGNETIC_SNAP_PX: f64 = 8.0;
/// Tie-breaker bonus (in logical points) favouring targets on the destination track(s).
const SAME_TRACK_BIAS_PX: f64 = 1.5;

/// Default enabled state for `UiState::magnetic_clip_snap` (`#[serde(default = ...)]`).
pub const fn default_enabled() -> bool {
    true
}

fn guide_key() -> egui::Id {
    egui::Id::unique("soundcraft.custom_snap.guide_sample")
}

/// Clears the active magnetic snap guide line.
pub(super) fn clear_guide(ctx: &egui::Context) {
    ctx.data_mut(|d| d.remove_temp::<Samples>(guide_key()));
}

fn set_guide(ctx: &egui::Context, at: Option<Samples>) {
    ctx.data_mut(|d| match at {
        Some(s) => {
            d.insert_temp(guide_key(), s);
        }
        None => {
            d.remove_temp::<Samples>(guide_key());
        }
    });
}

/// Draws the bright vertical magnetic snap guide line across the timeline when a drag/trim snaps.
pub(super) fn draw_guide(ui: &Ui, s: &Session, tl: Rect, area: Rect) {
    let Some(at) = ui.ctx().data(|d| d.get_temp::<Samples>(guide_key())) else { return };
    let x = x_of(s, tl, at);
    if x < tl.min.x || x > tl.max.x {
        return;
    }
    let painter = ui.painter().with_clip_rect(area);
    let col = Color32::from_rgb(80, 220, 255);
    painter.line_segment([pos2(x, area.min.y), pos2(x, area.max.y)], Stroke::new(1.5, col));
}

struct Candidate {
    at: Samples,
    same_track: bool,
}

fn collect_targets(s: &Session, excluded: &HashSet<ClipId>, preferred_tracks: &HashSet<TrackId>) -> Vec<Candidate> {
    let mut out = Vec::new();
    out.push(Candidate { at: 0, same_track: false });
    for t in &s.tracks {
        if !in_edit_window(s, t) {
            continue;
        }
        let same_track = preferred_tracks.contains(&t.id);
        for c in t.clips() {
            if excluded.contains(&c.id) {
                continue;
            }
            out.push(Candidate { at: c.start, same_track });
            out.push(Candidate { at: c.end(), same_track });
        }
    }
    for m in &s.markers {
        out.push(Candidate { at: m.start, same_track: false });
        if m.kind == MarkerKind::Selection && m.end != m.start {
            out.push(Candidate { at: m.end, same_track: false });
        }
    }
    out
}

/// Finds the closest magnetic target within `MAGNETIC_SNAP_PX` for any edge in `edges`, returning
/// `(delta_adjustment, snapped_target_sample)`.
pub fn best_magnetic_snap(s: &Session, edges: &[Samples], excluded: &HashSet<ClipId>, preferred_tracks: &HashSet<TrackId>) -> Option<(Samples, Samples)> {
    let spp = s.edit.zoom.samples_per_px.max(0.01);
    let radius = (MAGNETIC_SNAP_PX * spp).round().max(1.0) as Samples;
    let bias = SAME_TRACK_BIAS_PX * spp;
    let targets = collect_targets(s, excluded, preferred_tracks);

    let mut best: Option<(f64, Samples, Samples)> = None;
    for &edge in edges {
        for cand in &targets {
            let diff = cand.at.saturating_sub(edge);
            let dist = diff.saturating_abs();
            if dist > radius {
                continue;
            }
            let score = (dist as f64) - if cand.same_track { bias } else { 0.0 };
            if best.is_none_or(|(b, _, _)| score < b) {
                best = Some((score, diff, cand.at));
            }
        }
    }
    best.map(|(_, diff, at)| (diff, at))
}

/// Softly snaps a Slip-mode clip move (`Gesture::MoveClips`) when the leftmost start, rightmost
/// end, or grabbed clip's edges enter the 8 px magnetic zone of a target edge.
pub(super) fn snap_move(ctx: &egui::Context, s: &Session, plan: &DragPlan, base_delta: Samples, enabled: bool) -> Samples {
    let track_changed = plan.dest.as_ref().is_some_and(|d| !d.is_empty());
    if !enabled || s.edit.edit_mode != EditMode::Slip || plan.moving.is_empty() || (base_delta == 0 && !track_changed) {
        clear_guide(ctx);
        return base_delta;
    }
    let Some(min_start) = plan.moving.iter().map(|c| c.start).min() else {
        clear_guide(ctx);
        return base_delta;
    };
    let Some(max_end) = plan.moving.iter().map(|c| c.start.saturating_add(c.length)).max() else {
        clear_guide(ctx);
        return base_delta;
    };
    let mut edges = vec![min_start.saturating_add(base_delta), max_end.saturating_add(base_delta)];
    if let Some(grabbed) = &plan.grabbed {
        for edge in [grabbed.start.saturating_add(base_delta), grabbed.end().saturating_add(base_delta)] {
            if !edges.contains(&edge) {
                edges.push(edge);
            }
        }
    }
    let excluded: HashSet<ClipId> = plan.moving_ids.iter().copied().collect();
    let preferred: HashSet<TrackId> = match &plan.dest {
        Some(dest) => plan.moving.iter().map(|c| ops::lands(dest, c.track)).collect(),
        None => plan.moving.iter().map(|c| c.track).collect(),
    };
    if let Some((adj, target)) = best_magnetic_snap(s, &edges, &excluded, &preferred) {
        let candidate = base_delta.saturating_add(adj);
        if min_start.saturating_add(candidate) >= 0 {
            set_guide(ctx, Some(target));
            return candidate;
        }
    }
    clear_guide(ctx);
    base_delta
}

/// Softly snaps a Slip-mode clip edge trim (`Gesture::TrimStart` / `TrimEnd`) within 8 px of any
/// other clip edge or marker, leaving the untouched origin edge alone.
pub(super) fn snap_trim(ctx: &egui::Context, s: &Session, clip: ClipId, start: bool, base_to: Samples, enabled: bool) -> Samples {
    if !enabled || s.edit.edit_mode != EditMode::Slip {
        clear_guide(ctx);
        return base_to;
    }
    let origin = s.find_clip(clip).map(|(_, c)| if start { c.start } else { c.end() });
    if origin == Some(base_to) {
        clear_guide(ctx);
        return base_to;
    }
    let excluded: HashSet<ClipId> = [clip].into_iter().collect();
    let preferred: HashSet<TrackId> = s.find_clip(clip).map(|(t, _)| t).into_iter().collect();
    if let Some((adj, target)) = best_magnetic_snap(s, &[base_to], &excluded, &preferred) {
        let snapped = base_to.saturating_add(adj).max(0);
        set_guide(ctx, Some(target));
        return snapped;
    }
    clear_guide(ctx);
    base_to
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use soundcraft_model::{ChannelFormat, Clip, SourceId, TrackKind};

    fn test_session() -> (Session, TrackId, TrackId, Vec<ClipId>) {
        let mut s = Session::default();
        s.edit.edit_mode = EditMode::Slip;
        s.edit.zoom.samples_per_px = 100.0; // 8 px = 800 samples capture radius
        let src = SourceId(1);
        let t1 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Host"));
        let t2 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Guest"));
        let mut add = |t: TrackId, name: &str, start: Samples, len: Samples| {
            let id = s.new_clip_id();
            ops::place_clip(&mut s, t, Clip::audio(id, name, src, 0, start, len));
            id
        };
        let c1 = add(t1, "Left", 0, 10_000); // 0..10_000
        let c2 = add(t1, "Mid", 20_000, 10_000); // 20_000..30_000
        let c3 = add(t1, "Right", 45_000, 10_000); // 45_000..55_000
        let c4 = add(t2, "Other", 35_000, 5_000); // 35_000..40_000
        (s, t1, t2, vec![c1, c2, c3, c4])
    }

    #[test]
    fn custom_snap_snaps_both_left_start_and_right_end_within_8px_only() {
        let (s, t1, _, c) = test_session();
        let excluded: HashSet<ClipId> = [c[1]].into_iter().collect();
        let pref: HashSet<TrackId> = [t1].into_iter().collect();

        // Dragging Mid right so its END (30_000 + 14_500 = 44_500) is 5 px from Right's START (45_000):
        let hit = best_magnetic_snap(&s, &[34_500, 44_500], &excluded, &pref);
        assert_eq!(hit, Some((500, 45_000)), "right edge snaps flush to neighboring clip start");

        // Dragging Mid left so its START (10_600) is 6 px from Left's END (10_000):
        let hit = best_magnetic_snap(&s, &[10_600, 20_600], &excluded, &pref);
        assert_eq!(hit, Some((-600, 10_000)), "left edge snaps flush to previous clip end");

        // Outside 8 px (e.g. 12 px away from all edges) -> free Slip movement (None):
        let miss = best_magnetic_snap(&s, &[12_000, 22_000], &excluded, &pref);
        assert_eq!(miss, None, "moves freely outside magnetic capture radius");

        // Cross-track snap to Guest clip's start (35_000) when within 4 px:
        let cross = best_magnetic_snap(&s, &[24_600, 34_600], &excluded, &pref);
        assert_eq!(cross, Some((400, 35_000)), "aligns cleanly across visible tracks too");
    }

    #[test]
    fn custom_snap_prefers_same_track_edge_on_close_tie() {
        let (mut s, t1, t2, c) = test_session();
        let src = SourceId(1);
        let id = s.new_clip_id();
        // Put a Guest clip edge at 10_200 (2 px right of Host's Left clip end at 10_000).
        ops::place_clip(&mut s, t2, Clip::audio(id, "Near", src, 0, 10_200, 2_000));
        let excluded: HashSet<ClipId> = [c[1]].into_iter().collect();
        let pref: HashSet<TrackId> = [t1].into_iter().collect();
        // Dragged start at 10_150 is 1.5 px from Host's 10_000 and 0.5 px from Guest's 10_200;
        // same-track bias (1.5 px) makes Host's 10_000 win (0.0 vs 0.5).
        let hit = best_magnetic_snap(&s, &[10_150, 20_150], &excluded, &pref);
        assert_eq!(hit, Some((-150, 10_000)), "same-track edge wins close tie");
    }
}
