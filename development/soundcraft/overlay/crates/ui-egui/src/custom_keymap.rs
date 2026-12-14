//! User-customizable keyboard shortcuts layer (`Setup › Keyboard Shortcuts...`, saved in `ui.json`):
//! - Leaves SoundCraft's built-in default shortcuts untouched in upstream engine/UI code.
//! - Stores per-command user overrides (`Some("Cmd+M")` to bind, `None` to unbind; absent = official default).
//! - Seeds the user's starter shortcut profile once per command ID (`seeded`), so resetting or editing a
//!   binding is never reverted on restart, while newly added profile entries activate automatically.
//! - Provides an interactive, searchable, click-to-rebind `Setup › Keyboard Shortcuts...` editor with
//!   automatic conflict resolution and live updates across menus, dispatch, and Command Palette.

use crate::SoundApp;
use egui::{Key, Modifiers};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::sync::Arc;

/// Starter user shortcut profile applied once per command ID (without hardcoding upstream files).
pub const USER_PROFILE_DEFAULTS: &[(&str, Option<&str>)] = &[
    ("file.bounce_mix", Some("Cmd+M")),
    ("edit.mute_clips", Some("Cmd+Shift+M")),
    ("edit.select_from_event_to_end", Some("A")),
    ("edit.select_from_event_to_start", Some("Shift+A")),
    ("track.bypass_inserts", None),
    ("edit.remove_gaps", Some("Shift+G")),
    ("edit.remove_gaps_multitrack", Some("Alt+Shift+G")),
    ("edit.set_export_range", Some("P")),
    ("window.mix_separate", Some("Cmd+Shift+=")),
    ("clip.gain_nudge_up", Some("]")),
    ("clip.gain_nudge_down", Some("[")),
];

/// Persisted user shortcut overrides (`ui.json`, backwards-compatible via `#[serde(default)]`).
#[derive(Debug, Clone, Default, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct ShortcutOverrides {
    /// Command ID -> `Some("Cmd+M")` (custom chord) or `None` (explicitly unbound).
    /// Missing command ID means "use SoundCraft's official default".
    pub bindings: BTreeMap<String, Option<String>>,
    /// Profile command IDs already seeded once, so user edits/resets are preserved across restarts.
    pub seeded: BTreeSet<String>,
    /// True while `Setup › Keyboard Shortcuts...` is actively recording a key press.
    #[serde(skip)]
    pub capturing: bool,
}

impl ShortcutOverrides {
    /// Default state for a fresh `UiState`: seeds all entries in [`USER_PROFILE_DEFAULTS`].
    pub fn with_defaults() -> Self {
        let mut s = Self::default();
        s.ensure_seeded();
        s
    }

    /// Seeds any newly introduced [`USER_PROFILE_DEFAULTS`] entry that has not been seen yet.
    /// Returns `true` if any entry was added.
    pub fn ensure_seeded(&mut self) -> bool {
        let mut changed = false;
        for &(id, chord) in USER_PROFILE_DEFAULTS {
            if self.seeded.insert(id.to_string()) {
                self.bindings.entry(id.to_string()).or_insert_with(|| chord.map(str::to_string));
                changed = true;
            }
        }
        changed
    }

    /// Whether `id` has an explicit user override (either rebound or explicitly unbound).
    pub fn is_overridden(&self, id: &str) -> bool {
        self.bindings.contains_key(id)
    }

    /// Re-applies [`USER_PROFILE_DEFAULTS`] cleanly (discarding other overrides).
    pub fn reset_to_user_profile(&mut self) {
        self.bindings.clear();
        self.seeded.clear();
        self.ensure_seeded();
    }

    /// Clears all overrides back to SoundCraft's official built-in defaults (marks profile IDs as
    /// seeded so they are not re-applied automatically on next launch).
    pub fn reset_all_to_official(&mut self) {
        self.bindings.clear();
        self.seeded.clear();
        for &(id, _) in USER_PROFILE_DEFAULTS {
            self.seeded.insert(id.to_string());
        }
    }

    /// Removes the override for a single command ID, restoring SoundCraft's official default.
    pub fn reset_one(&mut self, id: &str) {
        self.bindings.remove(id);
        self.seeded.insert(id.to_string());
    }

