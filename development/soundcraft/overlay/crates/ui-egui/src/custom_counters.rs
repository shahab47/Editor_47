//! Double-click-editable transport & selection counters (Main, Start, End, Length, Sub).
//!
//! Preserves the exact visual layout and small `▼` format-selector dropdowns of the stock
//! SoundCraft counters bar while making every numeric readout editable inline via double-click:
//! - **Main Counter** & **Sub Counter**: double-click the digits, type a position in the active
//!   counter format (e.g. `1:25.500`, `1:25`, `90`, `48000`, `2|1|000`, `00:01:00:00`), press
//!   `Enter` to move the playhead (`transport.locate`).
//! - **Start**: double-click to edit selection start (clamps `end >= start`).
//! - **End**: double-click to edit selection end (clamps `start <= end`).
//! - **Length**: double-click to edit selection length (`end = start + length`).
//! - **Arrow buttons (`▼`)**: untouched — single click opens the time-format dropdown
//!   (`view.main_counter` / `view.sub_counter`), and right-clicking a counter also opens it.

use crate::SoundApp;
use crate::theme::{Tokens, mono, regular};
use egui::{
    Align2, Color32, CornerRadius, CursorIcon, Id, Key, Rect, Sense, Stroke, StrokeKind, pos2,
    vec2,
};
use serde_json::json;
use soundcraft_model::Session;
use soundcraft_time::{Samples, TimeFormat, format_length};

#[derive(Clone, Copy, PartialEq, Eq, Default)]
enum CounterField {
    #[default]
    Main,
    Start,
    End,
    Length,
    Sub,
}

impl CounterField {
    fn key(self) -> &'static str {
        match self {
            CounterField::Main => "main",
            CounterField::Start => "start",
            CounterField::End => "end",
            CounterField::Length => "length",
            CounterField::Sub => "sub",
        }
    }

    fn label(self) -> &'static str {
        match self {
            CounterField::Main => "Main Counter",
            CounterField::Start => "Selection Start",
            CounterField::End => "Selection End",
            CounterField::Length => "Selection Length",
            CounterField::Sub => "Sub Counter",
        }
    }
}

/// Parses a timeline position string in `fmt` (supporting `h:mm:ss(.ms)` as well as `m:ss(.ms)` and
/// plain seconds when in `TimeFormat::MinSecs`).
pub(crate) fn parse_position_flexible(
    s: &Session,
    text: &str,
    fmt: TimeFormat,
) -> Option<Samples> {
    let trimmed = text.trim();
    if trimmed.is_empty() {
        return None;
    }
    if let Ok(samples) = s.parse_position(trimmed, fmt) {
        return Some(samples.max(0));
    }
    if fmt == TimeFormat::MinSecs {
        let parts: Vec<&str> = trimmed.split(':').collect();
        if parts.len() == 3
            && let (Ok(h), Ok(m), Ok(sec)) = (
                parts[0].trim().parse::<f64>(),
                parts[1].trim().parse::<f64>(),
                parts[2].trim().parse::<f64>(),
            )
            && h.is_finite()
            && m.is_finite()
            && sec.is_finite()
            && h >= 0.0
            && m >= 0.0
            && sec >= 0.0
        {
            return Some(s.sample_rate.samples(h * 3600.0 + m * 60.0 + sec).max(0));
        }
    }
    None
}

/// Parses a duration string in `fmt` starting at `start` (matching `soundcraft_time::format_length`).
pub(crate) fn parse_length_flexible(
    s: &Session,
    text: &str,
    fmt: TimeFormat,
    start: Samples,
) -> Option<Samples> {
    let trimmed = text.trim();
    if trimmed.is_empty() {
        return None;
    }
    if fmt != TimeFormat::BarsBeats {
        return parse_position_flexible(s, trimmed, fmt);
    }
    let parts: Vec<i64> = trimmed
        .split(['|', '.', ' '])
        .filter(|p| !p.is_empty())
        .map(str::parse::<i64>)
        .collect::<Result<_, _>>()
        .ok()?;
    if parts.is_empty() || parts.len() > 3 || parts.iter().any(|p| *p < 0) {
        return None;
    }
    let from = s.tempo.samples_to_ticks(start, s.sample_rate);
    let meter = s.tempo.meter_at_tick(from);
    let part = |i: usize, unit: i64| parts.get(i).copied().unwrap_or(0).checked_mul(unit);
    let ticks = part(0, meter.ticks_per_bar())?
        .checked_add(part(1, meter.ticks_per_beat())?)?
        .checked_add(part(2, 1)?)?;
    Some(
        s.tempo
            .tick_to_samples(from.checked_add(ticks)?, s.sample_rate)
            .saturating_sub(start),
    )
}

