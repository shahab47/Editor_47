//! UI preference & command wiring for `Setup › Preferences > Editing > Clip Gain Nudge Value`:
//! - Persists `UiState.clip_gain_nudge_db` in `ui.json` (default `1.0` dB, valid range `0.1..=24.0`).
//! - Exposes `ui.clip_gain_nudge` command (get/set `{db}`) without dirtying the open session.
//! - Supplies the configured `db` step whenever `clip.gain_nudge_up` or `clip.gain_nudge_down` runs
//!   without an explicit `db` parameter (shortcuts, Command Palette, control channel).

use crate::SoundApp;
use serde_json::{Value, json};

pub const DEFAULT_NUDGE_DB: f32 = 1.0;
pub const MIN_NUDGE_DB: f32 = 0.1;
pub const MAX_NUDGE_DB: f32 = 24.0;

pub fn default_nudge_db() -> f32 {
    DEFAULT_NUDGE_DB
}

/// Clamps `db` to `0.1..=24.0` (falling back to `1.0` dB for non-finite or non-positive values).
pub fn clamp_nudge_db(db: f32) -> f32 {
    if db.is_finite() && db > 0.0 {
        db.clamp(MIN_NUDGE_DB, MAX_NUDGE_DB)
    } else {
        DEFAULT_NUDGE_DB
    }
}

fn round2(db: f32) -> f64 {
    (f64::from(clamp_nudge_db(db)) * 100.0).round() / 100.0
}

/// Injects `app.ui.clip_gain_nudge_db` as `db` when running `clip.gain_nudge_up` / `clip.gain_nudge_down`
/// unless the caller already passed an explicit `db`.
pub fn inject_nudge_step(app: &SoundApp, id: &str, mut params: Value) -> Value {
    if !matches!(id, "clip.gain_nudge_up" | "clip.gain_nudge_down") {
        return params;
    }
    if params.get("db").is_some_and(|v| !v.is_null()) {
        return params;
    }
    let step = round2(app.ui.clip_gain_nudge_db);
    if !params.is_object() {
        params = json!({});
    }
    if let Some(obj) = params.as_object_mut() {
        obj.insert("db".into(), json!(step));
    }
    params
}

