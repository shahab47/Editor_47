//! Custom Editor_47 workflow commands for FilmCraft 47:
//! - `timeline.selectFromClipToEnd`: select clips on target track(s) from current selection/playhead to sequence end.
//! - `timeline.selectFromClipToStart`: select clips on target track(s) from current selection/playhead back to start.
//! - `sequence.removeGapsSelected`: ripple-close gaps cleanly across selected clips/tracks (or sequence-wide fallback).

use std::collections::{BTreeSet, HashSet};

use filmcraft_project::{ClipId, Sequence, TrackId};
use filmcraft_time::{Tick, TimeRange};
use serde_json::{Value, json};

use crate::commands::{CommandSpec, NamedKeys, bad, has_seq, with_links};
use crate::{EngineError, Result, Session};

type Run = fn(&mut Session, &Value) -> Result<Value>;
type Enabled = fn(&Session) -> std::result::Result<(), String>;

fn spec(
    id: &'static str,
    label: &'static str,
    menu: &'static [&'static str],
    shortcut: Option<&'static str>,
    params: &'static str,
    enabled: Enabled,
    run: Run,
) -> CommandSpec {
    CommandSpec { id, label, menu, shortcut, params, enabled, run, journal: true, named: NamedKeys::NONE }
}

pub(crate) fn commands() -> Vec<CommandSpec> {
    vec![
        spec(
            "timeline.selectFromClipToEnd",
            "Select From Clip to End",
            &["Sequence"],
            Some("Alt+Shift+]"),
            "{}",
            has_seq,
            |s, _| select_from_clip_direction(s, true),
        ),
        spec(
            "timeline.selectFromClipToStart",
            "Select From Clip to Start",
            &["Sequence"],
            Some("Alt+Shift+["),
            "{}",
            has_seq,
            |s, _| select_from_clip_direction(s, false),
        ),
        spec(
            "sequence.removeGapsSelected",
            "Remove Gaps (Selected / Track)",
            &["Sequence"],
            Some("Alt+Shift+G"),
            "{}",
            has_seq,
            remove_gaps_selected,
        ),
    ]
}

fn reference_boundary_and_tracks(s: &Session, seq: &Sequence, forward: bool) -> (Tick, Option<HashSet<TrackId>>) {
    if s.state.selection.is_empty() {
        return (s.playhead(), None);
    }
    let mut tracks = HashSet::new();
    let mut boundary = if forward { Tick::MAX } else { Tick::ZERO };
    let mut found = false;
    for &cid in &s.state.selection {
        if let Some((tid, item)) = seq.find_item(cid) {
            tracks.insert(tid);
            if forward {
                boundary = boundary.min(item.start);
            } else {
                boundary = boundary.max(item.end());
            }
            found = true;
        }
    }
    if !found {
        return (s.playhead(), None);
    }
    (boundary, Some(tracks))
}

/// Select all clips on target unlocked track(s) at/after (or before) the selected clip or playhead.
fn select_from_clip_direction(s: &mut Session, forward: bool) -> Result<Value> {
    let seq = s.active_sequence().ok_or(EngineError::NoSequence)?;
    let (boundary, scoped_tracks) = reference_boundary_and_tracks(s, seq, forward);

    let mut collected = Vec::new();
    for tr in seq.all_tracks() {
        if tr.locked {
            continue;
        }
        if let Some(ref allow) = scoped_tracks
            && !allow.contains(&tr.id)
        {
            continue;
        }
        for item in &tr.items {
            let matches = if forward { item.end() > boundary } else { item.start < boundary };
            if matches {
                collected.push(item.id);
            }
        }
    }

    let final_ids = if s.state.linked_selection {
        with_links(s, &collected)
    } else {
        collected
    };

    let mut seen = HashSet::with_capacity(final_ids.len());
    let mut unique = Vec::with_capacity(final_ids.len());
    for id in final_ids {
        if seen.insert(id) {
            unique.push(id);
        }
    }

    s.state.selection = unique.clone();
    s.state.caption_selection.clear();
    s.state.transition_selection.clear();
    s.state.gap_selection = None;

    Ok(json!({
        "selected": unique.len(),
        "ids": unique.iter().map(|c| c.0).collect::<Vec<_>>()
    }))
}