fn context_format_menu(
    app: &mut SoundApp,
    resp: &egui::Response,
    current: TimeFormat,
    command: &str,
) {
    egui::Popup::context_menu(resp).show(|ui| {
        for f in TimeFormat::ALL {
            if ui
                .selectable_label(current == f, crate::localization::text(f.label()))
                .clicked()
            {
                let _ = app.run(command, json!({"format": f.id()}));
            }
        }
    });
}

fn apply_field_commit(app: &mut SoundApp, field: CounterField, text: &str) -> bool {
    let (main_fmt, sub_fmt, sel) = {
        let s = app.engine.session();
        (
            s.edit.main_counter,
            s.edit.sub_counter.unwrap_or(TimeFormat::Samples),
            s.edit.selection,
        )
    };
    match field {
        CounterField::Main => {
            let Some(at) = parse_position_flexible(app.engine.session(), text, main_fmt) else {
                return false;
            };
            let _ = app.run("transport.locate", json!({"at": at.max(0)}));
            true
        }
        CounterField::Sub => {
            let Some(at) = parse_position_flexible(app.engine.session(), text, sub_fmt) else {
                return false;
            };
            let _ = app.run("transport.locate", json!({"at": at.max(0)}));
            true
        }
        CounterField::Start => {
            let Some(start) = parse_position_flexible(app.engine.session(), text, main_fmt) else {
                return false;
            };
            let start = start.max(0);
            if sel.is_empty() {
                let _ = app.run("edit.select", json!({"start": start, "end": start}));
                let _ = app.run("transport.locate", json!({"at": start}));
            } else {
                let end = sel.end.max(start);
                let _ = app.run("edit.select", json!({"start": start, "end": end}));
            }
            true
        }
        CounterField::End => {
            let Some(end) = parse_position_flexible(app.engine.session(), text, main_fmt) else {
                return false;
            };
            let end = end.max(0);
            let start = sel.start.min(end);
            let _ = app.run("edit.select", json!({"start": start, "end": end}));
            true
        }
        CounterField::Length => {
            let Some(len) =
                parse_length_flexible(app.engine.session(), text, main_fmt, sel.start)
            else {
                return false;
            };
            let end = sel.start.saturating_add(len.max(0));
            let _ = app.run("edit.select", json!({"start": sel.start, "end": end}));
            true
        }
    }
}

