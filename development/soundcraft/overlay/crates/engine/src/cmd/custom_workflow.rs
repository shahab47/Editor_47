//! Custom workflow commands:
//! - `edit.select_from_event_to_end` (`A`): select clips from the selected event to the end
//!   (within active Edit Groups if grouped, otherwise across the entire timeline).
//! - `edit.select_from_event_to_start` (`Shift+A`): select clips from the selected event to the start
//!   (within active Edit Groups if grouped, otherwise across the entire timeline).
//! - `edit.remove_gaps` (`Shift+G`): remove all gaps between selected clips on a single track.
//! - `edit.remove_gaps_multitrack` (`Alt+Shift+G`): remove shared empty gaps across selected/grouped
//!   tracks while preserving inter-track sync offsets.

use super::{CommandSpec, always, bad, clip_ids_param, has_selection, position_param, range_param, tracks_param};
use crate::edit as ops;
use crate::{Engine, Result, cmd};
use serde_json::{Value, json};
use soundcraft_model::{Clip, ClipId, Session, TrackId};
use soundcraft_time::{Range, Samples};
use std::collections::{HashMap, HashSet};

pub fn specs() -> Vec<CommandSpec> {
    vec![
        cmd!(
            noundo "edit.select_from_event_to_end",
            "Select From Event to End",
            ["Edit", "Selection"],
            None,
            "{clips?} — selects clips from the selected event to the end (active Edit Group if grouped, else entire timeline)",
            has_selection,
            |e, p| select_from_event(e, p, true, "edit.select_from_event_to_end")
        ),
        cmd!(
            noundo "edit.select_from_event_to_start",
            "Select From Event to Start",
            ["Edit", "Selection"],
            None,
            "{clips?} — selects clips from the selected event to the start (active Edit Group if grouped, else entire timeline)",
            has_selection,
            |e, p| select_from_event(e, p, false, "edit.select_from_event_to_start")
        ),
        cmd!(
            "edit.remove_gaps",
            "Remove Gaps (Single Track)",
            ["Edit", "Remove Gaps"],
            None,
            "{clips?} — closes all gaps between 2+ selected unlocked clips on a single track",
            single_track_remove_gaps_enabled,
            remove_gaps
        ),
        cmd!(
            "edit.remove_gaps_multitrack",
            "Remove Gaps (Multi-Track)",
            ["Edit", "Remove Gaps"],
            None,
            "{tracks?, start?, end?} — closes shared empty gaps across selected/grouped tracks while preserving sync",
            multitrack_remove_gaps_enabled,
            remove_gaps_multitrack
        ),
        cmd!(
            noundo "edit.set_export_range",
            "Set Export Range from Selection",
            ["Edit", "Selection"],
            None,
            "{start?, end?} — marks the selected clips / range as the export range; Bounce Mix then renders it even when nothing is selected",
            has_selection,
            set_export_range
        ),
        cmd!(
            noundo "edit.clear_export_range",
            "Clear Export Range",
            ["Edit", "Selection"],
            None,
            "{} — Bounce Mix goes back to the edit selection (or the whole session)",
            always,
            clear_export_range
        ),
    ]
}

/// Keys of the export range in `edit.values`, which the session file keeps.
const EXPORT_START: &str = "export.range.start";
const EXPORT_END: &str = "export.range.end";

/// The export range marked with Set Export Range, if there is one.
pub fn export_range(s: &Session) -> Option<Range> {
    let (a, b) = (s.edit.value(EXPORT_START, f64::NAN), s.edit.value(EXPORT_END, f64::NAN));
    (a.is_finite() && b.is_finite() && a >= 0.0 && b > a).then(|| Range::new(a as Samples, b as Samples))
}

/// What a bounce covers: an explicit `start`/`end`/`length`, else the export range, else the edit selection.
pub(super) fn bounce_range(e: &Engine, id: &str, p: &Value) -> Result<Range> {
    let explicit = ["start", "end", "length"].iter().any(|k| p.get(k).is_some_and(|v| !v.is_null()));
    if !explicit && let Some(r) = export_range(e.session()) {
        return Ok(r);
    }
    range_param(e, id, p)
}

