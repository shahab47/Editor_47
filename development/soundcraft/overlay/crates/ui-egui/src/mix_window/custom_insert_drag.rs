//! Drag-and-drop reordering, cross-track moving, and Alt+Drag copying of mixer insert slots:
//! - Drag any occupied insert slot (A–J) onto an empty slot to move it, or onto an occupied slot
//!   to swap both plugins — within the same track or across different tracks.
//! - Hold `Alt` while dropping to copy the plugin with all parameters, bypass state, preset name,
//!   and captured third-party VST3/CLAP binary state in one atomic Undo step.
//! - Works in both the Mix window (single or separate multi-monitor window) and Edit window insert
//!   columns, with a 4 px drag slop guard, live drop-target highlight, and floating ghost pill.

use crate::SoundApp;
use egui::{Align2, Color32, CornerRadius, CursorIcon, Id, LayerId, Order, PointerButton, Pos2, Rect, Response, Stroke, StrokeKind, Ui, pos2, vec2};
use serde_json::json;
use soundcraft_model::TrackId;

/// Pointer movement required before a slot press turns into an insert drag (protects plain clicks).
const DRAG_SLOP_PX: f32 = 4.0;

#[derive(Clone, Default)]
struct InsertDragState {
    from: Option<(TrackId, usize)>,
    label: String,
    origin: Pos2,
    active: bool,
    frame: u64,
    suppressed_click_frame: u64,
    prev_targets: Vec<(TrackId, usize, Rect)>,
    curr_targets: Vec<(TrackId, usize, Rect)>,
}

fn state_id(ctx: &egui::Context) -> Id {
    Id::unique("soundcraft.custom_insert_drag.state").with(ctx.viewport_id())
}

fn roll_frame(state: &mut InsertDragState, frame: u64) {
    if state.frame != frame {
        state.prev_targets = std::mem::take(&mut state.curr_targets);
        state.frame = frame;
    }
}

fn hit_target(state: &InsertDragState, pos: Pos2) -> Option<(TrackId, usize)> {
    state
        .curr_targets
        .iter()
        .chain(state.prev_targets.iter())
        .find(|(_, _, r)| r.contains(pos))
        .map(|&(t, s, _)| (t, s))
}

fn paint_ghost(ctx: &egui::Context, pos: Pos2, label: &str, copy: bool) {
    let painter = ctx.layer_painter(LayerId::new(Order::Tooltip, Id::unique("soundcraft.custom_insert_drag.ghost")));
    let text = if copy { format!("+ {label}") } else { label.to_owned() };
    let font = crate::theme::bold(10.5);
    let galley = painter.layout_no_wrap(text, font, Color32::WHITE);
    let pad = vec2(8.0, 4.0);
    let size = galley.size() + pad * 2.0;
    let rect = Rect::from_min_size(pos + vec2(12.0, -size.y * 0.5), size);
    let bg = if copy { Color32::from_rgba_unmultiplied(24, 62, 42, 232) } else { Color32::from_rgba_unmultiplied(24, 48, 66, 232) };
    let border = if copy { Color32::from_rgb(90, 230, 145) } else { Color32::from_rgb(80, 215, 255) };
    painter.rect(rect, CornerRadius::same(4), bg, Stroke::new(1.5, border), StrokeKind::Inside);
    painter.galley(pos2(rect.min.x + pad.x, rect.center().y - galley.size().y * 0.5), galley, Color32::WHITE);
}

fn close_native_if_open(app: &SoundApp, at: (TrackId, usize)) {
    if let Some(p) = &app.player
        && p.editor_open(at.0, at.1)
    {
        p.close_editor(at.0, at.1);
    }
}

fn remap_slot(slot: (TrackId, usize), from: (TrackId, usize), to: (TrackId, usize)) -> (TrackId, usize) {
    if slot == from {
        to
    } else if slot == to {
        from
    } else {
        slot
    }
}