/// Renders one counter numeric slot (`text_rect`) with double-click-to-edit inline `TextEdit`.
/// Returns the interaction response when idle so callers can attach context menus or tooltips.
fn counter_value_slot(
    app: &mut SoundApp,
    ui: &mut egui::Ui,
    base_id: Id,
    field: CounterField,
    hit_rect: Rect,
    text_pos: egui::Pos2,
    display_text: String,
    font_size: f32,
) -> Option<egui::Response> {
    let t = Tokens::current();
    let active_id = base_id.with("active_counter");
    let text_id = base_id.with("counter_edit_text");
    let bad_id = base_id.with("counter_edit_bad");

    let active_field: Option<CounterField> = ui.data(|d| d.get_temp::<CounterField>(active_id));
    let mut is_editing = active_field == Some(field);
    let mut started = false;
    let mut idle_resp = None;

    if !is_editing {
        let resp = ui
            .interact(hit_rect, base_id.with(field.key()), Sense::click())
            .on_hover_cursor(CursorIcon::Text);
        if resp.hovered() {
            ui.painter()
                .rect_filled(hit_rect, 2.0, Color32::from_rgba_premultiplied(255, 255, 255, 14));
        }
        ui.painter().text(
            text_pos,
            Align2::RIGHT_CENTER,
            &display_text,
            mono(font_size),
            t.counter_text,
        );
        if resp.double_clicked() {
            is_editing = true;
            started = true;
            ui.data_mut(|d| {
                d.insert_temp(active_id, field);
                d.insert_temp(text_id, display_text.clone());
                d.insert_temp(bad_id, false);
            });
        } else {
            idle_resp = Some(resp.on_hover_text(format!(
                "{}: double-click to type time",
                field.label()
            )));
        }
    }

    if is_editing {
        let mut text: String = ui
            .data(|d| d.get_temp(text_id))
            .unwrap_or(display_text);
        let is_bad: bool = ui.data(|d| d.get_temp(bad_id)).unwrap_or(false);
        let edit_rect = hit_rect.expand2(vec2(1.0, 1.0));
        ui.painter().rect(
            edit_rect,
            CornerRadius::same(2),
            t.counter_bg,
            Stroke::new(
                1.0,
                if is_bad {
                    Color32::from_rgb(220, 70, 70)
                } else {
                    t.accent
                },
            ),
            StrokeKind::Inside,
        );
        let mut child = ui.new_child(egui::UiBuilder::new().id_salt(base_id.with(("child", field.key()))).max_rect(hit_rect));
        child.visuals_mut().override_text_color = Some(t.counter_text);
        let edit_font_size = (font_size - 2.0).max(10.0);
        let edit = egui::TextEdit::singleline(&mut text)
            .id(base_id.with(("editor", field.key())))
            .frame(egui::Frame::NONE)
            .align(Align2::RIGHT_CENTER)
            .font(mono(edit_font_size))
            .desired_width(hit_rect.width());
        let mut out = edit.show(&mut child);
        let edit_resp = crate::widgets::named_text_field(out.response.response.clone(), field.label());

        if started {
            edit_resp.request_focus();
            let all = egui::text::CCursorRange::two(
                egui::text::CCursor::new(0),
                egui::text::CCursor::new(text.chars().count()),
            );
            out.state.cursor.set_char_range(Some(all));
            out.state.store(ui.ctx(), edit_resp.id);
        }

        let (enter, escape) = ui.input(|i| {
            (
                i.key_pressed(Key::Enter),
                i.key_pressed(Key::Escape),
            )
        });
        let lost_focus = !started && edit_resp.lost_focus();
        let unfocused = !started && !edit_resp.has_focus() && !lost_focus;

        if escape || unfocused {
            ui.data_mut(|d| {
                d.remove_temp::<CounterField>(active_id);
                d.insert_temp(bad_id, false);
            });
        } else if enter && edit_resp.has_focus() {
            if apply_field_commit(app, field, &text) {
                ui.data_mut(|d| {
                    d.remove_temp::<CounterField>(active_id);
                    d.insert_temp(bad_id, false);
                });
            } else {
                ui.data_mut(|d| d.insert_temp(bad_id, true));
                edit_resp.request_focus();
            }
        } else if lost_focus {
            let _ = apply_field_commit(app, field, &text);
            ui.data_mut(|d| {
                d.remove_temp::<CounterField>(active_id);
                d.insert_temp(bad_id, false);
            });
        } else {
            if out.response.changed() {
                ui.data_mut(|d| d.insert_temp(bad_id, false));
            }
            ui.data_mut(|d| d.insert_temp(text_id, text));
        }
    }

    idle_resp
}