fn set_export_range(e: &mut Engine, p: &Value) -> Result<Value> {
    let id = "edit.set_export_range";
    let mut r = range_param(e, id, p)?;
    if r.is_empty() {
        let s = e.session();
        let mut lo = Samples::MAX;
        let mut hi = Samples::MIN;
        for cid in &s.edit.selected_clips {
            if let Some((_, c)) = s.find_clip(*cid) {
                lo = lo.min(c.start);
                hi = hi.max(c.end());
            }
        }
        if hi > lo {
            r = Range::new(lo.max(0), hi.max(0));
        }
    }
    if r.is_empty() {
        return Err(bad(id, "select the clips or the range to export first"));
    }
    let s = e.session_mut();
    s.edit.values.insert(EXPORT_START.into(), r.start as f64);
    s.edit.values.insert(EXPORT_END.into(), r.end as f64);
    Ok(json!({"start": r.start, "end": r.end}))
}

fn clear_export_range(e: &mut Engine, _: &Value) -> Result<Value> {
    let s = e.session_mut();
    s.edit.values.remove(EXPORT_START);
    s.edit.values.remove(EXPORT_END);
    Ok(json!({}))
}

/// Tracks that `Select From Event to End/Start` spans:
/// - If any anchor track belongs to an active Edit Group, all playlist tracks in those active Edit Groups.
/// - Otherwise, all visible playlist tracks across the entire timeline.
fn target_tracks_for_event(s: &Session, anchor_tracks: &HashSet<TrackId>) -> HashSet<TrackId> {
    let mut grouped = HashSet::new();
    for g in s.groups.iter().filter(|g| g.active && g.edit) {
        if g.members.iter().any(|m| anchor_tracks.contains(m)) {
            grouped.extend(g.members.iter().copied());
        }
    }
    if !grouped.is_empty() {
        grouped.extend(anchor_tracks.iter().copied());
        return s.tracks.iter().filter(|t| t.kind.has_playlist() && grouped.contains(&t.id)).map(|t| t.id).collect();
    }
    s.tracks.iter().filter(|t| !t.hidden && t.kind.has_playlist()).map(|t| t.id).collect()
}

fn select_from_event(e: &mut Engine, p: &Value, to_end: bool, id: &str) -> Result<Value> {
    let anchor_ids = clip_ids_param(e, p);
    let s = e.session();
    let anchors: Vec<(TrackId, Samples)> = anchor_ids.iter().filter_map(|cid| s.find_clip(*cid).map(|(tid, c)| (tid, c.start))).collect();
    if anchors.is_empty() {
        return Err(bad(id, "select a clip first"));
    }
    let anchor_start = if to_end {
        anchors.iter().map(|&(_, st)| st).min()
    } else {
        anchors.iter().map(|&(_, st)| st).max()
    };
    let Some(anchor_start) = anchor_start else {
        return Err(bad(id, "select a clip first"));
    };

    let anchor_tracks: HashSet<TrackId> = anchors.iter().map(|&(tid, _)| tid).collect();
    let targets = target_tracks_for_event(s, &anchor_tracks);

    let mut matched: Vec<(Samples, usize, ClipId, TrackId, Samples)> = Vec::new();
    for (track_idx, track) in s.tracks.iter().enumerate() {
        if !targets.contains(&track.id) {
            continue;
        }
        for c in track.clips() {
            let hit = if to_end { c.start >= anchor_start } else { c.start <= anchor_start };
            if hit {
                matched.push((c.start, track_idx, c.id, track.id, c.end()));
            }
        }
    }
    if matched.is_empty() {
        return Err(bad(id, "no matching clips found"));
    }

    matched.sort_by_key(|&(start, track_idx, cid, _, _)| (start, track_idx, cid.0));
    let mut range_start = Samples::MAX;
    let mut range_end = Samples::MIN;
    let mut track_set: HashSet<TrackId> = HashSet::new();
    let mut selected_clips = Vec::with_capacity(matched.len());
    for (st, _, cid, tid, en) in matched {
        range_start = range_start.min(st);
        range_end = range_end.max(en);
        track_set.insert(tid);
        selected_clips.push(cid);
    }

    let selected_tracks: Vec<TrackId> = s.tracks.iter().filter(|t| track_set.contains(&t.id)).map(|t| t.id).collect();
    let range = Range::new(range_start.max(0), range_end.max(0));

    let ed = &mut e.session_mut().edit;
    ed.selected_clips = selected_clips;
    ed.selected_tracks = selected_tracks;
    ed.selection = range;
    if ed.link_timeline_edit {
        ed.timeline_selection = range;
    }

    Ok(json!({
        "clips": ed.selected_clips,
        "tracks": ed.selected_tracks,
        "selection": ed.selection,
    }))
}

