//! Editor_47 EffectCraft 47 built-in shortcut preset & portable overrides helper.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use crate::settings::shortcuts::{Keymaps, Preset, normalize};

pub const EFFECTCRAFT_47_PRESET: &str = "EffectCraft 47";

/// Non-conflicting EffectCraft 47 shortcuts layered atop After Effects defaults
/// (preserving AE defaults such as `P` = Position reveal, `G` = Pen tool, `[` / `]` = Layer In/Out).
pub const EFFECTCRAFT_47_ENTRIES: &[(&str, &str)] = &[
    ("layer.removeGaps", "Alt+Shift+G"),
    ("layer.selectToEnd", "Alt+Shift+]"),
    ("layer.selectToStart", "Alt+Shift+["),
    ("view.magneticLayerSnap", "Alt+Shift+M"),
    ("renderQueue.quickWorkArea", "Alt+Shift+E"),
    ("window.toggleFloatActivePanel", "Alt+Shift+F"),
    ("window.cycleFloatingFocus", "Alt+F6"),
    ("window.moveToNextMonitor", "Alt+F7"),
];

pub fn effectcraft_47_preset() -> Preset {
    let mut overrides = BTreeMap::new();
    for &(cmd, chord) in EFFECTCRAFT_47_ENTRIES {
        if let Some(norm) = normalize(chord) {
            overrides.insert(cmd.to_string(), vec![norm]);
        }
    }
    Preset { name: EFFECTCRAFT_47_PRESET.to_string(), overrides }
}

/// Ensures the built-in `EffectCraft 47` selectable preset is always available in `Keymaps`.
pub fn ensure_builtin_47_preset(keymaps: &mut Keymaps) {
    if !keymaps.presets.iter().any(|p| p.name == EFFECTCRAFT_47_PRESET) {
        keymaps.presets.insert(0, effectcraft_47_preset());
    }
}

/// Optional portable override JSON path (`<config_dir>/effectcraft47_shortcuts.json`).
pub fn portable_overrides_path(config_dir: Option<&Path>) -> Option<PathBuf> {
    config_dir.map(|d| d.join("effectcraft47_shortcuts.json"))
}

#[cfg(test)]
mod tests {
    use super::{EFFECTCRAFT_47_ENTRIES, EFFECTCRAFT_47_PRESET, effectcraft_47_preset};
    use crate::Session;

    #[test]
    fn effectcraft_47_preset_selects_and_registers_cleanly() {
        let mut s = Session::default();
        assert!(s.keymaps.names().iter().any(|n| n == EFFECTCRAFT_47_PRESET));
        s.keymaps.select(EFFECTCRAFT_47_PRESET).unwrap();
        let p = effectcraft_47_preset();
        for &(cmd, _) in EFFECTCRAFT_47_ENTRIES {
            assert!(p.overrides.contains_key(cmd), "missing preset binding for {cmd}");
        }
    }
}
