//! Clip Gain Line enhancements:
//! - Shows the gain line on ALL audio clips (including 0.0 dB clips) in normal `waveform` view
//!   whenever `View › Clip › Clip Gain Line` (`view.clip.gain_line`) is enabled, as well as in
//!   `clip_gain` view.
//! - Makes the gain line and its breakpoints directly editable (drag line up/down, Ctrl+Click or
//!   Pencil to add breakpoints, drag breakpoints, Alt+Click to delete breakpoints) in `waveform`
//!   view too, instead of restricting edits to `track.view == "clip_gain"`.
//! - Displays a live dB readout badge and vertical resize cursor while dragging the gain line or a
//!   breakpoint.

use super::{Clip, Gesture, Session, SoundApp, Track, regular};
use egui::{Align2, Color32, CornerRadius, CursorIcon, LayerId, Order, Rect, Stroke, StrokeKind, pos2, vec2};

/// Whether `clip` should draw its gain line in `track`'s lane.
pub(super) fn show_gain_line(s: &Session, track: &Track, clip: &Clip) -> bool {
    s.edit.flag("view.clip.gain_line")
        && clip.is_audio()
        && track.view != "blocks"
        && (matches!(track.view.as_str(), "waveform" | "clip_gain") || !clip.gain_env.is_empty() || clip.gain_db.abs() > 0.01)
}

/// Whether `track`'s lane allows editing the clip gain line and its breakpoints.
pub(super) fn is_editable(s: &Session, track: &Track) -> bool {
    s.edit.flag("view.clip.gain_line") && matches!(track.view.as_str(), "waveform" | "clip_gain")
}

