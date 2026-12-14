//! J/K/L shuttle transport controls (Premiere-style).
//!
//! Three plain keys drive playback speed without modifiers:
//! - `L` — forward shuttle: 1× → 2× → 4× → 8× on quick repeat taps; holding `K` gives slow motion.
//! - `J` — reverse shuttle: −1× → −2× → −4× → −8× on quick repeat taps; holding `K` gives slow motion.
//! - `K` — stop playback, reset rate to 1×, clear the shuttle tap state.
//!
//! Taps must arrive within [`SHUTTLE_TAP_WINDOW`] seconds to stack; otherwise the count resets.
//! The rate and tap state live on [`SoundApp.shuttle`] (not serialized to `ui.json`).

use crate::SoundApp;
use egui::Key;
use serde_json::json;

/// Seconds within which repeated J/L taps stack into a faster shuttle step.
const SHUTTLE_TAP_WINDOW: f64 = 1.0;
/// Maximum forward/reverse shuttle magnitude.
const SHUTTLE_MAX_RATE: f32 = 8.0;
/// Rate divisor while `K` is held (slow motion).
const SHUTTLE_SLOW_DIVISOR: f32 = 4.0;

/// Persistent shuttle state across key presses.
#[derive(Clone, Default)]
pub struct ShuttleState {
    /// The last shuttle key pressed (`J` or `L`).
    pub last_key: Option<Key>,
    /// Consecutive tap count for `last_key`.
    pub taps: u32,
    /// App uptime (seconds) of the most recent tap, for window decay.
    pub last_tap_time: f64,
}

/// Returns the shuttle rate for `key` given `taps` repeats: 1×, 2×, 4×, 8× …
fn shuttle_rate(key: Key, taps: u32) -> f32 {
    let magnitude = 2.0_f32.powi((taps.saturating_sub(1)).clamp(0, 3) as i32);
    let rate = magnitude.clamp(1.0, SHUTTLE_MAX_RATE);
    if key == Key::J { -rate } else { rate }
}

/// Decay the tap count if the last tap fell outside the window, then apply one new tap.
fn tap(st: &mut ShuttleState, key: Key, now: f64) {
    if now - st.last_tap_time > SHUTTLE_TAP_WINDOW || st.last_key != Some(key) {
        st.taps = 1;
        st.last_key = Some(key);
    } else {
        st.taps = st.taps.saturating_add(1);
    }
    st.last_tap_time = now;
}

/// Start (or continue) playback at `rate`, without stopping when already playing.
fn play_at(app: &mut SoundApp, rate: f32) {
    let _ = app.run("transport.set_rate", json!({"rate": rate}));
    if !app.engine.transport.playing {
        let _ = app.run("transport.play", json!({}));
    }
}

/// Stop playback, reset rate to 1×, and clear shuttle state.
pub(crate) fn shuttle_stop(app: &mut SoundApp) {
    let _ = app.run("transport.stop", json!({}));
    let _ = app.run("transport.set_rate", json!({"rate": 1.0}));
    app.shuttle = ShuttleState::default();
}

