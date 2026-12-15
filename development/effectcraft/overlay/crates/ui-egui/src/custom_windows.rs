//! Multi-monitor native floating window helpers for EffectCraft 47.

use craft_behavior::dock::Action;
use craft_ui::runtime::windows::{WindowAction, WindowHost};
use egui::{Rect, ViewportId, vec2};
use serde_json::{Value, json};

use crate::EffectcraftApp;
use crate::dock::{PanelKind, WorkspaceExt as _};

#[derive(Clone, Copy, Debug)]
struct PendingMonitorMove {
    panel: PanelKind,
    outer: Rect,
    tries: u8,
}

fn pending_move_id() -> egui::Id {
    egui::Id::unique("effectcraft47.pendingMonitorMove")
}

fn floating_viewport_for_panel(app: &EffectcraftApp, panel: PanelKind) -> Option<ViewportId> {
    let fw = app.ui.dock.layout().floating.iter().find(|w| w.contains(&panel))?;
    fw.panels().into_iter().find_map(|member| app.live_dock.windows.iter().find(|(p, _)| *p == *member).map(|(_, vp)| *vp))
}

/// Toggles the focused panel between docked workspace layout and a standalone native OS window.
pub fn toggle_float_active_panel(app: &mut EffectcraftApp, ctx: &egui::Context) -> Result<Value, String> {
    let panel = app.ui.focused;
    let now_floating = app.set_panel_window(ctx, panel, None)?;
    Ok(json!({ "panel": panel.id(), "floating": now_floating }))
}

/// Cycles focus cleanly across floating OS panel windows and back to the main Timeline panel,
/// raising and activating the target native OS window even across multiple monitors.
pub fn cycle_floating_focus(app: &mut EffectcraftApp, ctx: &egui::Context) -> Result<Value, String> {
    let mut floating: Vec<PanelKind> = Vec::new();
    for p in PanelKind::ALL {
        if app.ui.dock.is_floating(p) && !floating.contains(&p) {
            floating.push(p);
        }
    }
    if floating.is_empty() {
        return Ok(json!({ "focused": app.ui.focused.id(), "floatingCount": 0 }));
    }

    let next = match floating.iter().position(|p| *p == app.ui.focused) {
        Some(idx) if idx + 1 < floating.len() => floating[idx + 1],
        Some(_) => PanelKind::Timeline,
        None => floating[0],
    };
    app.focus_panel(ctx, next);
    app.pending_panel_raise = Some(next);
    let target_vp = floating_viewport_for_panel(app, next).unwrap_or(ViewportId::ROOT);
    let host = WindowHost::of(ctx);
    host.act(target_vp, WindowAction::Restore);
    host.act(target_vp, WindowAction::Focus);
    ctx.request_repaint();
    Ok(json!({ "focused": next.id(), "floatingCount": floating.len() }))
}

