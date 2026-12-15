//! Custom Editor_47 workflow commands for EffectCraft 47:
//! - `layer.selectToEnd`: select unlocked layers extending at/after selection or CTI.
//! - `layer.selectToStart`: select unlocked layers extending at/before selection or CTI.
//! - `layer.removeGaps`: ripple-close chronological time gaps cleanly across layers in one undo step.
//! - `renderQueue.quickWorkArea`: ensure a non-empty work area, queue comp with Work Area, and reveal Render Queue.

use std::collections::HashSet;

use effectcraft_project::{Comp, Layer, LayerId};
use effectcraft_time::Tick;
use serde_json::{Value, json};

use super::layer::select_only;
use super::{CommandSpec, bad, comp_id, frontend, has_comp};
use crate::{EngineError, Result, Session, cmd};

pub fn specs() -> Vec<CommandSpec> {
    vec![
        cmd!(
            "layer.selectToEnd",
            "Select Layers to End",
            ["Layer"],
            Some("Alt+Shift+]"),
            "{}",
            has_comp,
            |s, p| select_layers_direction(s, p, true)
        ),
        cmd!(
            "layer.selectToStart",
            "Select Layers to Start",
            ["Layer"],
            Some("Alt+Shift+["),
            "{}",
            has_comp,
            |s, p| select_layers_direction(s, p, false)
        ),
        cmd!(
            "layer.removeGaps",
            "Remove Gaps (Layers)",
            ["Layer"],
            Some("Alt+Shift+G"),
            "{}",
            has_comp,
            remove_gaps
        ),
        cmd!(
            "renderQueue.quickWorkArea",
            "Quick Render Work Area (47)",
            ["Composition"],
            Some("Alt+Shift+E"),
            "{comp?}",
            has_comp,
            quick_render_work_area
        ),
    ]
}

fn layer_span(l: &Layer) -> (Tick, Tick) {
    (l.in_point.min(l.out_point), l.in_point.max(l.out_point))
}

fn reference_boundary(s: &Session, comp: &Comp, forward: bool) -> Tick {
    let mut found = false;
    let mut boundary = if forward { Tick::MAX } else { Tick::ZERO };
    for &lid in &s.state.selected_layers {
        if let Some(layer) = comp.layer(lid) {
            let (in_p, out_p) = layer_span(layer);
            if forward {
                boundary = boundary.min(in_p);
            } else {
                boundary = boundary.max(out_p);
            }
            found = true;
        }
    }
    if found { boundary } else { s.time() }
}

fn select_layers_direction(s: &mut Session, p: &Value, forward: bool) -> Result<Value> {
    let cid = comp_id(s, p)?;
    let comp = s.project.comp(cid).ok_or(EngineError::NoComp)?;
    let boundary = reference_boundary(s, comp, forward);

    let mut chosen: Vec<LayerId> = Vec::new();
    for layer in &comp.layers {
        if layer.switches.locked || (comp.hide_shy && layer.switches.shy) {
            continue;
        }
        let (start, end) = layer_span(layer);
        let matches = if forward { end > boundary || start >= boundary } else { start < boundary || end <= boundary };
        if matches {
            chosen.push(layer.id);
        }
    }

    select_only(&mut s.state, chosen.clone());
    Ok(json!({
        "selected": chosen.len(),
        "layers": chosen.iter().map(|id| id.0).collect::<Vec<_>>()
    }))
}

fn remove_gaps(s: &mut Session, p: &Value) -> Result<Value> {
    let cid = comp_id(s, p)?;
    let comp = s.project.comp(cid).ok_or(EngineError::NoComp)?;

    let mut scope: HashSet<LayerId> = s
        .state
        .selected_layers
        .iter()
        .copied()
        .filter(|id| comp.layer(*id).is_some_and(|l| !l.switches.locked))
        .collect();
    if scope.len() < 2 {
        scope = comp.layers.iter().filter(|l| !l.switches.locked && !(comp.hide_shy && l.switches.shy)).map(|l| l.id).collect();
    }

    let mut ordered: Vec<(LayerId, Tick, Tick)> = comp
        .layers
        .iter()
        .filter(|l| scope.contains(&l.id))
        .map(|l| {
            let (a, b) = layer_span(l);
            (l.id, a, b)
        })
        .collect();

    if ordered.len() < 2 {
        return Err(bad("layer.removeGaps", "need at least two unlocked layers to close gaps"));
    }

    ordered.sort_by_key(|&(_, start, _)| start);

    // Build sequential shifts so each layer or overlap-cluster closes chronological empty gaps.
    let mut shifts: Vec<(LayerId, Tick)> = Vec::new();
    let mut prev_end = ordered[0].2;
    let mut acc_shift = Tick::ZERO;
    let mut gaps = 0usize;

    for &(id, start, end) in ordered.iter().skip(1) {
        let shifted_start = start - acc_shift;
        if shifted_start > prev_end {
            let gap = shifted_start - prev_end;
            acc_shift += gap;
            gaps += 1;
        }
        if acc_shift > Tick::ZERO {
            shifts.push((id, -acc_shift));
        }
        let shifted_end = end - acc_shift;
        if shifted_end > prev_end {
            prev_end = shifted_end;
        }
    }

    if gaps == 0 {
        return Err(bad("layer.removeGaps", "no gaps to close"));
    }

    s.edit("Remove Gaps", None, |proj, _| {
        let comp = proj.comp_mut(cid).ok_or(EngineError::NoComp)?;
        for (lid, delta) in &shifts {
            if let Some(layer) = comp.layers.iter_mut().find(|l| l.id == *lid) {
                layer.start_time += *delta;
                layer.in_point += *delta;
                layer.out_point += *delta;
            }
        }
        Ok(())
    })?;

    Ok(json!({ "gaps": gaps, "shifted": shifts.len(), "closed": acc_shift.0 }))
}