fn single_track_remove_gaps_enabled(e: &Engine) -> std::result::Result<(), String> {
    let s = e.session();
    let mut track: Option<TrackId> = None;
    let mut count = 0usize;
    for cid in &s.edit.selected_clips {
        let Some((tid, c)) = s.find_clip(*cid) else { continue };
        if c.time_locked || c.edit_locked {
            continue;
        }
        match track {
            None => {
                track = Some(tid);
                count = 1;
            }
            Some(prev) if prev == tid => count += 1,
            Some(_) => return Err("select clips on a single track only".into()),
        }
    }
    if track.is_some() && count >= 2 {
        Ok(())
    } else {
        Err("select two or more unlocked clips on a single track".into())
    }
}

fn expand_active_edit_groups(s: &Session, set: &mut HashSet<TrackId>) {
    if set.is_empty() {
        return;
    }
    for g in s.groups.iter().filter(|g| g.active && g.edit) {
        if g.members.iter().any(|m| set.contains(m)) {
            set.extend(g.members.iter().copied());
        }
    }
}

fn resolve_multitrack_targets(e: &Engine, p: &Value, cmd_id: &str) -> Result<Vec<TrackId>> {
    let s = e.session();
    if p.get("tracks").is_some() || p.get("track").is_some() {
        let explicit: HashSet<TrackId> = tracks_param(e, cmd_id, p)?.into_iter().collect();
        return Ok(s
            .tracks
            .iter()
            .filter(|t| t.kind.has_playlist() && explicit.contains(&t.id))
            .map(|t| t.id)
            .collect());
    }

    let mut set: HashSet<TrackId> = s
        .edit
        .selected_tracks
        .iter()
        .copied()
        .filter(|tid| s.track(*tid).is_some_and(|t| t.kind.has_playlist()))
        .collect();
    expand_active_edit_groups(s, &mut set);

    if set.len() < 2 {
        let mut clip_tracks: HashSet<TrackId> = s
            .edit
            .selected_clips
            .iter()
            .filter_map(|cid| s.find_clip(*cid).map(|(tid, _)| tid))
            .filter(|tid| s.track(*tid).is_some_and(|t| t.kind.has_playlist()))
            .collect();
        expand_active_edit_groups(s, &mut clip_tracks);
        set.extend(clip_tracks);
    }

    // If the user toggled an Edit Group active in the Groups list before clicking any track,
    // use active multi-track Edit Groups directly when no track/clip selection is active.
    if set.is_empty() {
        for g in s.groups.iter().filter(|g| g.active && g.edit) {
            let playlist_members: Vec<TrackId> = g
                .members
                .iter()
                .copied()
                .filter(|tid| s.track(*tid).is_some_and(|t| t.kind.has_playlist()))
                .collect();
            if playlist_members.len() >= 2 {
                set.extend(playlist_members);
            }
        }
    }

    Ok(s.tracks
        .iter()
        .filter(|t| t.kind.has_playlist() && set.contains(&t.id))
        .map(|t| t.id)
        .collect())
}

fn multitrack_remove_gaps_enabled(e: &Engine) -> std::result::Result<(), String> {
    let Ok(targets) = resolve_multitrack_targets(e, &Value::Null, "edit.remove_gaps_multitrack") else {
        return Err("select two or more tracks or an active group".into());
    };
    if targets.len() >= 2 {
        Ok(())
    } else {
        Err("select two or more tracks or an active group".into())
    }
}

fn shift_for_gaps(pos: Samples, gaps: &[(Samples, Samples)]) -> Samples {
    gaps.iter().filter(|&&(_, b)| b <= pos).map(|&(a, b)| b - a).sum()
}