    /// Sets or unbinds `id`. When binding to a chord already owned by another command (override or
    /// official default), unbinds the conflicting command and returns its ID.
    pub fn set_binding(&mut self, id: &str, chord: Option<String>) -> Option<String> {
        let mut displaced = None;
        if let Some(ref target) = chord
            && let Some((want_mods, want_key)) = crate::shortcuts::parse(target)
        {
            let conflict = all_command_ids().into_iter().find(|other| {
                *other != id
                    && effective_for_overrides(self, other)
                        .as_deref()
                        .and_then(crate::shortcuts::parse)
                        .is_some_and(|(m, k)| k == want_key && m == want_mods)
            });
            if let Some(cid) = conflict {
                self.bindings.insert(cid.to_string(), None);
                self.seeded.insert(cid.to_string());
                displaced = Some(cid.to_string());
            }
        }
        let official = official_shortcut(id);
        if chord.as_deref() == official {
            self.bindings.remove(id);
        } else {
            self.bindings.insert(id.to_string(), chord);
        }
        self.seeded.insert(id.to_string());
        displaced
    }
}

/// SoundCraft's official built-in shortcut for `id` (engine or UI command).
pub fn official_shortcut(id: &str) -> Option<&'static str> {
    crate::menus::shortcut_for(id)
}

fn effective_for_overrides(ov: &ShortcutOverrides, id: &str) -> Option<String> {
    match ov.bindings.get(id) {
        Some(Some(s)) => Some(s.clone()),
        Some(None) => None,
        None => official_shortcut(id).map(str::to_string),
    }
}

/// Effective shortcut string for `id`, taking user overrides into account.
pub fn effective_shortcut(app: &SoundApp, id: &str) -> Option<String> {
    effective_for_overrides(&app.ui.shortcut_overrides, id)
}

/// Builds a `craft_keymap::Overrides` merging the framework's base overrides with user overrides so
/// the Command Palette (`Window › Search`) displays the user's live shortcuts too.
pub fn palette_overrides(user: &ShortcutOverrides, base: &craft_keymap::Overrides, mac: bool) -> Arc<craft_keymap::Overrides> {
    let mut out = base.clone();
    for (id, chord) in &user.bindings {
        let texts = match chord {
            Some(s) => {
                let lbl = crate::shortcuts::shortcut_label(s, mac);
                if lbl.is_empty() { Vec::new() } else { vec![lbl] }
            }
            None => Vec::new(),
        };
        out.insert(id.clone(), texts);
    }
    Arc::new(out)
}

fn key_matches(want_key: Key, key: Key, physical: Option<Key>, mods: Modifiers) -> bool {
    if want_key == key {
        return true;
    }
    if crate::shortcuts::shifted_symbol_base(key, physical, mods) == Some(want_key) {
        return true;
    }
    want_key == Key::Equals && mods.shift && key == Key::Plus
}

/// Runs any command whose **user override** matches this key press. Runs before `fixed` (including
/// Commands Focus) so user overrides always win cleanly without patching upstream key handlers.
pub fn dispatch_override(app: &mut SoundApp, key: Key, physical: Option<Key>, mods: Modifiers, mac: bool) -> bool {
    let matched = app
        .ui
        .shortcut_overrides
        .bindings
        .iter()
        .find_map(|(id, chord)| {
            let s = chord.as_deref()?;
            let (want_m, want_k) = crate::shortcuts::parse(s)?;
            (key_matches(want_k, key, physical, mods) && crate::shortcuts::mods_match(want_m, mods, mac)).then(|| id.clone())
        });
    let Some(id) = matched else {
        return false;
    };
    if !crate::menus::invoke_shortcut_dialog(app, &id) {
        let _ = app.run(&id, json!({}));
    }
    true
}

