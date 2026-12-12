//! Direct native GUI opening for third-party plugins (VST3 / CLAP / AU):
//! - Plain click on a hosted plugin insert (or instrument) with a native GUI (`has_editor`) opens
//!   or toggles its native plugin editor window directly — skipping SoundCraft's intermediate
//!   generic-slider wrapper window (just like Studio One, Pro Tools, Cubase and Reaper).
//! - Picking a new third-party plugin from the insert menu opens its native GUI directly without
//!   also popping open the generic parameter wrapper behind it.
//! - Built-in plugins (Comp, EQ, Gain, Sampler, etc.) and headless third-party plugins without a
//!   native GUI keep opening SoundCraft's native parameter window unchanged.
//! - Right-clicking any occupied insert slot provides a `Parameter Sliders…` item so SoundCraft's
//!   generic parameter sliders, presets and Keep toggle remain one click away whenever needed.
//! - `Hide All Floating Windows` (`close_all_plugin_windows`) also closes all directly-opened
//!   native plugin editors.

use crate::SoundApp;
use crate::plugin_windows::Slot;
use soundcraft_model::{INSERT_SLOTS, TrackId};

/// Returns the plugin id installed in `at` (an insert slot or `INSTRUMENT_SLOT`), if any.
fn plugin_at(app: &SoundApp, at: Slot) -> Option<String> {
    let t = app.engine.session().track(at.0)?;
    let ins = if at.1 == soundcraft_mix::INSTRUMENT_SLOT { t.instrument.as_ref() } else { t.mixer.inserts.get(at.1)?.as_ref() };
    ins.map(|i| i.plugin.clone())
}

/// Whether `at` holds a third-party plugin whose hosted native GUI editor is available right now.
pub(crate) fn has_native_editor(app: &SoundApp, at: Slot) -> bool {
    let Some(plugin) = plugin_at(app, at) else { return false };
    soundcraft_mix::is_third_party(&plugin) && app.player.as_ref().is_some_and(|p| p.has_editor(at.0, at.1))
}

/// Handles a mixer/edit slot click for hosted third-party plugins with a native GUI editor.
/// Returns `true` when handled directly (caller skips opening the generic slider wrapper window),
/// or `false` for built-in plugins, headless plugins, or error fallback.
pub(crate) fn handle_slot_click(app: &mut SoundApp, at: Slot, keep: bool) -> bool {
    if !has_native_editor(app, at) {
        return false;
    }
    let plugin = plugin_at(app, at).unwrap_or_default();
    let is_open = app.player.as_ref().is_some_and(|p| p.editor_open(at.0, at.1));
    if is_open && !keep {
        if let Some(p) = &app.player {
            p.close_editor(at.0, at.1);
        }
        // If a generic wrapper happened to be open alongside it, close that too.
        if app.ui.plugin_windows.contains(&at) {
            app.close_plugin_window(at);
        }
        return true;
    }
    let result = app.player.as_ref().map(|p| p.open_editor(at.0, at.1));
    match result {
        Some(Ok(())) => true,
        Some(Err(e)) => {
            let name = crate::mix_window::plugin_info(&plugin).map_or(plugin.as_str(), |i| i.name);
            app.ui.status = format!("{name}: {}", crate::localization::error_text(&e.to_string()));
            false
        }
        None => false,
    }
}

/// Opens a newly inserted plugin: directly opens the native GUI editor for hosted third-party
/// plugins that have one, falling back to SoundCraft's parameter window for built-in or headless
/// plugins.
pub(crate) fn open_newly_inserted(app: &mut SoundApp, track: TrackId, slot: usize, plugin: &str) {
    if soundcraft_mix::is_third_party(plugin)
        && let Some(p) = &app.player
        && p.has_editor(track, slot)
    {
        match p.open_editor(track, slot) {
            Ok(()) => return,
            Err(e) => {
                let name = crate::mix_window::plugin_info(plugin).map_or(plugin, |i| i.name);
                app.ui.status = format!("{name}: {}", crate::localization::error_text(&e.to_string()));
            }
        }
    }
    app.show_plugin_window((track, slot), false);
}

/// Closes every open native third-party editor across all tracks in the session (used by
/// `close_all_plugin_windows` / `Hide All Floating Windows`).
pub(crate) fn close_all_native_editors(app: &SoundApp) {
    let Some(p) = &app.player else { return };
    let slots: Vec<Slot> = app
        .engine
        .session()
        .tracks
        .iter()
        .flat_map(|t| {
            (0..INSERT_SLOTS)
                .filter(move |&s| t.mixer.inserts.get(s).is_some_and(Option::is_some))
                .map(move |s| (t.id, s))
                .chain(t.instrument.as_ref().map(|_| (t.id, soundcraft_mix::INSTRUMENT_SLOT)))
        })
        .collect();
    for (tid, slot) in slots {
        if p.editor_open(tid, slot) {
            p.close_editor(tid, slot);
        }
    }
}

/// Adds direct native editor toggle and `Parameter Sliders…` access to an occupied insert slot's
/// right-click context menu.
pub(crate) fn insert_menu_editor_items(app: &mut SoundApp, ui: &mut egui::Ui, id: TrackId, slot: usize) {
    let at = (id, slot);
    let Some(plugin) = plugin_at(app, at) else { return };
    if soundcraft_mix::is_third_party(&plugin) {
        if has_native_editor(app, at) {
            let open = app.player.as_ref().is_some_and(|p| p.editor_open(id, slot));
            let label = crate::localization::text(if open { "Close Plugin Editor" } else { "Open Plugin Editor" });
            if ui.button(label).clicked() {
                let _ = handle_slot_click(app, at, false);
                ui.close();
            }
        }
        if ui.button(crate::localization::text("Parameter Sliders…")).clicked() {
            app.show_plugin_window(at, false);
            ui.close();
        }
        ui.separator();
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::Services;
    use serde_json::json;

    #[test]
    fn custom_plugin_editor_leaves_builtin_plugins_on_standard_window_path() {
        let mut app = SoundApp::new(soundcraft_engine::Engine::default(), None, Services::default());
        let _ = app.run("track.new", json!({"kind": "audio", "name": "Vox"}));
        let tid = app.engine.session().tracks[0].id;
        let _ = app.run("mix.insert", json!({"track": tid.0, "slot": 0, "plugin": "gain"}));
        // Built-in plugin (and headless player=None) must return false so standard window path runs.
        assert!(!has_native_editor(&app, (tid, 0)));
        assert!(!handle_slot_click(&mut app, (tid, 0), false));
        open_newly_inserted(&mut app, tid, 0, "gain");
        assert!(app.ui.plugin_windows.contains(&(tid, 0)));
    }
}