fn quick_render_work_area(s: &mut Session, p: &Value) -> Result<Value> {
    let cid = comp_id(s, p)?;
    let (start, end, dur) = {
        let comp = s.project.comp(cid).ok_or(EngineError::NoComp)?;
        (comp.work_area.0, comp.work_area.1, comp.duration)
    };
    if end <= start && dur > Tick::ZERO {
        s.edit("Set Work Area", None, |proj, _| {
            if let Some(comp) = proj.comp_mut(cid) {
                comp.work_area = (Tick::ZERO, dur);
            }
            Ok(())
        })?;
    }
    let queued = super::render_queue::specs()
        .into_iter()
        .find(|spec| spec.id == "renderQueue.add")
        .ok_or_else(|| bad("renderQueue.quickWorkArea", "renderQueue.add unavailable"))?;
    let mut add_params = json!({ "timeSpan": "workArea" });
    if let Some(c) = p.get("comp") {
        add_params["comp"] = c.clone();
    }
    let added = (queued.run)(s, &add_params)?;
    let _ = frontend(s, "window.panel", &json!({ "panel": "renderQueue" }));
    Ok(added)
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use crate::Session;

    fn setup_comp_with_gapped_layers() -> (Session, Vec<u64>) {
        let mut s = Session::default();
        s.execute("comp.new", json!({ "name": "EC47", "width": 640, "height": 360, "frameRate": 30, "duration": 10.0 })).unwrap();
        let mut ids = Vec::new();
        for (name, start, end) in [("A", 0.0, 1.0), ("B", 3.0, 4.0), ("C", 6.0, 7.0)] {
            let r = s.execute("layer.newSolid", json!({ "name": name })).unwrap();
            let lid = r["layer"].as_u64().unwrap();
            s.execute("layer.timing", json!({ "layer": lid, "start": start, "in": start, "out": end })).unwrap();
            ids.push(lid);
        }
        (s, ids)
    }

    #[test]
    fn select_to_end_and_start_work_cleanly() {
        let (mut s, ids) = setup_comp_with_gapped_layers();
        s.execute("layer.select", json!({ "layer": ids[1] })).unwrap();

        let fwd = s.execute("layer.selectToEnd", json!({})).unwrap();
        assert_eq!(fwd["selected"].as_u64(), Some(2));
        let raw_fwd: Vec<u64> = s.state.selected_layers.iter().map(|l| l.0).collect();
        assert!(raw_fwd.contains(&ids[1]) && raw_fwd.contains(&ids[2]));
        assert!(!raw_fwd.contains(&ids[0]));

        s.execute("layer.select", json!({ "layer": ids[1] })).unwrap();
        let back = s.execute("layer.selectToStart", json!({})).unwrap();
        assert_eq!(back["selected"].as_u64(), Some(2));
        let raw_back: Vec<u64> = s.state.selected_layers.iter().map(|l| l.0).collect();
        assert!(raw_back.contains(&ids[0]) && raw_back.contains(&ids[1]));
        assert!(!raw_back.contains(&ids[2]));
    }

    #[test]
    fn remove_gaps_closes_layer_gaps_in_one_undo_step() {
        let (mut s, ids) = setup_comp_with_gapped_layers();
        let undo_before = s.history.undo.len();
        s.execute("layer.select", json!({ "layers": ids })).unwrap();

        let res = s.execute("layer.removeGaps", json!({})).unwrap();
        assert_eq!(res["gaps"].as_u64(), Some(2));
        assert_eq!(s.history.undo.len(), undo_before + 1);

        let comp = s.active_comp().unwrap();
        let mut by_in: Vec<_> = comp.layers.iter().map(|l| (l.in_point, l.out_point)).collect();
        by_in.sort_by_key(|p| p.0);
        assert_eq!(by_in[0].1, by_in[1].0);
        assert_eq!(by_in[1].1, by_in[2].0);
    }

    #[test]
    fn quick_render_work_area_queues_work_area() {
        let (mut s, _) = setup_comp_with_gapped_layers();
        let r = s.execute("renderQueue.quickWorkArea", json!({})).unwrap();
        assert!(r["item"].as_u64().is_some());
        assert_eq!(s.project.render_queue.len(), 1);
    }
}