/// Transfers (moves/swaps, or copies when `copy` is true) an insert plugin from `from` to `to`,
/// preserving live third-party plugin state and keeping open plugin windows consistent.
pub(crate) fn perform_transfer(app: &mut SoundApp, from: (TrackId, usize), to: (TrackId, usize), copy: bool) {
    if from == to {
        return;
    }
    // Capture latest unsaved third-party plugin parameters/state before moving or copying.
    app.capture_plugin_states();
    if copy {
        close_native_if_open(app, to);
        if app.ui.plugin_windows.contains(&to) {
            app.close_plugin_window(to);
        }
    } else {
        close_native_if_open(app, from);
        close_native_if_open(app, to);
        for w in &mut app.ui.plugin_windows {
            *w = remap_slot(*w, from, to);
        }
        if let Some(r) = app.ui.reusable_plugin_window {
            app.ui.reusable_plugin_window = Some(remap_slot(r, from, to));
        }
    }
    let params = json!({
        "track": from.0.0,
        "to_track": to.0.0,
        "from": from.1,
        "to": to.1,
        "copy": copy,
    });
    if let Err(e) = app.run("mix.insert_move", params) {
        app.ui.status = crate::localization::error_text(&e);
    }
}

/// Lightweight view of a rendered insert slot passed into [`handle_slot`].
pub(super) struct SlotView<'a> {
    pub(super) track: TrackId,
    pub(super) slot: usize,
    pub(super) rect: Rect,
    /// `Some(short_name)` when the slot holds a plugin; `None` when empty.
    pub(super) label: Option<&'a str>,
}

/// Registers every rendered insert slot as a potential drop target and drives drag start,
/// highlight visuals, ghost pill, and drop completion. Returns `true` if a drag was active so
/// the caller suppresses click-to-open on release.
pub(super) fn handle_slot(app: &mut SoundApp, ui: &mut Ui, resp: &Response, view: SlotView<'_>) -> bool {
    let ctx = ui.ctx().clone();
    let frame = ctx.cumulative_frame_nr();
    let (track, slot, r) = (view.track, view.slot, view.rect);
    let (pointer_pos, primary_down, alt_held) = ctx.input(|i| (i.pointer.latest_pos(), i.pointer.primary_down(), i.modifiers.alt));

    let key = state_id(&ctx);
    let mut state = ctx.data(|d| d.get_temp::<InsertDragState>(key)).unwrap_or_default();
    roll_frame(&mut state, frame);
    state.curr_targets.push((track, slot, r));

    if let Some(label) = view.label
        && resp.drag_started_by(PointerButton::Primary)
    {
        state.from = Some((track, slot));
        state.label = label.to_owned();
        state.origin = pointer_pos.unwrap_or_else(|| r.center());
        state.active = false;
    }

    let mut was_active = state.active || state.suppressed_click_frame == frame;
    let mut completed: Option<((TrackId, usize), (TrackId, usize), bool)> = None;
    if let Some(from) = state.from {
        if let Some(p) = pointer_pos
            && !state.active
            && p.distance(state.origin) >= DRAG_SLOP_PX
        {
            state.active = true;
            was_active = true;
        }
        if state.active {
            ctx.set_cursor_icon(if alt_held { CursorIcon::Copy } else { CursorIcon::Grabbing });
            if from == (track, slot) {
                // Dim source slot subtly and render floating ghost pill above all tracks.
                ui.painter().rect_filled(r.expand(1.0), CornerRadius::same(2), Color32::from_black_alpha(95));
                if let Some(p) = pointer_pos {
                    paint_ghost(&ctx, p, &state.label, alt_held);
                }
            } else if pointer_pos.is_some_and(|p| r.contains(p)) {
                let col = if alt_held { Color32::from_rgb(90, 230, 145) } else { Color32::from_rgb(80, 215, 255) };
                ui.painter().rect_stroke(r.expand(1.5), CornerRadius::same(2), Stroke::new(2.0, col), StrokeKind::Outside);
                if alt_held {
                    ui.painter().text(r.right_center() - vec2(4.0, 0.0), Align2::RIGHT_CENTER, "+", crate::theme::bold(10.0), col);
                }
            }
        }
        if !primary_down {
            if state.active {
                state.suppressed_click_frame = frame;
                if let Some(p) = pointer_pos
                    && let Some(target) = hit_target(&state, p)
                    && target != from
                {
                    completed = Some((from, target, alt_held));
                }
            }
            state.from = None;
            state.active = false;
            state.label.clear();
        }
    }

    ctx.data_mut(|d| d.insert_temp(key, state));
    if let Some((from, to, copy)) = completed {
        perform_transfer(app, from, to, copy);
    }
    was_active
}

