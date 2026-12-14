//! Bottom full-width Gap Check strip toggled from `Views ▼ -> Gap Check` (or `view.gap_check`):
//! - Scans audio clips across visible audio tracks (or selected/grouped tracks when 2+ are active).
//! - Draws solid red bars where audio clips exist and leaves empty gaps uncolored.
//! - Clicking a red island or dragging a span sets both Edit Selection and persistent Export Range
//!   so pressing `Ctrl+M` bounces that exact section cleanly.

use super::layout::{sample_at, track_header_width, x_of};
use crate::SoundApp;
use crate::theme::{Tokens, regular};
use egui::{Align2, Color32, CursorIcon, Rect, Sense, Stroke, Ui, pos2};
use serde_json::json;
use soundcraft_model::{Session, TrackId};
use soundcraft_time::{Range, Samples};
use std::collections::HashSet;

pub const GAP_BAR_FLAG: &str = "view.ruler.gap_check";
pub const GAP_BAR_H: f32 = 12.0;

pub fn is_visible(s: &Session) -> bool {
    s.edit.flag(GAP_BAR_FLAG)
}

pub fn extra_height(s: &Session) -> f32 {
    if is_visible(s) { GAP_BAR_H } else { 0.0 }
}

/// Resolves the audio tracks scanned for the Gap Check bar:
/// uses selected / active-group tracks if 2+ audio tracks are targeted, otherwise all visible audio tracks.
pub fn scan_tracks(s: &Session) -> Vec<TrackId> {
    let mut selected: HashSet<TrackId> = s
        .edit
        .selected_tracks
        .iter()
        .copied()
        .filter(|tid| s.track(*tid).is_some_and(|t| !t.hidden && t.kind.is_audio_path()))
        .collect();
    if !selected.is_empty() {
        for g in s.groups.iter().filter(|g| g.active && g.edit) {
            if g.members.iter().any(|m| selected.contains(m)) {
                selected.extend(
                    g.members
                        .iter()
                        .copied()
                        .filter(|tid| s.track(*tid).is_some_and(|t| !t.hidden && t.kind.is_audio_path())),
                );
            }
        }
    } else {
        for g in s.groups.iter().filter(|g| g.active && g.edit) {
            let members: Vec<TrackId> = g
                .members
                .iter()
                .copied()
                .filter(|tid| s.track(*tid).is_some_and(|t| !t.hidden && t.kind.is_audio_path()))
                .collect();
            if members.len() >= 2 {
                selected.extend(members);
            }
        }
    }

    if selected.len() >= 2 {
        return s
            .tracks
            .iter()
            .filter(|t| !t.hidden && t.kind.is_audio_path() && selected.contains(&t.id))
            .map(|t| t.id)
            .collect();
    }

    s.tracks
        .iter()
        .filter(|t| !t.hidden && t.kind.is_audio_path())
        .map(|t| t.id)
        .collect()
}

/// Disjoint merged `[start, end)` intervals covering all audio clips on the scanned tracks.
pub fn occupied_intervals(s: &Session) -> Vec<(Samples, Samples)> {
    let tracks = scan_tracks(s);
    let mut raw: Vec<(Samples, Samples)> = Vec::new();
    for tid in tracks {
        let Some(tr) = s.track(tid) else { continue };
        for c in tr.clips() {
            if !c.is_audio() {
                continue;
            }
            let st = c.start.max(0);
            let en = c.end().max(0);
            if en > st {
                raw.push((st, en));
            }
        }
    }
    if raw.is_empty() {
        return raw;
    }
    raw.sort_by_key(|&(st, en)| (st, en));
    let mut merged: Vec<(Samples, Samples)> = Vec::with_capacity(raw.len());
    for (st, en) in raw {
        if let Some(last) = merged.last_mut()
            && st <= last.1
        {
            last.1 = last.1.max(en);
        } else {
            merged.push((st, en));
        }
    }
    merged
}