fn close_track_gaps_in_range(tr: &mut filmcraft_project::Track, selected: Option<&HashSet<ClipId>>) -> (usize, Tick) {
    if tr.locked || tr.items.len() < 2 {
        return (0, Tick::ZERO);
    }
    tr.items.sort_by_key(|it| it.start);

    let mut moved_gaps = 0usize;
    let mut total_closed = Tick::ZERO;

    // Identify target indices: either selected clips on this track, or all clips on this track.
    let mut cursor_end: Option<Tick> = None;
    for item in &mut tr.items {
        let in_scope = selected.is_none_or(|sel| sel.contains(&item.id));
        if !in_scope {
            // Keep unselected anchor items past our cursor advancing cleanly without overlap.
            if cursor_end.is_some_and(|c| c > item.end()) {
                continue;
            }
            if cursor_end.is_some_and(|c| item.start > c) && selected.is_none() {
                cursor_end = Some(item.end());
            } else {
                cursor_end = Some(item.end().max(cursor_end.unwrap_or(Tick::ZERO)));
            }
            continue;
        }

        match cursor_end {
            None => {
                cursor_end = Some(item.end());
            }
            Some(prev_end) => {
                if item.start > prev_end {
                    let gap = item.start - prev_end;
                    item.start = prev_end;
                    moved_gaps += 1;
                    total_closed += gap;
                }
                cursor_end = Some(item.end());
            }
        }
    }
    (moved_gaps, total_closed)
}

fn close_gaps_multi_track_union(seq: &mut Sequence, ids: &[ClipId], ripple_markers: bool) -> (usize, Tick) {
    let id_set: HashSet<ClipId> = ids.iter().copied().collect();
    let mut spans: Vec<(Tick, Tick)> = Vec::new();
    for tr in seq.all_tracks() {
        for item in &tr.items {
            if id_set.contains(&item.id) {
                spans.push((item.start, item.end()));
            }
        }
    }
    if spans.len() < 2 {
        return (0, Tick::ZERO);
    }
    spans.sort_by_key(|s| s.0);

    let mut merged: Vec<TimeRange> = Vec::new();
    for (s, e) in spans {
        if let Some(last) = merged.last_mut()
            && s <= last.end()
        {
            let new_end = last.end().max(e);
            *last = TimeRange::from_bounds(last.start, new_end);
        } else {
            merged.push(TimeRange::from_bounds(s, e));
        }
    }

    let mut gaps = Vec::new();
    for w in merged.windows(2) {
        if w[1].start > w[0].end() {
            gaps.push(TimeRange::from_bounds(w[0].end(), w[1].start));
        }
    }
    if gaps.is_empty() {
        return (0, Tick::ZERO);
    }

    let mut total = Tick::ZERO;
    for g in gaps.iter().rev() {
        for tr in seq.all_tracks_mut() {
            if tr.locked {
                continue;
            }
            for item in &mut tr.items {
                if item.start >= g.end() && id_set.contains(&item.id) {
                    item.start -= g.duration;
                }
            }
        }
        if ripple_markers {
            crate::sequence_tools::ripple_markers(&mut seq.markers, g.end(), -g.duration);
        }
        total += g.duration;
    }
    (gaps.len(), total)
}