fn is_single_clip_leftover_selection(s: &Session) -> bool {
    s.edit.selected_clips.len() == 1
        && s.find_clip(s.edit.selected_clips[0]).is_some_and(|(_, c)| c.range() == s.edit.selection)
}

fn remove_gaps(e: &mut Engine, p: &Value) -> Result<Value> {
    let id = "edit.remove_gaps";
    let ids = clip_ids_param(e, p);
    let mut by_track: HashMap<TrackId, Vec<ClipId>> = HashMap::new();
    for cid in &ids {
        if let Some((tid, _)) = e.session().find_clip(*cid) {
            by_track.entry(tid).or_default().push(*cid);
        }
    }
    if by_track.is_empty() {
        return Err(bad(id, "select two or more clips on a single track"));
    }
    if by_track.len() > 1 {
        return Err(bad(id, "Remove Gaps works on a single track; select clips on one track"));
    }
    let Some((track, track_clip_ids)) = by_track.into_iter().next() else {
        return Err(bad(id, "select two or more clips on a single track"));
    };

    let selected_set: HashSet<ClipId> = track_clip_ids.into_iter().collect();
    let mut sel: Vec<Clip> = e
        .session()
        .track(track)
        .map_or_else(Vec::new, |tr| {
            tr.clips().iter().filter(|c| selected_set.contains(&c.id) && !c.time_locked && !c.edit_locked).cloned().collect()
        });
    if sel.len() < 2 {
        return Err(bad(id, "select two or more unlocked clips on a single track"));
    }
    sel.sort_by_key(|c| (c.start, c.id.0));

    let s = e.session_mut();
    if let Some(pl) = s.track_mut(track).and_then(|tr| tr.playlist_mut()) {
        pl.clips.retain(|c| !selected_set.contains(&c.id));
    }

    let start_pos = sel.first().map_or(0, |c| c.start).max(0);
    let mut cur = start_pos;
    let mut kept_ids = Vec::with_capacity(sel.len());
    for mut c in sel {
        c.start = cur;
        cur = c.end();
        kept_ids.push(c.id);
        ops::place_clip(s, track, c);
    }

    let range = Range::new(start_pos, cur);
    s.edit.selected_tracks = vec![track];
    s.edit.selected_clips.clone_from(&kept_ids);
    s.edit.selection = range;
    if s.edit.link_timeline_edit {
        s.edit.timeline_selection = range;
    }

    Ok(json!({
        "track": track,
        "clips": kept_ids.len(),
        "selection": range,
    }))
}