/// Renders Main, Selection (`Start`, `End`, `Length`) and `Sub` counters with their untouched `▼`
/// time-format dropdown arrows and inline double-click numeric entry.
pub fn show(app: &mut SoundApp, ui: &mut egui::Ui) {
    let t = Tokens::current();
    let (main_fmt, sub_fmt, sel, len_txt) = {
        let s = app.engine.session();
        let mf = s.edit.main_counter;
        let sf = s.edit.sub_counter.unwrap_or(TimeFormat::Samples);
        let sel = s.edit.selection;
        (
            mf,
            sf,
            sel,
            format_length(sel.start, sel.len(), mf, s.sample_rate, &s.tempo, s.frame_rate),
        )
    };
    let pos = app.position();
    let main_txt = crate::toolbar::fmt_pos(app, pos, main_fmt);
    let sub_txt = crate::toolbar::fmt_pos(app, pos, sub_fmt);
    let start_txt = crate::toolbar::fmt_pos(app, sel.start, main_fmt);
    let end_txt = crate::toolbar::fmt_pos(app, sel.end, main_fmt);

    let (r, _) = ui.allocate_exact_size(vec2(318.0, 64.0), Sense::hover());
    let base_id = ui.scope_id().with("custom_counters");
    ui.painter().rect(
        r,
        CornerRadius::same(4),
        t.counter_bg,
        Stroke::new(1.0, t.counter_border),
        StrokeKind::Inside,
    );

    // Main counter: numbers on the left (double-click to edit), `▼` arrow on the right (format menu).
    let main_r = Rect::from_min_max(r.min, pos2(r.min.x + 180.0, r.min.y + 44.0));
    let main_num_r = Rect::from_min_max(
        pos2(main_r.min.x + 6.0, main_r.min.y + 4.0),
        pos2(main_r.max.x - 16.0, main_r.max.y - 4.0),
    );
    let main_arrow_r = Rect::from_min_max(
        pos2(main_r.max.x - 16.0, main_r.min.y + 2.0),
        pos2(main_r.max.x, main_r.max.y - 2.0),
    );
    if let Some(main_resp) = counter_value_slot(
        app,
        ui,
        base_id,
        CounterField::Main,
        main_num_r,
        pos2(main_r.max.x - 18.0, main_r.center().y),
        main_txt,
        26.0,
    ) {
        context_format_menu(app, &main_resp, main_fmt, "view.main_counter");
    }
    let arrow_resp = ui
        .interact(main_arrow_r, ui.scope_id().with("main_counter"), Sense::click())
        .on_hover_cursor(CursorIcon::PointingHand)
        .on_hover_text(crate::localization::text("Main counter format"));
    if arrow_resp.hovered() {
        ui.painter()
            .rect_filled(main_arrow_r, 2.0, Color32::from_rgba_premultiplied(255, 255, 255, 16));
    }
    crate::icons::draw(
        ui.painter(),
        Rect::from_center_size(pos2(main_r.max.x - 9.0, main_r.center().y), vec2(10.0, 10.0)),
        "triangle_down",
        t.text_dim,
    );
    crate::toolbar::format_menu(app, &arrow_resp, main_fmt, "view.main_counter");

    // Start / End / Length selection rows (each value double-click-editable).
    let rows = [
        (CounterField::Start, "Start", start_txt),
        (CounterField::End, "End", end_txt),
        (CounterField::Length, "Length", len_txt),
    ];
    for (i, (field, label, val)) in rows.into_iter().enumerate() {
        let y = r.min.y + 10.0 + i as f32 * 13.0;
        ui.painter().text(
            pos2(r.min.x + 214.0, y),
            Align2::RIGHT_CENTER,
            crate::localization::text(label),
            regular(11.0),
            t.counter_label,
        );
        let val_r = Rect::from_min_max(pos2(r.min.x + 218.0, y - 6.5), pos2(r.max.x - 4.0, y + 6.5));
        let _ = counter_value_slot(
            app,
            ui,
            base_id,
            field,
            val_r,
            pos2(r.max.x - 8.0, y),
            val,
            11.0,
        );
    }

    // Sub counter row: numbers editable via double-click, `▼` arrow keeps `view.sub_counter` menu.
    let y = r.max.y - 11.0;
    ui.painter().line_segment(
        [pos2(r.min.x + 6.0, r.max.y - 21.0), pos2(r.max.x - 6.0, r.max.y - 21.0)],
        Stroke::new(1.0, t.counter_rule),
    );
    ui.painter().text(
        pos2(r.min.x + 10.0, y),
        Align2::LEFT_CENTER,
        crate::localization::text("Sub"),
        regular(11.0),
        t.counter_label,
    );
    let sub_num_r = Rect::from_min_max(
        pos2(r.min.x + 32.0, r.max.y - 20.0),
        pos2(r.min.x + 152.0, r.max.y - 2.0),
    );
    let sub_arrow_r = Rect::from_min_max(
        pos2(r.min.x + 152.0, r.max.y - 20.0),
        pos2(r.min.x + 165.0, r.max.y - 2.0),
    );
    if let Some(sub_num_resp) = counter_value_slot(
        app,
        ui,
        base_id,
        CounterField::Sub,
        sub_num_r,
        pos2(r.min.x + 150.0, y),
        sub_txt,
        11.0,
    ) {
        context_format_menu(app, &sub_num_resp, sub_fmt, "view.sub_counter");
    }
    let sub_resp = ui
        .interact(sub_arrow_r, ui.scope_id().with("sub_counter"), Sense::click())
        .on_hover_cursor(CursorIcon::PointingHand)
        .on_hover_text(crate::localization::text("Sub counter format"));
    if sub_resp.hovered() {
        ui.painter()
            .rect_filled(sub_arrow_r, 2.0, Color32::from_rgba_premultiplied(255, 255, 255, 16));
    }
    crate::icons::draw(
        ui.painter(),
        Rect::from_center_size(pos2(r.min.x + 158.0, y), vec2(8.0, 8.0)),
        "triangle_down",
        t.text_dim,
    );
    crate::toolbar::format_menu(app, &sub_resp, sub_fmt, "view.sub_counter");

    let st = if app.engine.is_dirty() { "modified" } else { "saved" };
    let dev = app
        .player
        .as_ref()
        .map_or("no audio engine", |p| if p.silent { "silent clock" } else { "audio on" });
    ui.painter().text(
        pos2(r.max.x - 8.0, y),
        Align2::RIGHT_CENTER,
        format!("{} · {}", crate::localization::text(st), crate::localization::text(dev)),
        regular(10.0),
        t.text_dim,
    );
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::{Services, SoundApp};
    use egui::{Event, Key, Modifiers, PointerButton, Pos2, RawInput, Rect, vec2};

    fn frame(ctx: &egui::Context, app: &mut SoundApp, t: &mut f64, events: Vec<Event>) -> Pos2 {
        *t += 0.02;
        let mut origin = Pos2::ZERO;
        let raw = RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))),
            time: Some(*t),
            events,
            ..Default::default()
        };
        ctx.run_ui(raw, |ui| {
            app.logic(ui.ctx());
            origin = ui.cursor().min;
            super::show(app, ui);
        })
        .textures_delta
        .clear();
        origin
    }

    fn double_click_and_enter(ctx: &egui::Context, app: &mut SoundApp, t: &mut f64, at: Pos2, text: &str) {
        *t += 1.0; // separate click bursts cleanly beyond egui double-click window
        let btn = |pos, pressed| Event::PointerButton {
            pos,
            button: PointerButton::Primary,
            pressed,
            modifiers: Modifiers::NONE,
        };
        frame(ctx, app, t, vec![Event::PointerMoved(at)]);
        frame(ctx, app, t, vec![btn(at, true)]);
        frame(ctx, app, t, vec![btn(at, false)]);
        frame(ctx, app, t, vec![btn(at, true)]);
        frame(ctx, app, t, vec![btn(at, false)]);
        frame(ctx, app, t, vec![Event::Text(text.to_string())]);
        frame(
            ctx,
            app,
            t,
            vec![
                Event::Key { key: Key::Enter, physical_key: None, pressed: true, repeat: false, modifiers: Modifiers::NONE },
                Event::Key { key: Key::Enter, physical_key: None, pressed: false, repeat: false, modifiers: Modifiers::NONE },
            ],
        );
        frame(ctx, app, t, vec![]);
    }

    #[test]
    fn custom_counters_double_click_edits_main_start_end_length_and_sub_while_keeping_arrows() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("view.main_counter", json!({"format": "min_secs"})).unwrap();
        app.run("view.sub_counter", json!({"format": "samples"})).unwrap();
        let ctx = egui::Context::default();
        crate::framework::install_headless(&ctx);
        let mut t = 1.0;

        let origin = frame(&ctx, &mut app, &mut t, vec![]);

        // Double-click Main Counter digits -> type "0:10.000" -> locates playhead to 480_000.
        double_click_and_enter(&ctx, &mut app, &mut t, origin + vec2(90.0, 22.0), "0:10.000");
        assert_eq!(app.engine.session().edit.selection.start, 480_000);

        // Double-click Start -> "0:05.000" (240_000).
        double_click_and_enter(&ctx, &mut app, &mut t, origin + vec2(270.0, 10.0), "0:05.000");
        assert_eq!(app.engine.session().edit.selection.start, 240_000);

        // Double-click End -> "0:12.000" (576_000).
        double_click_and_enter(&ctx, &mut app, &mut t, origin + vec2(270.0, 23.0), "0:12.000");
        assert_eq!(app.engine.session().edit.selection, soundcraft_time::Range::new(240_000, 576_000));

        // Double-click Length -> "0:03.000" (144_000) -> End updates to 240_000 + 144_000 = 384_000.
        double_click_and_enter(&ctx, &mut app, &mut t, origin + vec2(270.0, 36.0), "0:03.000");
        assert_eq!(app.engine.session().edit.selection, soundcraft_time::Range::new(240_000, 384_000));

        // Double-click Sub Counter (Samples format) -> "96000" -> locates to 96_000.
        double_click_and_enter(&ctx, &mut app, &mut t, origin + vec2(90.0, 53.0), "96000");
        assert_eq!(app.engine.session().edit.selection.start, 96_000);

        // Clicking the small ▼ arrow still opens the counter time-format menu (not inline text edit).
        t += 1.0;
        let arrow = origin + vec2(171.0, 22.0);
        let btn = |pos, pressed| Event::PointerButton {
            pos,
            button: PointerButton::Primary,
            pressed,
            modifiers: Modifiers::NONE,
        };
        frame(&ctx, &mut app, &mut t, vec![Event::PointerMoved(arrow)]);
        frame(&ctx, &mut app, &mut t, vec![btn(arrow, true)]);
        frame(&ctx, &mut app, &mut t, vec![btn(arrow, false)]);
        frame(&ctx, &mut app, &mut t, vec![]);
        assert!(!ctx.egui_wants_keyboard_input(), "arrow click must open format dropdown, not text input");
        assert!(egui::Popup::is_any_open(&ctx), "main counter arrow click must open format popup");
    }
}