/// Shows vertical resize cursor and live dB badge while dragging a clip gain line or breakpoint.
pub(super) fn draw_drag_feedback(app: &SoundApp, ctx: &egui::Context) {
    let s = app.engine.session();
    let db = match app.gesture {
        Some(Gesture::GainLine { clip, .. }) => s.find_clip(clip).map(|(_, c)| c.gain_db),
        Some(Gesture::GainPoint { clip, at, .. }) => s.find_clip(clip).map(|(_, c)| c.gain_db + c.env_db_at(at)),
        _ => return,
    };
    ctx.set_cursor_icon(CursorIcon::ResizeVertical);
    let (Some(db), Some(p)) = (db, ctx.pointer_latest_pos()) else { return };
    let screen = ctx.content_rect();
    let box_size = vec2(62.0, 20.0);
    let x = (p.x + 12.0).clamp(screen.min.x + 4.0, (screen.max.x - box_size.x - 4.0).max(screen.min.x + 4.0));
    let y = (p.y - 28.0).clamp(screen.min.y + 4.0, (screen.max.y - box_size.y - 4.0).max(screen.min.y + 4.0));
    let rect = Rect::from_min_size(pos2(x, y), box_size);
    let painter = ctx.layer_painter(LayerId::new(Order::Tooltip, egui::Id::unique("custom_gain_line_db")));
    painter.rect(
        rect,
        CornerRadius::same(3),
        Color32::from_rgb(38, 38, 40),
        Stroke::new(1.0, Color32::from_rgb(10, 10, 10)),
        StrokeKind::Inside,
    );
    painter.text(rect.center(), Align2::CENTER_CENTER, format!("{db:+.1} dB"), regular(10.5), crate::theme::Tokens::current().counter_text);
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::super::layout::{rect, sample_at, x_of};
    use crate::{Services, SoundApp};
    use egui::{Event, Modifiers, PointerButton, Pos2, RawInput, Rect, Shape, pos2, vec2};
    use serde_json::json;
    use soundcraft_model::{Clip, ClipId, TrackId};

    fn frame(ctx: &egui::Context, app: &mut SoundApp, modifiers: Modifiers, mut events: Vec<Event>) {
        events.insert(0, Event::ModifiersChanged(modifiers));
        let raw = RawInput { screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))), events, ..Default::default() };
        ctx.run_ui(raw, |ui| {
            app.logic(ui.ctx());
            app.ui(ui);
        })
        .textures_delta
        .clear();
    }

    fn button(pos: Pos2, pressed: bool, modifiers: Modifiers) -> Event {
        Event::PointerButton { pos, button: PointerButton::Primary, pressed, modifiers }
    }

    fn click(ctx: &egui::Context, app: &mut SoundApp, at: Pos2, modifiers: Modifiers) {
        frame(ctx, app, modifiers, vec![Event::PointerMoved(at)]);
        frame(ctx, app, modifiers, vec![button(at, true, modifiers)]);
        frame(ctx, app, modifiers, vec![button(at, false, modifiers)]);
        frame(ctx, app, Modifiers::NONE, vec![]);
    }

    fn drag_up(ctx: &egui::Context, app: &mut SoundApp, from: Pos2, dy: f32) {
        let none = Modifiers::NONE;
        frame(ctx, app, none, vec![Event::PointerMoved(from)]);
        frame(ctx, app, none, vec![button(from, true, none)]);
        for k in [3.0, 6.0, dy / 2.0, dy] {
            frame(ctx, app, none, vec![Event::PointerMoved(from - vec2(0.0, k))]);
        }
        frame(ctx, app, none, vec![button(from - vec2(0.0, dy), false, none)]);
        frame(ctx, app, none, vec![]);
    }

    #[test]
    fn custom_clip_gain_line_shows_on_all_zero_db_audio_clips_in_waveform_view() {
        let mut s = soundcraft_engine::demo::demo_engine().session().clone();
        let kick_idx = s.tracks.iter().position(|t| t.name == "Kick").unwrap();
        let keys_idx = s.tracks.iter().position(|t| t.name == "Keys").unwrap();
        assert_eq!(s.tracks[kick_idx].view, "waveform");
        let zero_clip = Clip::audio(ClipId(9901), "Zero", s.sources[0].id, 0, 0, 48_000);
        let midi_clip = s.tracks[keys_idx].clips()[0].clone();

        // When View > Clip > Clip Gain Line is OFF -> hidden and not editable.
        s.edit.set_flag("view.clip.gain_line", false);
        assert!(!super::show_gain_line(&s, &s.tracks[kick_idx], &zero_clip));
        assert!(!super::is_editable(&s, &s.tracks[kick_idx]));

        // With View > Clip > Clip Gain Line ON, every 0 dB audio clip in waveform view shows & edits it.
        s.edit.set_flag("view.clip.gain_line", true);
        assert!(super::show_gain_line(&s, &s.tracks[kick_idx], &zero_clip));
        assert!(super::is_editable(&s, &s.tracks[kick_idx]));
        assert!(!super::show_gain_line(&s, &s.tracks[keys_idx], &midi_clip));

        // Blocks view hides it.
        s.tracks[kick_idx].view = "blocks".into();
        assert!(!super::show_gain_line(&s, &s.tracks[kick_idx], &zero_clip));
        assert!(!super::is_editable(&s, &s.tracks[kick_idx]));
    }

    #[test]
    fn custom_clip_gain_line_is_drawn_and_editable_on_zero_db_clips_in_waveform_view() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("track.height", json!({"tracks": ["Kick"], "height": "large"})).unwrap();
        // Stay in default `waveform` view with default `smart` tool — just enable Clip Gain Line!
        assert_eq!(app.engine.session().track_by_name("Kick").unwrap().view, "waveform");
        app.run("view.clip_gain_line", json!({"value": true})).unwrap();

        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        frame(&ctx, &mut app, Modifiers::NONE, vec![]);
        frame(&ctx, &mut app, Modifiers::NONE, vec![]);

        let s = app.engine.session().clone();
        let kick = s.track_by_name("Kick").unwrap();
        assert!(kick.clips().len() >= 2, "demo Kick has multiple clips");
        let clip = kick.clips()[0].clone();
        assert!((clip.gain_db - 0.0).abs() < 1e-6);

        let tl = rect(app.edit_layout.timeline);
        let row = app.edit_layout.rows.iter().find(|(id, _)| *id == kick.id.0).unwrap().1;
        let lane = Rect::from_min_max(pos2(tl.min.x, row[1]), pos2(tl.max.x, row[1] + kick.height.points()));
        let (cx0, cx1) = (x_of(&s, tl, clip.start).max(tl.min.x), x_of(&s, tl, clip.end()).min(tl.max.x));
        assert!(cx1 - cx0 > 80.0);

        // Verify the white gain line path is painted inside every visible 0 dB clip in waveform view.
        let gain_col = egui::epaint::ColorMode::Solid(egui::Color32::from_rgba_unmultiplied(255, 255, 255, 170));
        let mut line_count = 0usize;
        ctx.run_ui(
            RawInput { screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))), ..Default::default() },
            |ui| {
                app.logic(ui.ctx());
                app.ui(ui);
            },
        )
        .textures_delta
        .clear();
        let clip2 = kick.clips()[1].clone();
        let c2_x0 = x_of(&s, tl, clip2.start).max(tl.min.x);
        let c2_x1 = x_of(&s, tl, clip2.end()).min(tl.max.x);
        assert!(c2_x1 > c2_x0);
        // Paint check via lane line_points on both 0 dB clips:
        let mut output = ctx.run_ui(
            RawInput { screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))), ..Default::default() },
            |ui| {
                app.logic(ui.ctx());
                app.ui(ui);
            },
        );
        output.textures_delta.clear();
        for cs in &output.shapes {
            if let Shape::Path(p) = &cs.shape
                && p.stroke.color == gain_col
                && p.points.iter().any(|q| lane.contains(*q))
            {
                line_count += 1;
            }
        }
        assert!(line_count >= 2, "expected gain lines painted on multiple 0 dB clips in waveform view, got {line_count}");

        // Dragging the 0 dB gain line up in `waveform` view raises `clip.gain_db` in one undo step.
        let on_line = pos2(cx0 + (cx1 - cx0) * 0.3, lane.center().y);
        drag_up(&ctx, &mut app, on_line, 20.0);
        let raised = app.engine.session().find_clip(clip.id).unwrap().1.gain_db;
        assert!(raised > 0.0, "dragging gain line in waveform view should raise gain_db, got {raised}");
        app.run("edit.undo", json!({})).unwrap();
        assert_eq!(app.engine.session().find_clip(clip.id).unwrap().1.gain_db, 0.0);

        // Ctrl+Click adds a breakpoint, dragging it raises the local level, Alt+Click deletes it.
        let at = pos2(cx0 + (cx1 - cx0) * 0.6, lane.center().y + lane.height() * 0.25);
        click(&ctx, &mut app, at, Modifiers::COMMAND);
        let bp_count = app.engine.session().find_clip(clip.id).unwrap().1.gain_env.len();
        assert!(bp_count > 0, "Ctrl+Click in waveform view must add a gain breakpoint");

        let rel = sample_at(app.engine.session(), tl, at.x) - clip.start;
        let before_pt = app.engine.session().find_clip(clip.id).unwrap().1.env_db_at(rel);
        drag_up(&ctx, &mut app, at, 25.0);
        let after_pt = app.engine.session().find_clip(clip.id).unwrap().1.env_db_at(rel);
        assert!(after_pt > before_pt, "dragging breakpoint in waveform view must raise level ({before_pt} -> {after_pt})");

        click(&ctx, &mut app, at - vec2(0.0, 25.0), Modifiers::ALT);
        assert!(app.engine.session().find_clip(clip.id).unwrap().1.gain_env.len() < bp_count, "Alt+Click must remove breakpoint");
        let _ = TrackId(0);
    }
}