fn remove_gaps_multitrack(e: &mut Engine, p: &Value) -> Result<Value> {
    let id = "edit.remove_gaps_multitrack";
    let targets = resolve_multitrack_targets(e, p, id)?;
    if targets.len() < 2 {
        return Err(bad(id, "select two or more tracks or an active group"));
    }

    let explicit_start = position_param(e, id, p, "start")?;
    let explicit_end = position_param(e, id, p, "end")?;
    let explicit_range = match (explicit_start, explicit_end) {
        (Some(a), Some(b)) if b > a => Some(Range::new(a.max(0), b.max(0))),
        (Some(_), Some(_)) | (Some(_), None) | (None, Some(_)) => {
            return Err(bad(id, "pass both `start` and `end` with `end > start`"));
        }
        (None, None) => None,
    };

    let s = e.session();
    let mut intervals: Vec<(Samples, Samples)> = Vec::new();
    let mut global_min = Samples::MAX;
    let mut global_max = Samples::MIN;
    let mut total_clips = 0usize;

    for tid in &targets {
        let Some(tr) = s.track(*tid) else { continue };
        for c in tr.clips() {
            let st = c.start.max(0);
            let en = c.end().max(0);
            total_clips += 1;
            global_min = global_min.min(st);
            global_max = global_max.max(en);
            if en > st {
                intervals.push((st, en));
            }
        }
    }

    if total_clips < 2 || intervals.len() < 2 {
        return Err(bad(id, "no gaps between clips on the selected tracks"));
    }

    intervals.sort_by_key(|&(st, en)| (st, en));
    let mut occupied: Vec<(Samples, Samples)> = Vec::with_capacity(intervals.len());
    for (st, en) in intervals {
        if let Some(last) = occupied.last_mut()
            && st <= last.1
        {
            last.1 = last.1.max(en);
        } else {
            occupied.push((st, en));
        }
    }

    if occupied.len() < 2 {
        return Err(bad(id, "no shared empty gaps between clips across the selected tracks"));
    }

    let scan_range = if let Some(r) = explicit_range {
        r
    } else if !s.edit.selection.is_empty() && !is_single_clip_leftover_selection(s) {
        s.edit.selection
    } else {
        Range::new(global_min.max(0), global_max.max(0))
    };

    let mut gaps: Vec<(Samples, Samples)> = Vec::new();
    for pair in occupied.windows(2) {
        let a = pair[0].1.max(scan_range.start);
        let b = pair[1].0.min(scan_range.end);
        if a < b {
            gaps.push((a, b));
        }
    }

    if gaps.is_empty() {
        return Err(bad(id, "no shared empty gaps between clips in the target range"));
    }

    let first_gap_end = gaps[0].1;
    for tid in &targets {
        let Some(tr) = s.track(*tid) else { continue };
        if tr.clips().iter().any(|c| c.start >= first_gap_end && (c.time_locked || c.edit_locked)) {
            return Err(bad(id, "cannot preserve sync across time-locked or edit-locked clips"));
        }
    }

    let total_removed: Samples = gaps.iter().map(|&(a, b)| b - a).sum();
    let s = e.session_mut();
    let move_auto = s.edit.automation_follows_edit;

    for tid in &targets {
        let Some(tr) = s.track_mut(*tid) else { continue };
        if let Some(pl) = tr.playlist_mut() {
            for c in &mut pl.clips {
                let d = shift_for_gaps(c.start, &gaps);
                if d > 0 {
                    c.start = c.start.saturating_sub(d);
                }
            }
            pl.sort();
        }
        if move_auto {
            for lane in &mut tr.automation {
                lane.points.retain(|pt| !gaps.iter().any(|&(a, b)| pt.at >= a && pt.at < b));
                for pt in &mut lane.points {
                    let d = shift_for_gaps(pt.at, &gaps);
                    if d > 0 {
                        pt.at = pt.at.saturating_sub(d);
                    }
                }
                lane.points.sort_by_key(|p| p.at);
                lane.points.dedup_by_key(|p| p.at);
            }
        }
    }

    s.edit.selected_tracks = targets.clone();
    if !s.edit.selection.is_empty() {
        let st = s.edit.selection.start.saturating_sub(shift_for_gaps(s.edit.selection.start, &gaps));
        let en = s.edit.selection.end.saturating_sub(shift_for_gaps(s.edit.selection.end, &gaps)).max(st);
        let range = Range::new(st, en);
        s.edit.selection = range;
        if s.edit.link_timeline_edit {
            s.edit.timeline_selection = range;
        }
    }

    Ok(json!({
        "tracks": targets,
        "gaps_removed": gaps.len(),
        "samples_removed": total_removed,
        "selection": s.edit.selection,
    }))
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;
    use soundcraft_model::{ChannelFormat, SourceId, TrackKind};

    fn test_engine() -> (Engine, TrackId, TrackId, TrackId, Vec<ClipId>) {
        let mut s = Session::default();
        let src = SourceId(1);
        let t1 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Host"));
        let t2 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Guest"));
        let t3 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Music"));

        let make_clip = |s: &mut Session, t: TrackId, name: &str, start: Samples, len: Samples| -> ClipId {
            let id = s.new_clip_id();
            ops::place_clip(s, t, Clip::audio(id, name, src, 0, start, len));
            id
        };

        let c1 = make_clip(&mut s, t1, "H1", 0, 100);
        let c2 = make_clip(&mut s, t1, "H2", 200, 100);
        let c3 = make_clip(&mut s, t1, "H3", 500, 100);
        let c4 = make_clip(&mut s, t2, "G1", 50, 100);
        let c5 = make_clip(&mut s, t2, "G2", 300, 100);
        let c6 = make_clip(&mut s, t3, "M1", 0, 100);
        let c7 = make_clip(&mut s, t3, "M2", 400, 100);

        (Engine::new(s), t1, t2, t3, vec![c1, c2, c3, c4, c5, c6, c7])
    }

    #[test]
    fn select_from_event_to_end_without_groups_selects_entire_timeline() {
        let (mut e, _, _, _, c) = test_engine();
        // Anchor on H2 (start=200) -> should select H2(200), G2(300), M2(400), H3(500).
        e.execute("edit.select", &json!({"clips": [c[1].0]})).unwrap();
        e.execute("edit.select_from_event_to_end", &json!({})).unwrap();
        let got = &e.session().edit.selected_clips;
        assert_eq!(got, &vec![c[1], c[4], c[6], c[2]]);
        assert_eq!(e.session().edit.selection, Range::new(200, 600));
    }

    #[test]
    fn select_from_event_to_start_without_groups_selects_entire_timeline() {
        let (mut e, _, _, _, c) = test_engine();
        // Anchor on H2 (start=200) -> should select H1(0), M1(0), G1(50), H2(200).
        e.execute("edit.select", &json!({"clips": [c[1].0]})).unwrap();
        e.execute("edit.select_from_event_to_start", &json!({})).unwrap();
        let got: HashSet<ClipId> = e.session().edit.selected_clips.iter().copied().collect();
        let want: HashSet<ClipId> = [c[0], c[5], c[3], c[1]].into_iter().collect();
        assert_eq!(got, want);
        assert_eq!(e.session().edit.selection, Range::new(0, 300));
    }

    #[test]
    fn select_from_event_respects_active_edit_group_only() {
        let (mut e, t1, t2, _, c) = test_engine();
        e.execute("track.group", &json!({"name": "Voices", "tracks": [t1.0, t2.0], "edit": true, "mix": false})).unwrap();
        // Anchor on H2 (start=200, in Voices group) -> selects H2(200), G2(300), H3(500), excluding Music M2(400).
        e.execute("edit.select", &json!({"clips": [c[1].0]})).unwrap();
        e.execute("edit.select_from_event_to_end", &json!({})).unwrap();
        assert_eq!(e.session().edit.selected_clips, vec![c[1], c[4], c[2]]);

        // Deactivate group -> falls back to entire timeline (includes M2).
        e.session_mut().groups[0].active = false;
        e.execute("edit.select", &json!({"clips": [c[1].0]})).unwrap();
        e.execute("edit.select_from_event_to_end", &json!({})).unwrap();
        assert_eq!(e.session().edit.selected_clips, vec![c[1], c[4], c[6], c[2]]);
    }

    #[test]
    fn remove_gaps_closes_gaps_on_single_track_and_undoes_in_one_step() {
        let (mut e, t1, _, _, c) = test_engine();
        e.execute("edit.select", &json!({"clips": [c[0].0, c[1].0, c[2].0]})).unwrap();
        e.execute("edit.remove_gaps", &json!({})).unwrap();
        let starts: Vec<(Samples, Samples)> = e.session().track(t1).unwrap().clips().iter().map(|x| (x.start, x.end())).collect();
        assert_eq!(starts, vec![(0, 100), (100, 200), (200, 300)]);
        assert_eq!(e.session().edit.selection, Range::new(0, 300));
        assert_eq!(e.undo_label(), Some("Remove Gaps (Single Track)"));

        assert!(e.undo());
        let restored: Vec<Samples> = e.session().track(t1).unwrap().clips().iter().map(|x| x.start).collect();
        assert_eq!(restored, vec![0, 200, 500]);
    }

    #[test]
    fn remove_gaps_enable_state_requires_two_unlocked_clips_on_one_track() {
        let (mut e, _, _, _, c) = test_engine();
        let spec = crate::find_command("edit.remove_gaps").unwrap();
        assert!((spec.enabled)(&e).is_err());

        e.execute("edit.select", &json!({"clips": [c[0].0]})).unwrap();
        assert!((spec.enabled)(&e).is_err());

        e.execute("edit.select", &json!({"clips": [c[0].0, c[3].0]})).unwrap();
        assert!((spec.enabled)(&e).is_err());

        e.execute("edit.select", &json!({"clips": [c[0].0, c[1].0]})).unwrap();
        assert!((spec.enabled)(&e).is_ok());
    }

    #[test]
    fn remove_gaps_multitrack_preserves_sync_offset_and_lead_in() {
        let mut s = Session::default();
        let src = SourceId(1);
        let t1 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Track 1"));
        let t2 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Track 2"));
        let t3 = s.add_track(TrackKind::Audio, ChannelFormat::Mono, Some("Other"));

        let mut place = |t: TrackId, name: &str, start: Samples, len: Samples| {
            let id = s.new_clip_id();
            ops::place_clip(&mut s, t, Clip::audio(id, name, src, 0, start, len));
            id
        };
        // Lead-in 0..20 untouched; 20..110 busy; shared gap 110..120 (10 units);
        // Track 2 resumes at 120, Track 1 resumes 5 units later at 125 (5-unit sync offset!).
        place(t1, "A1", 20, 90);
        place(t1, "A2", 125, 55);
        place(t2, "B1", 20, 90);
        place(t2, "B2", 120, 60);
        place(t3, "C1", 500, 50);

        let mut e = Engine::new(s);
        let mt_spec = crate::find_command("edit.remove_gaps_multitrack").unwrap();
        assert!((mt_spec.enabled)(&e).is_err());

        // Single track selected -> still disabled.
        e.execute("edit.select", &json!({"tracks": [t1.0]})).unwrap();
        assert!((mt_spec.enabled)(&e).is_err());

        // Select Track 1 & Track 2 -> enabled.
        e.execute("edit.select", &json!({"tracks": [t1.0, t2.0]})).unwrap();
        assert!((mt_spec.enabled)(&e).is_ok());

        let res = e.execute("edit.remove_gaps_multitrack", &json!({})).unwrap();
        assert_eq!(res["gaps_removed"], 1);
        assert_eq!(res["samples_removed"], 10);

        let t1_starts: Vec<Samples> = e.session().track(t1).unwrap().clips().iter().map(|c| c.start).collect();
        let t2_starts: Vec<Samples> = e.session().track(t2).unwrap().clips().iter().map(|c| c.start).collect();
        assert_eq!(t1_starts, vec![20, 115]); // 125 - 10 = 115
        assert_eq!(t2_starts, vec![20, 110]); // 120 - 10 = 110 (5-unit sync diff preserved!)
        assert_eq!(e.session().track(t3).unwrap().clips()[0].start, 500);
        assert_eq!(e.undo_label(), Some("Remove Gaps (Multi-Track)"));

        assert!(e.undo());
        let restored_t1: Vec<Samples> = e.session().track(t1).unwrap().clips().iter().map(|c| c.start).collect();
        let restored_t2: Vec<Samples> = e.session().track(t2).unwrap().clips().iter().map(|c| c.start).collect();
        assert_eq!(restored_t1, vec![20, 125]);
        assert_eq!(restored_t2, vec![20, 120]);
    }

    #[test]
    fn remove_gaps_multitrack_supports_active_group_without_clip_selection() {
        let (mut e, t1, t2, t3, _) = test_engine();
        // t1: (0..100), (200..300), (500..600); t2: (50..150), (300..400).
        // Occupied union on {t1, t2}: [0..150], [200..400], [500..600] -> gaps [150..200] (50) and [400..500] (100).
        e.execute("track.group", &json!({"name": "Dialog", "tracks": [t1.0, t2.0], "edit": true, "mix": false})).unwrap();
        e.execute("edit.select_none", &json!({})).unwrap();
        // Clear track selection to simulate toggling a group active directly.
        e.session_mut().edit.selected_tracks.clear();

        let mt_spec = crate::find_command("edit.remove_gaps_multitrack").unwrap();
        assert!((mt_spec.enabled)(&e).is_ok());

        e.execute("edit.remove_gaps_multitrack", &json!({})).unwrap();
        let t1_starts: Vec<Samples> = e.session().track(t1).unwrap().clips().iter().map(|c| c.start).collect();
        let t2_starts: Vec<Samples> = e.session().track(t2).unwrap().clips().iter().map(|c| c.start).collect();
        // 200 -> 150 (-50), 300 -> 250 (-50), 500 -> 350 (-150); H1(0), G1(50) unchanged.
        assert_eq!(t1_starts, vec![0, 150, 350]);
        assert_eq!(t2_starts, vec![50, 250]);
        // Untouched Music track stays at (0, 400).
        let t3_starts: Vec<Samples> = e.session().track(t3).unwrap().clips().iter().map(|c| c.start).collect();
        assert_eq!(t3_starts, vec![0, 400]);
    }

    #[test]
    fn export_range_is_bounced_until_cleared_and_explicit_params_win() {
        let (mut e, _, _, _, c) = test_engine();
        e.execute("edit.select", &json!({"clips": [c[1].0, c[2].0]})).unwrap();
        e.execute("edit.set_export_range", &json!({})).unwrap();
        assert_eq!(export_range(e.session()), Some(Range::new(200, 600)));

        // The mark outlives the selection it was made from.
        e.execute("edit.select_none", &json!({})).unwrap();
        assert_eq!(bounce_range(&e, "file.bounce_mix", &json!({})).unwrap(), Range::new(200, 600));
        assert_eq!(bounce_range(&e, "file.bounce_mix", &json!({"start": 0, "end": 50})).unwrap(), Range::new(0, 50));

        e.execute("edit.clear_export_range", &json!({})).unwrap();
        assert_eq!(export_range(e.session()), None);
        assert!(bounce_range(&e, "file.bounce_mix", &json!({})).unwrap().is_empty());
    }

    #[test]
    fn remove_gaps_multitrack_respects_selection_range_automation_and_locked_clips() {
        let (mut e, t1, t2, _, _) = test_engine();
        // t1: (0..100), (200..300), (500..600); t2: (50..150), (300..400).
        // Shared gaps are [150..200] (50) and [400..500] (100).
        // Set track volume automation points across [170] (in removed gap) and [450] (after).
        e.execute("automation.set_point", &json!({"track": t1.0, "param": "volume", "at": 170, "value": -6.0})).unwrap();
        e.execute("automation.set_point", &json!({"track": t1.0, "param": "volume", "at": 520, "value": -3.0})).unwrap();

        // Restrict selection to [120..250] so ONLY [150..200] collapses while later clips still shift by -50!
        e.execute("edit.select", &json!({"tracks": [t1.0, t2.0], "start": 120, "end": 250})).unwrap();
        let res = e.execute("edit.remove_gaps_multitrack", &json!({})).unwrap();
        assert_eq!(res["gaps_removed"], 1);
        assert_eq!(res["samples_removed"], 50);

        let t1_starts: Vec<Samples> = e.session().track(t1).unwrap().clips().iter().map(|c| c.start).collect();
        let t2_starts: Vec<Samples> = e.session().track(t2).unwrap().clips().iter().map(|c| c.start).collect();
        assert_eq!(t1_starts, vec![0, 150, 450]);
        assert_eq!(t2_starts, vec![50, 250]);

        let vol = e.session().track(t1).unwrap().lane(&soundcraft_model::AutoParam::Volume).unwrap();
        assert!(vol.points.iter().all(|p| p.at != 170), "automation inside removed gap should clear");
        assert!(vol.points.iter().any(|p| p.at == 470), "automation after removed gap shifts 520->470: {:?}", vol.points);

        // Locking a downstream clip refuses to break sync.
        let lock_id = e.session().track(t1).unwrap().clips()[2].id;
        e.session_mut().track_mut(t1).unwrap().playlist_mut().unwrap().clips.iter_mut().find(|c| c.id == lock_id).unwrap().time_locked = true;
        e.execute("edit.select", &json!({"tracks": [t1.0, t2.0], "start": 300, "end": 500})).unwrap();
        assert!(e.execute("edit.remove_gaps_multitrack", &json!({})).is_err());
    }

    #[test]
    fn remove_gaps_refuses_multi_track_selection() {
        let (mut e, _, _, _, c) = test_engine();
        e.execute("edit.select", &json!({"clips": [c[0].0, c[3].0]})).unwrap();
        assert!(e.execute("edit.remove_gaps", &json!({})).is_err());
    }
}