/// Floats the focused panel (if docked) and moves its native OS window centered on the next
/// display monitor in `WindowHost::monitors()`, preserving DPI-aware logical bounds.
pub fn move_active_panel_to_next_monitor(app: &mut EffectcraftApp, ctx: &egui::Context) -> Result<Value, String> {
    let panel = app.ui.focused;
    if !app.ui.dock.is_floating(panel) {
        app.set_panel_window(ctx, panel, Some(true))?;
    }

    let host = WindowHost::of(ctx);
    let monitors = host.monitors();
    if monitors.is_empty() {
        app.focus_panel(ctx, panel);
        app.pending_panel_raise = Some(panel);
        return Ok(json!({ "panel": panel.id(), "monitors": 0 }));
    }

    let existing_vp = floating_viewport_for_panel(app, panel);
    let current_mon = existing_vp
        .and_then(|vp| host.monitor_of(vp))
        .or_else(|| host.monitor_of(ViewportId::ROOT));
    let cur_idx = current_mon.as_ref().and_then(|m| monitors.iter().position(|cand| cand.key == m.key)).unwrap_or(0);
    let next_idx = if monitors.len() > 1 { (cur_idx + 1) % monitors.len() } else { cur_idx };
    let Some(target) = monitors.get(next_idx) else {
        app.focus_panel(ctx, panel);
        app.pending_panel_raise = Some(panel);
        return Ok(json!({ "panel": panel.id(), "monitors": 0 }));
    };

    let scale = existing_vp
        .and_then(|vp| host.facts(vp).and_then(|f| f.scale))
        .unwrap_or_else(|| target.scale.max(ctx.pixels_per_point()))
        .max(0.5);
    let work = if let Some(([wx, wy], [ww, wh])) = target.work_px {
        let px = Rect::from_min_size(egui::pos2(wx as f32, wy as f32), vec2(ww as f32, wh as f32));
        Rect::from_min_max(px.min / scale, px.max / scale)
    } else {
        target.points_at(scale)
    };

    let prev_size = app
        .ui
        .dock
        .layout()
        .floating
        .iter()
        .find(|w| w.contains(&panel))
        .map(|w| w.rect.size())
        .unwrap_or_else(|| vec2(640.0, 480.0));
    let target_w = prev_size.x.max(360.0).min((work.width() * 0.85).max(360.0));
    let target_h = prev_size.y.max(260.0).min((work.height() * 0.85).max(260.0));
    let outer = Rect::from_center_size(work.center(), vec2(target_w, target_h));

    let _ = app.apply_dock(Action::move_floating(panel, outer));
    app.focus_panel(ctx, panel);
    app.pending_panel_raise = Some(panel);

    if let Some(vp) = existing_vp {
        host.set_outer(vp, outer);
        host.act(vp, WindowAction::Restore);
        host.act(vp, WindowAction::Focus);
    }
    ctx.data_mut(|d| d.insert_temp(pending_move_id(), PendingMonitorMove { panel, outer, tries: 6 }));
    ctx.request_repaint();

    Ok(json!({
        "panel": panel.id(),
        "monitorIndex": next_idx,
        "monitors": monitors.len(),
        "rect": [outer.min.x, outer.min.y, outer.width(), outer.height()],
    }))
}

/// Completes a queued monitor move once the native OS `ViewportId` for the newly floated panel has spawned.
pub fn apply_pending_monitor_move(app: &mut EffectcraftApp, ctx: &egui::Context) {
    let Some(mut pending) = ctx.data_mut(|d| d.get_temp::<PendingMonitorMove>(pending_move_id())) else {
        return;
    };
    if let Some(vp) = floating_viewport_for_panel(app, pending.panel) {
        let host = WindowHost::of(ctx);
        host.set_outer(vp, pending.outer);
        host.act(vp, WindowAction::Restore);
        host.act(vp, WindowAction::Focus);
        ctx.data_mut(|d| d.remove::<PendingMonitorMove>(pending_move_id()));
    } else if pending.tries > 1 {
        pending.tries -= 1;
        ctx.data_mut(|d| d.insert_temp(pending_move_id(), pending));
        ctx.request_repaint();
    } else {
        ctx.data_mut(|d| d.remove::<PendingMonitorMove>(pending_move_id()));
    }
}

#[cfg(test)]
mod tests {
    use effectcraft_engine::Session;

    use super::{cycle_floating_focus, move_active_panel_to_next_monitor, toggle_float_active_panel};
    use crate::EffectcraftApp;
    use crate::dock::PanelKind;

    #[test]
    fn toggle_float_and_cycle_focus_work_without_error() {
        let mut s = Session::default();
        s.execute("comp.new", serde_json::json!({ "width": 320, "height": 180 })).unwrap();
        let ctx = egui::Context::default();
        let mut app = EffectcraftApp::new(s);
        app.show_panel(PanelKind::Project);
        app.ui.focused = PanelKind::Project;

        let floated = toggle_float_active_panel(&mut app, &ctx).unwrap();
        assert_eq!(floated["floating"], true);

        let cycled = cycle_floating_focus(&mut app, &ctx).unwrap();
        assert!(cycled["floatingCount"].as_u64().unwrap_or(0) >= 1);
        assert_eq!(app.ui.focused, PanelKind::Timeline);

        app.ui.focused = PanelKind::Project;
        let moved = move_active_panel_to_next_monitor(&mut app, &ctx).unwrap();
        assert_eq!(moved["panel"], PanelKind::Project.id());

        app.ui.focused = PanelKind::Project;
        let docked = toggle_float_active_panel(&mut app, &ctx).unwrap();
        assert_eq!(docked["floating"], false);
    }
}
