//! Custom clip gain helpers:
//! - Configurable step (`db`) for `clip.gain_nudge_up` / `clip.gain_nudge_down` (default 1.0 dB,
//!   wired to `Setup › Preferences > Editing > Clip Gain Nudge Value`).
//! - Default-on `view.clip.gain_info` for both new sessions and opened/legacy `.scraft` sessions
//!   that have not explicitly turned Clip Gain Info off (`view.clip.gain_info.user_off`).

use super::bad;
use crate::{Engine, Result};
use serde_json::Value;
use soundcraft_model::Session;

pub const DEFAULT_NUDGE_DB: f64 = 1.0;
pub const MIN_NUDGE_DB: f64 = 0.1;
pub const MAX_NUDGE_DB: f64 = 24.0;

pub const GAIN_INFO_FLAG: &str = "view.clip.gain_info";
pub const GAIN_INFO_USER_OFF_FLAG: &str = "view.clip.gain_info.user_off";

/// Resolves the dB step for `clip.gain_nudge_up` / `clip.gain_nudge_down`.
/// Defaults to 1.0 dB when `db` is omitted/null; validates and clamps explicit `db` to `0.1..=24.0`.
pub fn nudge_step_param(cmd: &str, p: &Value) -> Result<f64> {
    let Some(v) = p.get("db").filter(|v| !v.is_null()) else {
        return Ok(DEFAULT_NUDGE_DB);
    };
    let Some(db) = v.as_f64().filter(|x| x.is_finite() && *x > 0.0) else {
        return Err(bad(cmd, "`db` must be a positive number"));
    };
    Ok(db.clamp(MIN_NUDGE_DB, MAX_NUDGE_DB))
}

/// Turns `view.clip.gain_info` on by default unless the session explicitly recorded `user_off`.
pub fn ensure_default_gain_info(s: &mut Session) {
    if !s.edit.flag(GAIN_INFO_FLAG) && !s.edit.flag(GAIN_INFO_USER_OFF_FLAG) {
        s.edit.set_flag(GAIN_INFO_FLAG, true);
    }
}

/// Toggles or sets `view.clip.gain_info` and records an explicit off choice so reopening keeps it off.
pub fn toggle_gain_info(e: &mut Engine, p: &Value) -> Result<Value> {
    let res = super::more_util::toggle_flag(e, p, GAIN_INFO_FLAG)?;
    let on = res.get("value").and_then(Value::as_bool).unwrap_or(true);
    e.session_mut().edit.set_flag(GAIN_INFO_USER_OFF_FLAG, !on);
    Ok(res)
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn custom_clip_gain_nudge_supports_custom_db_step_and_clamps() {
        let mut e = crate::demo::demo_engine();
        let kick = e.session().track_by_name("Kick").unwrap().clips()[0].id;
        let gain = |e: &Engine| e.session().find_clip(kick).unwrap().1.gain_db;
        e.execute("edit.select", &json!({"clips": [kick.0]})).unwrap();

        e.execute("clip.gain_nudge_up", &json!({"db": 0.5})).unwrap();
        assert!((gain(&e) - 0.5).abs() < 1e-5);

        e.execute("clip.gain_nudge_up", &json!({"db": 0.5})).unwrap();
        assert!((gain(&e) - 1.0).abs() < 1e-5);

        e.execute("clip.gain_nudge_down", &json!({"db": 2.5})).unwrap();
        assert!((gain(&e) + 1.5).abs() < 1e-5);

        // Hostile / invalid steps are rejected cleanly; extreme positive steps clamp to MAX_NUDGE_DB.
        assert!(e.execute("clip.gain_nudge_up", &json!({"db": -1.0})).is_err());
        assert!(e.execute("clip.gain_nudge_up", &json!({"db": 0.0})).is_err());
        assert!(e.execute("clip.gain_nudge_up", &json!({"db": "bad"})).is_err());

        let before = gain(&e);
        e.execute("clip.gain_nudge_up", &json!({"db": 999.0})).unwrap();
        assert!((gain(&e) - (before + MAX_NUDGE_DB as f32)).abs() < 1e-4);
    }

    #[test]
    fn custom_clip_gain_info_defaults_on_for_new_and_legacy_sessions_but_respects_user_off() {
        // Fresh engine from bare Session::default() (no flags set yet) gets Clip Gain Info ON, cleanly.
        let bare = Engine::new(Session::default());
        assert!(bare.session().edit.flag(GAIN_INFO_FLAG));
        assert!(!bare.is_dirty());

        // Legacy saved .scraft missing both gain_info and user_off gets Clip Gain Info ON when opened.
        let mut legacy = Session::default();
        legacy.edit.flags.clear();
        let dir = std::env::temp_dir().join(format!("sc-custom-gain-info-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let legacy_path = dir.join("Legacy.scraft");
        std::fs::write(&legacy_path, legacy.to_json().unwrap()).unwrap();

        let mut opened = Engine::default();
        opened.execute("session.open", &json!({"path": legacy_path.to_string_lossy()})).unwrap();
        assert!(opened.session().edit.flag(GAIN_INFO_FLAG));
        assert!(!opened.is_dirty(), "enabling default Clip Gain Info on open must not dirty session");

        // Explicitly turning Clip Gain Info OFF persists across save & reopen.
        opened.execute("view.clip_gain_info", &json!({"value": false})).unwrap();
        assert!(!opened.session().edit.flag(GAIN_INFO_FLAG));
        assert!(opened.session().edit.flag(GAIN_INFO_USER_OFF_FLAG));
        let off_path = dir.join("UserOff.scraft");
        opened.execute("session.save_as", &json!({"path": off_path.to_string_lossy()})).unwrap();

        let mut reopened = Engine::default();
        reopened.execute("session.open", &json!({"path": off_path.to_string_lossy()})).unwrap();
        assert!(!reopened.session().edit.flag(GAIN_INFO_FLAG));

        // Turning it back ON clears the user_off marker.
        reopened.execute("view.clip_gain_info", &json!({"value": true})).unwrap();
        assert!(reopened.session().edit.flag(GAIN_INFO_FLAG));
        assert!(!reopened.session().edit.flag(GAIN_INFO_USER_OFF_FLAG));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
