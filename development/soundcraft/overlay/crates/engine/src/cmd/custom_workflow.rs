//! Custom workflow commands:
//! - `edit.select_from_event_to_end` (`A`): select clips from the selected event to the end
//!   (within active Edit Groups if grouped, otherwise across the entire timeline).
//! - `edit.select_from_event_to_start` (`Shift+A`): select clips from the selected event to the start
//!   (within active Edit Groups if grouped, otherwise across the entire timeline).
//! - `edit.remove_gaps` (`Shift+G`): remove all gaps between selected clips on a single track.

use super::{CommandSpec, always, bad, clip_ids_param, has_selection, range_param};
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
            "Remove Gaps",
            ["Edit"],
            None,
            "{clips?} — closes all gaps between selected clips on a single track",
            has_selection,
            remove_gaps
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
        assert_eq!(e.undo_label(), Some("Remove Gaps"));

        assert!(e.undo());
        let restored: Vec<Samples> = e.session().track(t1).unwrap().clips().iter().map(|x| x.start).collect();
        assert_eq!(restored, vec![0, 200, 500]);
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
    fn remove_gaps_refuses_multi_track_selection() {
        let (mut e, _, _, _, c) = test_engine();
        e.execute("edit.select", &json!({"clips": [c[0].0, c[3].0]})).unwrap();
        assert!(e.execute("edit.remove_gaps", &json!({})).is_err());
    }
}