/// Safety-net frame finalizer for the Mix window: completes/clears a drag even if the source slot
/// was scrolled off-screen before release.
pub(super) fn finish_frame(app: &mut SoundApp, ctx: &egui::Context) {
    let (pointer_pos, primary_down, alt_held) = ctx.input(|i| (i.pointer.latest_pos(), i.pointer.primary_down(), i.modifiers.alt));
    let key = state_id(ctx);
    let mut state = match ctx.data(|d| d.get_temp::<InsertDragState>(key)) {
        Some(s) if s.from.is_some() => s,
        _ => return,
    };
    let mut completed = None;
    if let Some(from) = state.from {
        if state.active
            && primary_down
            && let Some(p) = pointer_pos
        {
            paint_ghost(ctx, p, &state.label, alt_held);
        }
        if !primary_down {
            if state.active {
                state.suppressed_click_frame = ctx.cumulative_frame_nr();
                if let Some(p) = pointer_pos
                    && let Some(target) = hit_target(&state, p)
                    && target != from
                {
                    completed = Some((from, target, alt_held));
                }
            }
            state.from = None;
            state.active = false;
            state.label.clear();
            ctx.data_mut(|d| d.insert_temp(key, state));
        }
    }
    if let Some((from, to, copy)) = completed {
        perform_transfer(app, from, to, copy);
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::Services;

    #[test]
    fn custom_insert_drag_moves_and_swaps_within_same_track_with_undo() {
        let mut app = SoundApp::new(soundcraft_engine::Engine::default(), None, Services::default());
        app.run("track.new", json!({"kind": "audio", "name": "Host"})).unwrap();
        let tid = app.engine.session().tracks[0].id;
        app.run("mix.insert", json!({"track": tid.0, "slot": 1, "plugin": "gain"})).unwrap();
        app.run("mix.insert_param", json!({"track": tid.0, "slot": 1, "param": "gain", "value": 4.5})).unwrap();

        // Move slot B (1) -> slot D (3) (empty target):
        perform_transfer(&mut app, (tid, 1), (tid, 3), false);
        assert!(app.engine.session().track(tid).unwrap().mixer.inserts[1].is_none());
        let moved = app.engine.session().track(tid).unwrap().mixer.inserts[3].as_ref().unwrap();
        assert_eq!(moved.plugin, "gain");
        assert!((moved.params["gain"] - 4.5).abs() < 1e-4);

        // Undo moves it straight back to slot B (1):
        app.run("edit.undo", json!({})).unwrap();
        assert!(app.engine.session().track(tid).unwrap().mixer.inserts[3].is_none());
        assert_eq!(app.engine.session().track(tid).unwrap().mixer.inserts[1].as_ref().unwrap().plugin, "gain");

        // Occupied-to-occupied swap on same track (slot B <-> slot C):
        app.run("mix.insert", json!({"track": tid.0, "slot": 2, "plugin": "compressor"})).unwrap();
        perform_transfer(&mut app, (tid, 1), (tid, 2), false);
        assert_eq!(app.engine.session().track(tid).unwrap().mixer.inserts[1].as_ref().unwrap().plugin, "compressor");
        assert_eq!(app.engine.session().track(tid).unwrap().mixer.inserts[2].as_ref().unwrap().plugin, "gain");
    }

    #[test]
    fn custom_insert_drag_moves_and_copies_across_tracks_preserving_params_and_state() {
        let mut app = SoundApp::new(soundcraft_engine::Engine::default(), None, Services::default());
        app.run("track.new", json!({"kind": "audio", "name": "Host"})).unwrap();
        app.run("track.new", json!({"kind": "audio", "name": "Guest"})).unwrap();
        let t1 = app.engine.session().tracks[0].id;
        let t2 = app.engine.session().tracks[1].id;
        app.run("mix.insert", json!({"track": t1.0, "slot": 1, "plugin": "gain"})).unwrap();
        app.run("mix.insert_param", json!({"track": t1.0, "slot": 1, "param": "gain", "value": -6.0})).unwrap();
        app.run("mix.insert_bypass", json!({"track": t1.0, "slot": 1, "value": true})).unwrap();
        let state_b64 = soundcraft_model::b64::encode(b"plugin-state-47");
        app.run("mix.insert_state", json!({"track": t1.0, "slot": 1, "state": state_b64})).unwrap();

        // Alt+Drag copy from Host slot B (1) -> Guest slot D (3):
        perform_transfer(&mut app, (t1, 1), (t2, 3), true);
        assert!(app.engine.session().track(t1).unwrap().mixer.inserts[1].is_some(), "copy keeps source");
        let copied = app.engine.session().track(t2).unwrap().mixer.inserts[3].as_ref().unwrap();
        assert_eq!(copied.plugin, "gain");
        assert!(copied.bypass);
        assert!((copied.params["gain"] + 6.0).abs() < 1e-4);
        assert_eq!(copied.state.as_deref(), Some(state_b64.as_str()));

        // Plain drag cross-track move from Host slot B (1) -> Guest slot A (0):
        perform_transfer(&mut app, (t1, 1), (t2, 0), false);
        assert!(app.engine.session().track(t1).unwrap().mixer.inserts[1].is_none(), "move empties source");
        let moved = app.engine.session().track(t2).unwrap().mixer.inserts[0].as_ref().unwrap();
        assert_eq!(moved.plugin, "gain");
        assert_eq!(moved.state.as_deref(), Some(state_b64.as_str()));

        // Cross-track swap (occupied <-> occupied) with single Undo step:
        app.run("mix.insert", json!({"track": t1.0, "slot": 0, "plugin": "compressor"})).unwrap();
        perform_transfer(&mut app, (t1, 0), (t2, 0), false);
        assert_eq!(app.engine.session().track(t1).unwrap().mixer.inserts[0].as_ref().unwrap().plugin, "gain");
        assert_eq!(app.engine.session().track(t2).unwrap().mixer.inserts[0].as_ref().unwrap().plugin, "compressor");
        app.run("edit.undo", json!({})).unwrap();
        assert_eq!(app.engine.session().track(t1).unwrap().mixer.inserts[0].as_ref().unwrap().plugin, "compressor");
        assert_eq!(app.engine.session().track(t2).unwrap().mixer.inserts[0].as_ref().unwrap().plugin, "gain");
    }

    #[test]
    fn custom_insert_drag_remaps_open_plugin_windows_when_slot_moves() {
        let mut app = SoundApp::new(soundcraft_engine::Engine::default(), None, Services::default());
        let _ = app.run("track.new", json!({"kind": "audio", "name": "Host"}));
        let tid = app.engine.session().tracks[0].id;
        let _ = app.run("mix.insert", json!({"track": tid.0, "slot": 1, "plugin": "gain"}));
        app.show_plugin_window((tid, 1), false);
        assert_eq!(app.ui.reusable_plugin_window, Some((tid, 1)));

        perform_transfer(&mut app, (tid, 1), (tid, 4), false);
        assert_eq!(app.ui.reusable_plugin_window, Some((tid, 4)));
        assert!(app.ui.plugin_windows.contains(&(tid, 4)));
        assert!(!app.ui.plugin_windows.contains(&(tid, 1)));
    }
}
