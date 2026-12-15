//! Editor_47 FilmCraft 47 built-in shortcut preset & portable user overrides.

use std::path::{Path, PathBuf};

use crate::shortcut_presets::Entry;

pub const FILMCRAFT_47_PRESET: &str = "FilmCraft 47";

/// FilmCraft 47 non-conflicting additions layered onto the Premiere Pro Compatible preset:
/// - Alt+Shift+G: Remove Gaps (Selected / Track)
/// - Alt+Shift+]: Select From Clip to End
/// - Alt+Shift+[: Select From Clip to Start
/// - Alt+Shift+S: Toggle Magnetic Snap Guide (47)
/// - Alt+Shift+F: Float / Dock Active Panel
/// - Alt+F6: Cycle Floating Window Focus
/// - Alt+Shift+E: Quick Export Range (Work Area / Sequence)
pub const FILMCRAFT_47_ADDITIONS: &[Entry] = &[
    ("sequence.removeGapsSelected", "Alt+Shift+G", ""),
    ("timeline.selectFromClipToEnd", "Alt+Shift+]", ""),
    ("timeline.selectFromClipToStart", "Alt+Shift+[", ""),
    ("timeline.magneticSnap", "Alt+Shift+S", ""),
    ("window.toggleFloatActivePanel", "Alt+Shift+F", ""),
    ("window.cycleFloatingFocus", "Alt+F6", ""),
    ("window.moveToNextMonitor", "Alt+F7", ""),
    ("export.quickWorkArea", "Alt+Shift+E", ""),
];

pub fn filmcraft_47() -> Vec<Entry> {
    let mut table = crate::shortcut_presets::premiere();
    table.extend_from_slice(FILMCRAFT_47_ADDITIONS);
    table
}

/// Optional portable override JSON path (`<data_dir>/filmcraft47_shortcuts.json`).
pub fn portable_overrides_path(data_dir: Option<&Path>) -> Option<PathBuf> {
    data_dir.map(|d| d.join("filmcraft47_shortcuts.json"))
}

#[cfg(test)]
mod tests {
    use craft::keymap::{ConflictKind, Platform};

    use crate::Session;
    use crate::shortcuts::FILMCRAFT_47_PRESET;

    #[test]
    fn filmcraft_47_preset_loads_without_key_clashes() {
        for platform in [Platform::Windows, Platform::Mac, Platform::Linux] {
            let mut s = Session { shortcuts: crate::shortcuts::Shortcuts::for_platform(platform), ..Session::default() };
            s.shortcuts.load_preset(FILMCRAFT_47_PRESET).unwrap();
            let clashes: Vec<_> = s
                .shortcuts
                .keymap_for(platform)
                .conflicts()
                .into_iter()
                .filter(|c| c.kind == ConflictKind::Clash)
                .collect();
            assert!(clashes.is_empty(), "Unexpected shortcut clashes in FilmCraft 47 preset ({platform:?}): {clashes:?}");
        }
    }
}