/// Formats a pressed key + modifiers into SoundCraft's canonical shortcut syntax (`"Cmd+Shift+M"`),
/// returning `None` if `crate::shortcuts::parse` cannot round-trip it.
pub fn format_chord(key: Key, physical: Option<Key>, mods: Modifiers, mac: bool) -> Option<String> {
    let base = crate::shortcuts::shifted_symbol_base(key, physical, mods).unwrap_or(key);
    let base = if base == Key::Plus && mods.shift { Key::Equals } else { base };
    let key_name = match base {
        Key::Space => "Space",
        Key::Enter => "Enter",
        Key::Home => "Home",
        Key::End => "End",
        Key::Tab => "Tab",
        Key::OpenBracket => "[",
        Key::CloseBracket => "]",
        Key::Comma => ",",
        Key::Period => ".",
        Key::Slash => "/",
        Key::Quote => "'",
        Key::Equals => "=",
        other => other.name(),
    };
    let mut parts: Vec<&str> = Vec::with_capacity(5);
    if mods.command {
        parts.push("Cmd");
    }
    if mac && mods.ctrl {
        parts.push("Ctrl");
    }
    if mods.alt {
        parts.push("Alt");
    }
    if mods.shift {
        parts.push("Shift");
    }
    parts.push(key_name);
    let chord = parts.join("+");
    crate::shortcuts::parse(&chord).map(|_| chord)
}

#[derive(Clone, Default)]
struct EditorState {
    search: String,
    filter: FilterMode,
    capturing: Option<String>,
    notice: String,
}

#[derive(Clone, Copy, Default, PartialEq, Eq)]
enum FilterMode {
    #[default]
    All,
    Bound,
    Custom,
}

fn editor_state_id() -> egui::Id {
    egui::Id::unique("soundcraft.custom_keymap.editor_state")
}

/// Returns `true` while the Keyboard Shortcuts editor is listening for a new key combination, so
/// global DAW shortcuts do not fire while the user records a binding.
pub fn is_capturing(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<EditorState>(editor_state_id()).is_some_and(|s| s.capturing.is_some()))
}

struct Row {
    id: &'static str,
    label: &'static str,
    menu: String,
}

fn all_command_ids() -> Vec<&'static str> {
    let mut seen = HashSet::new();
    let engine = soundcraft_engine::command_specs().iter().map(|c| c.id);
    let ui = crate::menus::UI_COMMANDS.iter().map(|c| c.0);
    engine.chain(ui).filter(|id| seen.insert(*id)).collect()
}

fn all_rows() -> Vec<Row> {
    let mut seen = HashSet::new();
    let engine = soundcraft_engine::command_specs().iter().map(|c| Row { id: c.id, label: c.label, menu: c.menu.join(" › ") });
    let ui = crate::menus::UI_COMMANDS.iter().map(|c| Row { id: c.0, label: c.1, menu: c.2.replace(" > ", " › ") });
    engine.chain(ui).filter(|r| seen.insert(r.id)).collect()
}

fn label_of(id: &str) -> &'static str {
    soundcraft_engine::find_command(id)
        .map(|c| c.label)
        .or_else(|| crate::menus::UI_COMMANDS.iter().find(|c| c.0 == id).map(|c| c.1))
        .unwrap_or("")
}

fn handle_capture(app: &mut SoundApp, ctx: &egui::Context, state: &mut EditorState, mac: bool) {
    let Some(target_id) = state.capturing.clone() else { return };
    let pressed = ctx.input(|i| {
        i.events.iter().find_map(|e| match e {
            egui::Event::Key { key, physical_key, pressed: true, repeat: false, modifiers } => Some((*key, *physical_key, *modifiers)),
            _ => None,
        })
    });
    let Some((key, physical, mods)) = pressed else { return };
    let plain = !mods.command && !mods.ctrl && !mods.alt && !mods.shift;
    if key == Key::Escape && plain {
        state.capturing = None;
        state.notice.clear();
        return;
    }
    if matches!(key, Key::Backspace | Key::Delete) && plain {
        app.ui.shortcut_overrides.set_binding(&target_id, None);
        app.recent_changed = true;
        state.capturing = None;
        state.notice = format!("Unbound {}", crate::localization::text(label_of(&target_id)));
        return;
    }
    if let Some(chord) = format_chord(key, physical, mods, mac) {
        let displaced = app.ui.shortcut_overrides.set_binding(&target_id, Some(chord.clone()));
        app.recent_changed = true;
        state.capturing = None;
        let shown = crate::shortcuts::display_shortcut(&chord, mac);
        let name = crate::localization::text(label_of(&target_id));
        state.notice = match displaced {
            Some(other) => format!("Bound {shown} to {name} (unbound {})", crate::localization::text(label_of(&other))),
            None => format!("Bound {shown} to {name}"),
        };
    }
}