/// Handles `ui.clip_gain_nudge`: `{db?}` reads or updates `UiState.clip_gain_nudge_db`.
pub fn run_nudge_command(app: &mut SoundApp, p: &Value) -> Result<Value, String> {
    let Some(raw) = p.get("db").filter(|v| !v.is_null()) else {
        return Ok(json!({"db": round2(app.ui.clip_gain_nudge_db)}));
    };
    let Some(v) = raw.as_f64().filter(|x| x.is_finite() && *x > 0.0) else {
        return Err("Clip Gain Nudge Value must be a positive number in dB (0.1..=24.0)".into());
    };
    app.ui.clip_gain_nudge_db = clamp_nudge_db(v as f32);
    app.recent_changed = true;
    Ok(json!({"db": round2(app.ui.clip_gain_nudge_db)}))
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::{Services, UiState, shortcuts};
    use egui::{Event, Key, Modifiers, RawInput};
    use egui_kittest::Harness;
    use egui_kittest::kittest::{NodeT, Queryable};
    use soundcraft_engine::Engine;

    fn press(ctx: &egui::Context, app: &mut SoundApp, key: Key, modifiers: Modifiers) {
        let events = vec![
            Event::ModifiersChanged(modifiers),
            Event::Key { key, physical_key: None, pressed: true, repeat: false, modifiers },
            Event::Key { key, physical_key: None, pressed: false, repeat: false, modifiers },
        ];
        ctx.run_ui(RawInput { events, ..Default::default() }, |ui| shortcuts::handle(app, ui.ctx())).textures_delta.clear();
    }

    #[test]
    fn custom_clip_gain_nudge_preference_persists_in_ui_json_and_drives_shortcuts() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        assert!((app.ui.clip_gain_nudge_db - 1.0).abs() < 1e-5);

        // Invalid values are rejected without changing state.
        assert!(app.run("ui.clip_gain_nudge", json!({"db": 0.0})).is_err());
        assert!(app.run("ui.clip_gain_nudge", json!({"db": -1.5})).is_err());
        assert!(app.run("ui.clip_gain_nudge", json!({"db": "half"})).is_err());

        // Setting 0.5 dB updates UiState without dirtying the session.
        let out = app.run("ui.clip_gain_nudge", json!({"db": 0.5})).unwrap();
        assert_eq!(out["db"], json!(0.5));
        assert!(!app.engine.is_dirty());

        // Round-trips through ui.json serde cleanly, and legacy ui.json without the field defaults to 1.0.
        let json_str = serde_json::to_string(&app.ui).unwrap();
        let restored: UiState = serde_json::from_str(&json_str).unwrap();
        assert!((restored.clip_gain_nudge_db - 0.5).abs() < 1e-5);
        let legacy: UiState = serde_json::from_str("{}").unwrap();
        assert!((legacy.clip_gain_nudge_db - 1.0).abs() < 1e-5);

        // Bracket shortcuts `]` and `[` use the configured 0.5 dB preference!
        let ctx = egui::Context::default();
        ctx.set_os(egui::os::OperatingSystem::Windows);
        let kick = app.engine.session().track_by_name("Kick").unwrap().clips()[0].id;
        app.run("edit.select", json!({"clips": [kick.0]})).unwrap();
        let gain = |app: &SoundApp| app.engine.session().find_clip(kick).unwrap().1.gain_db;

        press(&ctx, &mut app, Key::CloseBracket, Modifiers::NONE);
        assert!((gain(&app) - 0.5).abs() < 1e-5);
        press(&ctx, &mut app, Key::CloseBracket, Modifiers::NONE);
        assert!((gain(&app) - 1.0).abs() < 1e-5);
        press(&ctx, &mut app, Key::OpenBracket, Modifiers::NONE);
        assert!((gain(&app) - 0.5).abs() < 1e-5);
    }

    #[test]
    fn custom_clip_gain_preferences_ui_is_editable_and_applies_on_ok_only() {
        let mut app = SoundApp::new(Engine::default(), None, Services::default());
        app.ui.show_preferences = true;
        app.ui.preferences_page = crate::preferences::PreferencesPage::Editing;
        let mut harness = Harness::builder()
            .with_context_setup(crate::framework::install_headless)
            .with_accessibility_check(false)
            .with_size(egui::vec2(1280.0, 1000.0))
            .build_ui_state(
                |ui, app: &mut SoundApp| {
                    app.logic(&ui.ctx().clone());
                    app.ui(ui);
                },
                app,
            );
        harness.run_steps(4);

        let control = harness.get_by_label("Clip Gain Nudge Value");
        assert!(!control.accesskit_node().is_disabled(), "Clip Gain Nudge Value must be enabled and editable");
        let rect = control.rect();

        // Dragging the DragValue left reduces it below 1.0 dB; clicking Cancel discards the edit.
        harness.drag_at(rect.center());
        harness.hover_at(rect.center() - egui::vec2(25.0, 0.0));
        harness.run_steps(1);
        harness.drop_at(rect.center() - egui::vec2(25.0, 0.0));
        harness.run_steps(2);
        assert!((harness.state().ui.clip_gain_nudge_db - 1.0).abs() < 1e-5, "must stay staged until OK");
        harness.get_by_label("Cancel").click();
        harness.run_steps(2);
        assert!((harness.state().ui.clip_gain_nudge_db - 1.0).abs() < 1e-5, "Cancel must discard draft");

        // Reopen, drag right to raise above 1.0 dB, and click OK to persist.
        harness.state_mut().ui.show_preferences = true;
        harness.state_mut().ui.preferences_page = crate::preferences::PreferencesPage::Editing;
        harness.run_steps(4);
        let rect2 = harness.get_by_label("Clip Gain Nudge Value").rect();
        harness.drag_at(rect2.center());
        harness.hover_at(rect2.center() + egui::vec2(30.0, 0.0));
        harness.run_steps(1);
        harness.drop_at(rect2.center() + egui::vec2(30.0, 0.0));
        harness.run_steps(2);
        harness.get_by_label("OK").click();
        harness.run_steps(2);

        assert!(harness.state().ui.clip_gain_nudge_db > 1.01, "OK must apply edited Clip Gain Nudge Value");
        assert!(!harness.state().ui.show_preferences);
        assert!(!harness.state().engine.is_dirty());
    }
}