/// Handle a plain `J` / `K` / `L` key press. Returns `true` when the key was consumed as shuttle.
/// `k_held` is `true` when the `K` key is physically down right now (read from egui input).
pub(crate) fn handle_shuttle_key(app: &mut SoundApp, key: Key, k_held: bool, now: f64) -> bool {
    match key {
        Key::L => {
            let rate = if k_held {
                shuttle_rate(Key::L, app.shuttle.taps.max(1)) / SHUTTLE_SLOW_DIVISOR
            } else {
                tap(&mut app.shuttle, Key::L, now);
                shuttle_rate(Key::L, app.shuttle.taps)
            };
            play_at(app, rate);
            true
        }
        Key::J => {
            let rate = if k_held {
                shuttle_rate(Key::J, app.shuttle.taps.max(1)) / SHUTTLE_SLOW_DIVISOR
            } else {
                tap(&mut app.shuttle, Key::J, now);
                shuttle_rate(Key::J, app.shuttle.taps)
            };
            play_at(app, rate);
            true
        }
        Key::K => {
            shuttle_stop(app);
            true
        }
        _ => false,
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::SoundApp;
    use egui::Key;

    #[test]
    fn shuttle_rate_steps_up_on_taps() {
        assert!((shuttle_rate(Key::L, 1) - 1.0).abs() < 1e-5);
        assert!((shuttle_rate(Key::L, 2) - 2.0).abs() < 1e-5);
        assert!((shuttle_rate(Key::L, 3) - 4.0).abs() < 1e-5);
        assert!((shuttle_rate(Key::L, 4) - 8.0).abs() < 1e-5);
        assert!((shuttle_rate(Key::L, 9) - 8.0).abs() < 1e-5); // clamped
    }

    #[test]
    fn shuttle_rate_is_negative_for_j() {
        assert!((shuttle_rate(Key::J, 1) - (-1.0)).abs() < 1e-5);
        assert!((shuttle_rate(Key::J, 2) - (-2.0)).abs() < 1e-5);
        assert!((shuttle_rate(Key::J, 3) - (-4.0)).abs() < 1e-5);
    }

    #[test]
    fn shuttle_tap_resets_on_key_change() {
        let mut st = ShuttleState::default();
        tap(&mut st, Key::L, 0.0);
        assert_eq!(st.taps, 1);
        tap(&mut st, Key::L, 0.5);
        assert_eq!(st.taps, 2);
        tap(&mut st, Key::J, 0.6); // different key resets
        assert_eq!(st.taps, 1);
        assert_eq!(st.last_key, Some(Key::J));
    }

    #[test]
    fn shuttle_tap_decays_outside_window() {
        let mut st = ShuttleState::default();
        tap(&mut st, Key::L, 0.0);
        assert_eq!(st.taps, 1);
        tap(&mut st, Key::L, 2.0); // outside 1.0s window
        assert_eq!(st.taps, 1);
    }

    #[test]
    fn shuttle_stop_resets_state() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Default::default());
        tap(&mut app.shuttle, Key::L, 0.0);
        tap(&mut app.shuttle, Key::L, 0.2);
        assert!(app.shuttle.taps > 1);
        shuttle_stop(&mut app);
        assert_eq!(app.shuttle.taps, 0);
        assert_eq!(app.shuttle.last_key, None);
    }

    #[test]
    fn shuttle_j_k_l_and_slow_motion_dispatch_through_shortcuts_even_in_commands_focus() {
        use egui::{Event, Modifiers, RawInput};
        use soundcraft_engine::TransportRequest;

        let ctx = egui::Context::default();
        ctx.set_os(egui::os::OperatingSystem::Windows);
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Default::default());
        app.run("options.keyboard_focus", json!({"focus": "commands"})).unwrap();

        let press_key = |app: &mut SoundApp, at: f64, key: Key, k_down: bool| {
            app.uptime = at;
            let mut events = Vec::new();
            if k_down {
                events.push(Event::Key { key: Key::K, physical_key: None, pressed: true, repeat: true, modifiers: Modifiers::NONE });
            }
            events.push(Event::Key { key, physical_key: None, pressed: true, repeat: false, modifiers: Modifiers::NONE });
            events.push(Event::Key { key, physical_key: None, pressed: false, repeat: false, modifiers: Modifiers::NONE });
            if k_down {
                events.push(Event::Key { key: Key::K, physical_key: None, pressed: false, repeat: false, modifiers: Modifiers::NONE });
            }
            ctx.run_ui(RawInput { events, ..Default::default() }, |ui| crate::shortcuts::handle(app, ui.ctx()))
                .textures_delta
                .clear();
        };

        app.engine.transport_requests.clear();
        press_key(&mut app, 1.0, Key::L, false);
        assert_eq!(app.shuttle.taps, 1);
        assert!(matches!(app.engine.transport_requests.first(), Some(TransportRequest::SetRate(r)) if (*r - 1.0).abs() < 1e-4));

        // 2x -> 4x -> 8x on rapid L taps (must beat Commands Focus tab_clip).
        press_key(&mut app, 1.2, Key::L, false);
        press_key(&mut app, 1.4, Key::L, false);
        app.engine.transport_requests.clear();
        press_key(&mut app, 1.6, Key::L, false);
        assert!(app.engine.transport_requests.iter().any(|r| matches!(r, TransportRequest::SetRate(v) if (*v - 8.0).abs() < 1e-4)));

        // Hold K + L -> slow forward motion.
        app.engine.transport_requests.clear();
        press_key(&mut app, 1.7, Key::L, true);
        assert!(app.engine.transport_requests.iter().any(|r| matches!(r, TransportRequest::SetRate(v) if *v > 0.0 && *v < 4.0)));

        // K stops & resets rate to 1.0.
        app.engine.transport_requests.clear();
        press_key(&mut app, 1.8, Key::K, false);
        assert!(app.engine.transport_requests.iter().any(|r| matches!(r, TransportRequest::Stop)));
        assert!(app.engine.transport_requests.iter().any(|r| matches!(r, TransportRequest::SetRate(v) if (*v - 1.0).abs() < 1e-4)));

        // J starts reverse shuttle (-1x, -2x).
        app.engine.transport_requests.clear();
        press_key(&mut app, 2.0, Key::J, false);
        assert!(app.engine.transport_requests.iter().any(|r| matches!(r, TransportRequest::SetRate(v) if (*v + 1.0).abs() < 1e-4)));
        app.engine.transport_requests.clear();
        press_key(&mut app, 2.2, Key::J, false);
        assert!(app.engine.transport_requests.iter().any(|r| matches!(r, TransportRequest::SetRate(v) if (*v + 2.0).abs() < 1e-4)));
    }
}