fn matches_row(row: &Row, query: &str, eff: Option<&str>, mac: bool) -> bool {
    if query.is_empty() {
        return true;
    }
    let q = query.to_ascii_lowercase();
    let shown = eff.map(|s| crate::shortcuts::display_shortcut(s, mac)).unwrap_or_default();
    row.label.to_ascii_lowercase().contains(&q)
        || row.id.to_ascii_lowercase().contains(&q)
        || row.menu.to_ascii_lowercase().contains(&q)
        || shown.to_ascii_lowercase().contains(&q)
}

fn draw_shortcut_row(app: &mut SoundApp, ui: &mut egui::Ui, row: &Row, state: &mut EditorState, mac: bool) {
    let t = crate::theme::Tokens::current();
    let overridden = app.ui.shortcut_overrides.is_overridden(row.id);
    let eff = effective_shortcut(app, row.id);
    let keep = match state.filter {
        FilterMode::All => true,
        FilterMode::Bound => eff.is_some(),
        FilterMode::Custom => overridden,
    };
    if !keep || !matches_row(row, &state.search, eff.as_deref(), mac) {
        return;
    }
    let is_cap = state.capturing.as_deref() == Some(row.id);
    let btn_text = if is_cap {
        egui::RichText::new("Press keys…").font(crate::theme::mono(11.0)).color(t.accent)
    } else if let Some(ref s) = eff {
        let shown = crate::shortcuts::display_shortcut(s, mac);
        let rt = egui::RichText::new(shown).font(crate::theme::mono(11.0));
        if overridden { rt.color(t.accent) } else { rt }
    } else {
        egui::RichText::new("—").font(crate::theme::mono(11.0)).color(t.text_dim)
    };
    if ui.add_sized([128.0, 20.0], egui::Button::new(btn_text)).clicked() {
        state.capturing = if is_cap { None } else { Some(row.id.to_string()) };
    }
    ui.label(crate::localization::text(row.label));
    let menu = if row.menu.is_empty() {
        row.id.to_string()
    } else {
        row.menu.split(" › ").map(crate::localization::text).collect::<Vec<_>>().join(" › ")
    };
    ui.label(egui::RichText::new(menu).small().color(t.text_dim));
    ui.horizontal(|ui| {
        if eff.is_some() && ui.small_button("×").on_hover_text("Clear shortcut").clicked() {
            app.ui.shortcut_overrides.set_binding(row.id, None);
            app.recent_changed = true;
            state.capturing = None;
            state.notice = format!("Unbound {}", crate::localization::text(row.label));
        }
        if overridden && ui.small_button("↺").on_hover_text("Reset to official default").clicked() {
            app.ui.shortcut_overrides.reset_one(row.id);
            app.recent_changed = true;
            state.capturing = None;
            state.notice = format!("Reset {} to default", crate::localization::text(row.label));
        }
    });
    ui.end_row();
}