/// Remove gaps between selected clips, on selected clip's track(s), or sequence-wide when none selected.
pub fn remove_gaps_selected(s: &mut Session, _params: &Value) -> Result<Value> {
    let seq = s.active_sequence().ok_or(EngineError::NoSequence)?;
    let selected_ids: Vec<ClipId> = if s.state.linked_selection && !s.state.selection.is_empty() {
        with_links(s, &s.state.selection)
    } else {
        s.state.selection.clone()
    };

    if selected_ids.is_empty() {
        let gaps = crate::sequence_extras::sequence_gaps(seq, None);
        let Some(first) = gaps.first().copied() else {
            return Err(bad("sequence.removeGapsSelected", "no gaps to close"));
        };
        s.edit_sequence("Remove Gaps", |q, _, st| {
            if q.all_tracks().any(|t| t.locked && t.items.iter().any(|i| i.start >= first.end())) {
                return Err(filmcraft_edit::EditError::Locked.into());
            }
            for g in gaps.iter().rev() {
                crate::sequence_extras::close_sequence_gap(q, *g, st.ripple_sequence_markers);
            }
            Ok(())
        })?;
        let closed = gaps.iter().fold(Tick::ZERO, |acc, g| acc + g.duration);
        return Ok(json!({"gaps": gaps.len(), "closed": closed.0}));
    }

    let mut touched_tracks: BTreeSet<TrackId> = BTreeSet::new();
    let mut track_counts: std::collections::HashMap<TrackId, usize> = std::collections::HashMap::new();
    for &cid in &selected_ids {
        if let Some((tid, _)) = seq.find_item(cid) {
            if seq.track(tid).is_some_and(|t| t.locked) {
                return Err(filmcraft_edit::EditError::Locked.into());
            }
            touched_tracks.insert(tid);
            *track_counts.entry(tid).or_insert(0) += 1;
        }
    }

    let multi_track_sync = touched_tracks.len() > 1 && selected_ids.len() >= 2;
    let only_one_per_track = track_counts.values().all(|&n| n < 2);
    let sel_set: HashSet<ClipId> = selected_ids.iter().copied().collect();

    let mut closed_gaps = 0usize;
    let mut closed_ticks = Tick::ZERO;

    s.edit_sequence("Remove Gaps", |q, _, st| {
        if multi_track_sync {
            let (n, d) = close_gaps_multi_track_union(q, &selected_ids, st.ripple_sequence_markers);
            closed_gaps = n;
            closed_ticks = d;
        } else {
            for tid in &touched_tracks {
                if let Some(tr) = q.track_mut(*tid) {
                    let filter = if only_one_per_track { None } else { Some(&sel_set) };
                    let (n, d) = close_track_gaps_in_range(tr, filter);
                    closed_gaps += n;
                    closed_ticks += d;
                }
            }
        }
        Ok(())
    })?;

    if closed_gaps == 0 {
        return Err(bad("sequence.removeGapsSelected", "no gaps to close"));
    }

    Ok(json!({ "gaps": closed_gaps, "closed": closed_ticks.0 }))
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use crate::Session;

    fn setup_sequence_with_three_clips() -> (Session, Vec<u64>) {
        let mut s = Session::default();
        s.execute("file.openDemoProject", json!({})).unwrap();
        s.execute("file.newSequence", json!({"name": "Workflow47", "video": 2, "audio": 1})).unwrap();
        let rate = s.sequence_rate();
        let item = s
            .project
            .items
            .values()
            .find(|i| i.as_media().is_some())
            .map(|i| i.id)
            .unwrap();
        for start_frame in [0i64, 60, 140] {
            s.execute(
                "timeline.place",
                json!({
                    "item": item.0,
                    "track": "V1",
                    "frame": start_frame,
                    "duration": rate.tick_of(24).0
                }),
            )
            .unwrap();
        }
        let ids: Vec<u64> = s.active_sequence().unwrap().video_tracks[0].items.iter().map(|c| c.id.0).collect();
        (s, ids)
    }

    #[test]
    fn select_from_clip_to_end_and_start_work_on_track() {
        let (mut s, ids) = setup_sequence_with_three_clips();
        s.execute("timeline.select", json!({"clips": [ids[1]]})).unwrap();

        let fwd = s.execute("timeline.selectFromClipToEnd", json!({})).unwrap();
        assert!(fwd["selected"].as_u64().unwrap_or(0) >= 2);
        let sel: Vec<u64> = s.state.selection.iter().map(|c| c.0).collect();
        assert!(sel.contains(&ids[1]) && sel.contains(&ids[2]));
        assert!(!sel.contains(&ids[0]));

        s.execute("timeline.select", json!({"clips": [ids[1]]})).unwrap();
        let back = s.execute("timeline.selectFromClipToStart", json!({})).unwrap();
        assert!(back["selected"].as_u64().unwrap_or(0) >= 2);
        let sel_back: Vec<u64> = s.state.selection.iter().map(|c| c.0).collect();
        assert!(sel_back.contains(&ids[0]) && sel_back.contains(&ids[1]));
        assert!(!sel_back.contains(&ids[2]));
    }

    #[test]
    fn remove_gaps_closes_gaps_between_selected_clips() {
        let (mut s, ids) = setup_sequence_with_three_clips();
        s.execute("timeline.select", json!({"clips": [ids[0], ids[1], ids[2]]})).unwrap();

        let res = s.execute("sequence.removeGapsSelected", json!({})).unwrap();
        assert_eq!(res["gaps"].as_u64(), Some(2));

        let items = &s.active_sequence().unwrap().video_tracks[0].items;
        assert_eq!(items[0].end(), items[1].start);
        assert_eq!(items[1].end(), items[2].start);
    }

    #[test]
    fn remove_gaps_fallback_without_selection_closes_sequence_gaps() {
        let (mut s, _) = setup_sequence_with_three_clips();
        s.execute("timeline.select", json!({"clips": []})).unwrap();

        let res = s.execute("sequence.removeGapsSelected", json!({})).unwrap();
        assert_eq!(res["gaps"].as_u64(), Some(2));
        let items = &s.active_sequence().unwrap().video_tracks[0].items;
        assert_eq!(items[0].end(), items[1].start);
        assert_eq!(items[1].end(), items[2].start);
    }
}