/// Resolves what `[start, end)` range a single click at sample `at` should select:
/// - Inside a red occupied block `[a, b)`: selects that entire contiguous audio block `[a, b)`.
/// - Inside a gap between blocks: selects the gap `[prev_end, next_start)`.
pub fn click_range_at(intervals: &[(Samples, Samples)], at: Samples) -> Option<Range> {
    if intervals.is_empty() {
        return None;
    }
    for &(a, b) in intervals {
        if at >= a && at < b {
            return Some(Range::new(a, b));
        }
    }
    let first_start = intervals[0].0;
    if at < first_start && first_start > 0 {
        return Some(Range::new(0, first_start));
    }
    for pair in intervals.windows(2) {
        if at >= pair[0].1 && at < pair[1].0 {
            return Some(Range::new(pair[0].1, pair[1].0));
        }
    }
    None
}

fn apply_export_selection(app: &mut SoundApp, range: Range) {
    if range.end <= range.start {
        return;
    }
    let _ = app.run("edit.select", json!({"start": range.start, "end": range.end}));
    let _ = app.run("edit.set_export_range", json!({"start": range.start, "end": range.end}));
}

pub(super) fn draw_gap_bar(app: &mut SoundApp, ui: &mut Ui, rulers_rect: Rect, tl: Rect) {
    let s = app.engine.session_arc();
    if !is_visible(&s) {
        return;
    }
    let t = Tokens::current();
    let y1 = rulers_rect.max.y - 1.0;
    let y0 = (y1 - GAP_BAR_H).max(rulers_rect.min.y);
    let bar = Rect::from_min_max(pos2(tl.min.x, y0), pos2(tl.max.x, y1));
    let head_w = track_header_width(&s);
    let lab_r = Rect::from_min_max(pos2(rulers_rect.min.x, y0), pos2(rulers_rect.min.x + head_w, y1));

    let painter = ui.painter();
    // Clean transparent dark groove in the bottom ruler layer.
    painter.rect_filled(bar, 0.0, Color32::from_rgba_unmultiplied(16, 16, 18, 220));
    painter.line_segment([pos2(bar.min.x, bar.min.y), pos2(bar.max.x, bar.min.y)], Stroke::new(1.0, t.border));
    painter.line_segment([pos2(bar.min.x, bar.max.y), pos2(bar.max.x, bar.max.y)], Stroke::new(1.0, t.border));
    painter.text(
        pos2(lab_r.max.x - 12.0, lab_r.center().y),
        Align2::RIGHT_CENTER,
        crate::localization::text("Gaps"),
        regular(10.0),
        Color32::from_rgb(228, 92, 92),
    );

    let intervals = occupied_intervals(&s);
    let clip_painter = ui.painter().with_clip_rect(bar);
    let view_end = (sample_at(&s, tl, tl.max.x) + 1).max(1);
    let view_start = sample_at(&s, tl, tl.min.x).max(0);

    let bar_fill = Color32::from_rgb(208, 48, 48);
    let bar_hi = Color32::from_rgb(235, 76, 76);
    for &(a, b) in &intervals {
        if b < view_start || a > view_end {
            continue;
        }
        let x0 = x_of(&s, tl, a).max(bar.min.x);
        let x1 = x_of(&s, tl, b).max(x0 + 1.5).min(bar.max.x);
        if x1 > x0 {
            let seg = Rect::from_min_max(pos2(x0, bar.min.y + 1.5), pos2(x1, bar.max.y - 1.5));
            clip_painter.rect_filled(seg, 0.0, bar_fill);
            clip_painter.line_segment([pos2(seg.min.x, seg.min.y), pos2(seg.max.x, seg.min.y)], Stroke::new(1.0, bar_hi));
        }
    }

    // Highlight active Export Range on the strip.
    if let Some(exp) = soundcraft_engine::cmd::export_range(&s) {
        let x0 = x_of(&s, tl, exp.start).max(bar.min.x);
        let x1 = x_of(&s, tl, exp.end).min(bar.max.x);
        if x1 > x0 {
            let er = Rect::from_min_max(pos2(x0, bar.min.y + 0.5), pos2(x1, bar.max.y - 0.5));
            clip_painter.rect_filled(er, 0.0, Color32::from_rgba_unmultiplied(72, 210, 128, 48));
            clip_painter.line_segment([pos2(x0, bar.min.y + 1.0), pos2(x1, bar.min.y + 1.0)], Stroke::new(1.5, Color32::from_rgb(76, 214, 130)));
        }
    }

    let id = ui.scope_id().with("custom_gap_check_bar");
    let anchor_id = id.with("drag_anchor");
    let resp = ui
        .interact(bar, id, Sense::click_and_drag())
        .on_hover_cursor(CursorIcon::PointingHand)
        .on_hover_text(crate::localization::text(
            "Gap Check: Red = audio clips, clear = empty gap. Click a red block or drag to select Export Range.",
        ));

    if resp.drag_started()
        && let Some(p) = resp.interact_pointer_pos()
    {
        let anchor = sample_at(&s, tl, p.x).max(0);
        ui.data_mut(|d| d.insert_temp(anchor_id, anchor));
    }

    if resp.dragged()
        && let (Some(anchor), Some(p)) = (ui.data(|d| d.get_temp::<Samples>(anchor_id)), resp.interact_pointer_pos())
    {
        let cur = sample_at(&s, tl, p.x).max(0);
        let r = Range::new(anchor.min(cur), anchor.max(cur));
        let x0 = x_of(&s, tl, r.start).max(bar.min.x);
        let x1 = x_of(&s, tl, r.end).min(bar.max.x);
        if x1 > x0 {
            let dr = Rect::from_min_max(pos2(x0, bar.min.y), pos2(x1, bar.max.y));
            clip_painter.rect_filled(dr, 0.0, Color32::from_rgba_unmultiplied(255, 255, 255, 64));
        }
    }

    if resp.drag_stopped()
        && let Some(anchor) = ui.data_mut(|d| d.remove_temp::<Samples>(anchor_id))
        && let Some(p) = resp.interact_pointer_pos()
    {
        let cur = sample_at(&s, tl, p.x).max(0);
        let (a, b) = (anchor.min(cur), anchor.max(cur));
        if b > a && (x_of(&s, tl, b) - x_of(&s, tl, a)).abs() >= 3.0 {
            apply_export_selection(app, Range::new(a, b));
            return;
        }
    }

    if resp.clicked()
        && let Some(p) = resp.interact_pointer_pos()
    {
        let at = sample_at(&s, tl, p.x).max(0);
        if let Some(r) = click_range_at(&intervals, at) {
            apply_export_selection(app, r);
        }
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;
    use soundcraft_engine::{Engine, edit as ops};
    use soundcraft_model::{ChannelFormat, Clip, Session, SourceId, TrackKind};

    #[test]
    fn custom_gap_ruler_merges_audio_intervals_and_resolves_click_selection() {
        let mut s = Session::default();
        let src = SourceId(1);
        let t1 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Host"));
        let t2 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Guest"));

        let mut add = |tr: TrackId, name: &str, start: Samples, len: Samples| {
            let cid = s.new_clip_id();
            ops::place_clip(&mut s, tr, Clip::audio(cid, name, src, 0, start, len));
        };
        // Clips span [0..100] (overlapping 0..80 + 50..100), gap [100..200], then [200..350].
        add(t1, "A", 0, 80);
        add(t2, "B", 50, 50);
        add(t1, "C", 200, 150);

        let merged = occupied_intervals(&s);
        assert_eq!(merged, vec![(0, 100), (200, 350)]);
        assert_eq!(click_range_at(&merged, 40), Some(Range::new(0, 100)));
        assert_eq!(click_range_at(&merged, 260), Some(Range::new(200, 350)));
        assert_eq!(click_range_at(&merged, 150), Some(Range::new(100, 200)));

        // view.gap_check command toggles visibility flag cleanly.
        let mut e = Engine::new(s);
        assert!(!is_visible(e.session()));
        assert_eq!(extra_height(e.session()), 0.0);
        e.execute("view.gap_check", &json!({})).unwrap();
        assert!(is_visible(e.session()));
        assert_eq!(extra_height(e.session()), GAP_BAR_H);
    }
}