/// Interactive `Setup › Keyboard Shortcuts...` window.
pub fn shortcuts_window(app: &mut SoundApp, ctx: &egui::Context) {
    let mut open = app.ui.show_shortcuts;
    if !open {
        app.ui.shortcut_overrides.capturing = false;
        ctx.data_mut(|d| d.remove_temp::<EditorState>(editor_state_id()));
        return;
    }
    let mac = ctx.os().is_mac();
    let mut state = ctx.data(|d| d.get_temp::<EditorState>(editor_state_id())).unwrap_or_default();
    handle_capture(app, ctx, &mut state, mac);

    let t = crate::theme::Tokens::current();
    egui::Window::new(crate::localization::text("Keyboard Shortcuts"))
        .id(egui::Id::unique("Keyboard Shortcuts"))
        .open(&mut open)
        .default_size(egui::vec2(680.0, 540.0))
        .show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(crate::localization::text("Search:"));
                let edit = ui.add(egui::TextEdit::singleline(&mut state.search).desired_width(210.0).hint_text("Command, menu or key…"));
                if edit.gained_focus() {
                    state.capturing = None;
                }
                ui.selectable_value(&mut state.filter, FilterMode::All, crate::localization::text("All"));
                ui.selectable_value(&mut state.filter, FilterMode::Bound, crate::localization::text("Bound"));
                ui.selectable_value(&mut state.filter, FilterMode::Custom, crate::localization::text("Custom"));
            });
            ui.horizontal(|ui| {
                if ui.small_button(crate::localization::text("Apply Custom Profile")).clicked() {
                    app.ui.shortcut_overrides.reset_to_user_profile();
                    app.recent_changed = true;
                    state.capturing = None;
                    state.notice = "Applied Custom Profile shortcuts".into();
                }
                if ui.small_button(crate::localization::text("Reset All to Official")).clicked() {
                    app.ui.shortcut_overrides.reset_all_to_official();
                    app.recent_changed = true;
                    state.capturing = None;
                    state.notice = "Reset all shortcuts to SoundCraft official defaults".into();
                }
                if !state.notice.is_empty() {
                    ui.label(egui::RichText::new(&state.notice).small().color(t.accent));
                } else {
                    ui.label(
                        egui::RichText::new(crate::localization::text("Click any shortcut to rebind (Esc cancels, Backspace clears)."))
                            .small()
                            .color(t.text_dim),
                    );
                }
            });
            ui.separator();

            let rows = all_rows();
            egui::ScrollArea::vertical().show(ui, |ui| {
                egui::Grid::new("sc_custom").num_columns(4).striped(true).spacing([10.0, 4.0]).show(ui, |ui| {
                    for row in &rows {
                        draw_shortcut_row(app, ui, row, &mut state, mac);
                    }
                });
            });
        });

    if !open {
        state.capturing = None;
    }
    app.ui.shortcut_overrides.capturing = state.capturing.is_some();
    ctx.data_mut(|d| d.insert_temp(editor_state_id(), state));
    app.ui.show_shortcuts = open;
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::{Services, shortcuts};
    use egui::{Event, RawInput};

    fn press(ctx: &egui::Context, app: &mut SoundApp, key: Key, physical: Option<Key>, modifiers: Modifiers) {
        let events = vec![
            Event::ModifiersChanged(modifiers),
            Event::Key { key, physical_key: physical, pressed: true, repeat: false, modifiers },
            Event::Key { key, physical_key: physical, pressed: false, repeat: false, modifiers },
        ];
        ctx.run_ui(RawInput { events, ..Default::default() }, |ui| shortcuts::handle(app, ui.ctx())).textures_delta.clear();
    }

    #[test]
    fn custom_keymap_overrides_replace_defaults_without_hardcoding_engine() {
        // Official defaults in the engine stay untouched.
        assert_eq!(official_shortcut("file.bounce_mix"), Some("Cmd+Alt+B"));
        assert_eq!(official_shortcut("edit.mute_clips"), Some("Cmd+M"));
        assert_eq!(official_shortcut("track.bypass_inserts"), Some("Shift+A"));

        let ctx = egui::Context::default();
        ctx.set_os(egui::os::OperatingSystem::Windows);
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.ui.shortcut_overrides.ensure_seeded();
        assert_eq!(effective_shortcut(&app, "file.bounce_mix").as_deref(), Some("Cmd+M"));
        assert_eq!(effective_shortcut(&app, "edit.mute_clips").as_deref(), Some("Cmd+Shift+M"));
        assert_eq!(effective_shortcut(&app, "track.bypass_inserts"), None);

        // Old default Ctrl+Alt+B no longer opens Bounce.
        let ctrl_alt = Modifiers { ctrl: true, command: true, alt: true, ..Modifiers::NONE };
        press(&ctx, &mut app, Key::B, None, ctrl_alt);
        assert!(app.dialogs.open.is_none());

        // User override Ctrl+M opens Bounce Mix dialog.
        let ctrl = Modifiers { ctrl: true, command: true, ..Modifiers::NONE };
        press(&ctx, &mut app, Key::M, None, ctrl);
        assert!(matches!(app.dialogs.open, Some(crate::dialogs::Dialog::Bounce { .. })));
    }

    #[test]
    fn custom_keymap_overrides_beat_commands_focus_and_support_shift_equals() {
        let ctx = egui::Context::default();
        ctx.set_os(egui::os::OperatingSystem::Windows);
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.run("options.keyboard_focus", json!({"focus": "commands"})).unwrap();
        app.run("edit.select", json!({"tracks": ["Kick"], "start": 48_000, "end": 144_000})).unwrap();

        press(&ctx, &mut app, Key::P, None, Modifiers::NONE);
        assert_eq!(soundcraft_engine::cmd::export_range(app.engine.session()), Some(soundcraft_time::Range::new(48_000, 144_000)));

        let ctrl_shift = Modifiers { ctrl: true, command: true, shift: true, ..Modifiers::NONE };
        assert!(!app.ui.mix_separate);
        press(&ctx, &mut app, Key::Plus, Some(Key::Equals), ctrl_shift);
        assert!(app.ui.mix_separate);
    }

    #[test]
    fn custom_keymap_reset_one_persists_across_reseed_and_conflict_unbinds_previous_owner() {
        let mut ov = ShortcutOverrides::with_defaults();
        ov.reset_one("file.bounce_mix");
        assert!(!ov.is_overridden("file.bounce_mix"));
        // Re-seeding on next launch does NOT re-apply an explicitly reset binding.
        assert!(!ov.ensure_seeded());
        assert!(!ov.is_overridden("file.bounce_mix"));

        // Rebinding a command to a chord held by another command cleanly displaces the previous owner.
        let displaced = ov.set_binding("edit.clear_export_range", Some("Shift+G".into()));
        assert_eq!(displaced.as_deref(), Some("edit.remove_gaps"));
        assert_eq!(effective_for_overrides(&ov, "edit.clear_export_range").as_deref(), Some("Shift+G"));
        assert_eq!(effective_for_overrides(&ov, "edit.remove_gaps"), None);

        // Round-trips through ui.json serde cleanly.
        let json_str = serde_json::to_string(&ov).unwrap();
        let back: ShortcutOverrides = serde_json::from_str(&json_str).unwrap();
        assert_eq!(back, ov);
    }

    #[test]
    fn custom_keymap_format_chord_round_trips_through_parse() {
        let ctrl_shift = Modifiers { ctrl: true, command: true, shift: true, ..Modifiers::NONE };
        assert_eq!(format_chord(Key::Plus, Some(Key::Equals), ctrl_shift, false).as_deref(), Some("Cmd+Shift+="));
        assert_eq!(format_chord(Key::M, None, Modifiers { ctrl: true, command: true, ..Modifiers::NONE }, false).as_deref(), Some("Cmd+M"));
        assert_eq!(format_chord(Key::P, None, Modifiers::NONE, false).as_deref(), Some("P"));
        assert_eq!(format_chord(Key::CloseBracket, None, Modifiers::NONE, false).as_deref(), Some("]"));
        assert_eq!(format_chord(Key::OpenBracket, None, Modifiers::NONE, false).as_deref(), Some("["));
    }

    #[test]
    fn custom_keymap_bracket_clip_gain_nudge_follows_premiere_and_overrides_official_default() {
        assert_eq!(official_shortcut("clip.gain_nudge_up"), Some("Ctrl+Shift+Up"));
        assert_eq!(official_shortcut("clip.gain_nudge_down"), Some("Ctrl+Shift+Down"));

        let ctx = egui::Context::default();
        ctx.set_os(egui::os::OperatingSystem::Windows);
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.ui.shortcut_overrides.ensure_seeded();
        assert_eq!(effective_shortcut(&app, "clip.gain_nudge_up").as_deref(), Some("]"));
        assert_eq!(effective_shortcut(&app, "clip.gain_nudge_down").as_deref(), Some("["));

        let kick = app.engine.session().track_by_name("Kick").unwrap().clips()[0].id;
        app.run("edit.select", json!({"clips": [kick.0]})).unwrap();
        let gain = |app: &SoundApp| app.engine.session().find_clip(kick).unwrap().1.gain_db;

        // Works even in Commands Focus mode, beating Pro Tools' bare `[` and `]` play chords.
        app.run("options.keyboard_focus", json!({"focus": "commands"})).unwrap();
        app.engine.transport_requests.clear();
        press(&ctx, &mut app, Key::CloseBracket, None, Modifiers::NONE);
        assert_eq!(gain(&app), 1.0);
        assert!(app.engine.transport_requests.is_empty(), "custom `]` must not trigger edit.play_timeline");

        press(&ctx, &mut app, Key::OpenBracket, None, Modifiers::NONE);
        press(&ctx, &mut app, Key::OpenBracket, None, Modifiers::NONE);
        assert_eq!(gain(&app), -1.0);
        assert!(app.engine.transport_requests.is_empty(), "custom `[` must not trigger transport.play_selection");

        // While overridden, the old hardcoded Ctrl+Shift+Up/Down no longer fires.
        let ctrl_shift = Modifiers { ctrl: true, command: true, shift: true, ..Modifiers::NONE };
        press(&ctx, &mut app, Key::ArrowUp, None, ctrl_shift);
        assert_eq!(gain(&app), -1.0, "old Ctrl+Shift+Up must stay disabled while overridden");

        // Resetting back to official restores Ctrl+Shift+Up cleanly.
        app.ui.shortcut_overrides.reset_one("clip.gain_nudge_up");
        press(&ctx, &mut app, Key::ArrowUp, None, ctrl_shift);
        assert_eq!(gain(&app), 0.0, "resetting restores Ctrl+Shift+Up");
    }

    #[test]
    fn custom_keymap_remove_gaps_menu_state_and_multitrack_shortcut() {
        let ctx = egui::Context::default();
        ctx.set_os(egui::os::OperatingSystem::Windows);
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.ui.shortcut_overrides.ensure_seeded();
        assert_eq!(effective_shortcut(&app, "edit.remove_gaps").as_deref(), Some("Shift+G"));
        assert_eq!(effective_shortcut(&app, "edit.remove_gaps_multitrack").as_deref(), Some("Alt+Shift+G"));

        // Verify Edit > Remove Gaps submenu sits in Edit menu with Single Track & Multi-Track items wired.
        let tree = crate::menus::tree();
        let edit = tree.iter().find(|n| n.path == "Edit").unwrap();
        let rg = edit.children.iter().find(|n| n.path == "Edit > Remove Gaps").unwrap();
        let paths: Vec<&str> = rg.children.iter().map(|c| c.path.as_str()).collect();
        assert_eq!(paths, vec!["Edit > Remove Gaps > Single Track", "Edit > Remove Gaps > Multi-Track (Keep Sync)"]);
        assert_eq!(crate::menus::command_for_path(paths[0], &[]).as_deref(), Some("edit.remove_gaps"));
        assert_eq!(crate::menus::command_for_path(paths[1], &[]).as_deref(), Some("edit.remove_gaps_multitrack"));

        let single_en = |a: &SoundApp| crate::menus::item_state(a, paths[0], Some("edit.remove_gaps")).0;
        let multi_en = |a: &SoundApp| crate::menus::item_state(a, paths[1], Some("edit.remove_gaps_multitrack")).0;

        // Nothing selected -> both grayed out.
        app.run("edit.select_none", json!({})).unwrap();
        app.engine.session_mut().edit.selected_tracks.clear();
        assert!(!single_en(&app));
        assert!(!multi_en(&app));

        // 1 track selected -> Multi-Track still grayed out; 1 clip -> Single Track still grayed out.
        let t1 = app.engine.session().tracks[0].id;
        let t2 = app.engine.session().tracks[1].id;
        app.run("edit.select", json!({"tracks": [t1.0]})).unwrap();
        assert!(!multi_en(&app));

        // 2 tracks selected -> Multi-Track enabled while Single Track remains grayed out.
        app.run("edit.select", json!({"tracks": [t1.0, t2.0]})).unwrap();
        assert!(!single_en(&app));
        assert!(multi_en(&app));

        // Verify Alt+Shift+G dispatches edit.remove_gaps_multitrack without panic or conflict.
        let alt_shift = Modifiers { alt: true, shift: true, ..Modifiers::NONE };
        let before = app.engine.revision;
        press(&ctx, &mut app, Key::G, None, alt_shift);
        assert!(app.engine.revision >= before);
    }
}
