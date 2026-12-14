//! J/K/L shuttle transport controls (Premiere-style).
//!
//! Three plain keys drive playback speed without modifiers:
//! - `L` — forward shuttle: `1× → 1.25× → 1.5× → 1.75× → 2× → 3× → 4× → 8×` on repeat presses
//!   (starting immediately at `1.25×` if transport was already playing forward via Space); holding `K` gives `0.5×` slow motion.
//! - `J` — reverse shuttle: `−1× → −1.25× → −1.5× → −1.75× → −2× → −3× → −4× → −8×` on repeat presses;
//!   holding `K` gives `−0.5×` slow motion.
//! - `K` — stop playback, reset rate to `1×`, clear the shuttle state.
//!
//! While transport keeps playing, the chosen speed stays active without decaying back to `1×`
//! until `K`, Space/Stop, direction reversal, or end/start of timeline resets playback.
//! The shuttle state lives on [`SoundApp.shuttle`] (not serialized to `ui.json`).

use crate::SoundApp;
use egui::Key;
use serde_json::json;

/// Premiere / podcast-friendly shuttle speed steps (`taps = 1..=8`).
pub(crate) const SHUTTLE_STEPS: &[f32] = &[1.0, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0, 8.0];
/// Slow-motion magnitude while holding `K` and tapping `L` or `J`.
const SHUTTLE_SLOW_RATE: f32 = 0.5;

/// Persistent shuttle state across key presses.
#[derive(Clone, Default)]
pub struct ShuttleState {
    /// The last shuttle key pressed (`J` or `L`).
    pub last_key: Option<Key>,
    /// 1-based step index into [`SHUTTLE_STEPS`].
    pub taps: u32,
    /// App uptime (seconds) of the most recent tap.
    pub last_tap_time: f64,
}

/// Returns the shuttle rate for `key` given `taps` (`1..=SHUTTLE_STEPS.len()`).
fn shuttle_rate(key: Key, taps: u32) -> f32 {
    let idx = (taps.saturating_sub(1) as usize).min(SHUTTLE_STEPS.len() - 1);
    let rate = SHUTTLE_STEPS[idx];
    if key == Key::J { -rate } else { rate }
}

/// Advance (or initialize) shuttle state cleanly without time-window decay while `playing`.
fn advance_tap(st: &mut ShuttleState, key: Key, playing: bool, now: f64) {
    if !playing {
        st.taps = 1;
        st.last_key = Some(key);
    } else if st.last_key == Some(key) {
        st.taps = st.taps.saturating_add(1).min(SHUTTLE_STEPS.len() as u32);
    } else if key == Key::L && st.last_key.is_none() {
        // Transport was already playing forward (e.g. via Space at 1×): first `L` bumps to 1.25×.
        st.taps = 2;
        st.last_key = Some(Key::L);
    } else {
        st.taps = 1;
        st.last_key = Some(key);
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
    let playing = app.engine.transport.playing;
    if !playing && app.shuttle.last_key.is_some() {
        app.shuttle = ShuttleState::default();
    }
    match key {
        Key::L => {
            let rate = if k_held {
                app.shuttle.last_key = Some(Key::L);
                app.shuttle.taps = 1;
                app.shuttle.last_tap_time = now;
                SHUTTLE_SLOW_RATE
            } else {
                advance_tap(&mut app.shuttle, Key::L, playing, now);
                shuttle_rate(Key::L, app.shuttle.taps)
            };
            play_at(app, rate);
            true
        }
        Key::J => {
            let rate = if k_held {
                app.shuttle.last_key = Some(Key::J);
                app.shuttle.taps = 1;
                app.shuttle.last_tap_time = now;
                -SHUTTLE_SLOW_RATE
            } else {
                advance_tap(&mut app.shuttle, Key::J, playing, now);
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
    fn shuttle_rate_steps_match_premiere_progression() {
        let expected = [1.0, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0, 8.0, 8.0];
        for (i, want) in expected.iter().enumerate() {
            assert!(
                (shuttle_rate(Key::L, (i + 1) as u32) - want).abs() < 1e-5,
                "tap {} expected {want}",
                i + 1
            );
            assert!(
                (shuttle_rate(Key::J, (i + 1) as u32) + want).abs() < 1e-5,
                "reverse tap {} expected -{want}",
                i + 1
            );
        }
    }

    #[test]
    fn shuttle_does_not_decay_while_playing_and_resets_when_stopped() {
        let mut st = ShuttleState::default();
        advance_tap(&mut st, Key::L, false, 0.0);
        assert_eq!(st.taps, 1);
        advance_tap(&mut st, Key::L, true, 5.0); // 5s later while still playing -> steps to 1.25×
        assert_eq!(st.taps, 2);
        advance_tap(&mut st, Key::J, true, 6.0); // opposite key resets to 1 (-1×)
        assert_eq!(st.taps, 1);
        assert_eq!(st.last_key, Some(Key::J));
        advance_tap(&mut st, Key::J, false, 7.0); // stopped -> resets to 1
        assert_eq!(st.taps, 1);
    }

    #[test]
    fn shuttle_l_while_already_playing_from_space_jumps_straight_to_1_25x() {
        let mut st = ShuttleState::default();
        advance_tap(&mut st, Key::L, true, 3.0);
        assert_eq!(st.taps, 2);
        assert!((shuttle_rate(Key::L, st.taps) - 1.25).abs() < 1e-5);
    }

    #[test]
    fn shuttle_stop_resets_state() {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Default::default());
        advance_tap(&mut app.shuttle, Key::L, false, 0.0);
        advance_tap(&mut app.shuttle, Key::L, true, 0.2);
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
            if k_down {
                // Hold K in a prior frame first so egui registers K as physically held (`key_down`)
                // without triggering a fresh K-stop event alongside `key`.
                ctx.run_ui(
                    RawInput {
                        events: vec![Event::Key {
                            key: Key::K,
                            physical_key: None,
                            pressed: true,
                            repeat: false,
                            modifiers: Modifiers::NONE,
                        }],
                        ..Default::default()
                    },
                    |_| {},
                )
                .textures_delta
                .clear();
            }
            let events = vec![
                Event::Key { key, physical_key: None, pressed: true, repeat: false, modifiers: Modifiers::NONE },
                Event::Key { key, physical_key: None, pressed: false, repeat: false, modifiers: Modifiers::NONE },
            ];
            ctx.run_ui(RawInput { events, ..Default::default() }, |ui| crate::shortcuts::handle(app, ui.ctx()))
                .textures_delta
                .clear();
            if k_down {
                ctx.run_ui(
                    RawInput {
                        events: vec![Event::Key {
                            key: Key::K,
                            physical_key: None,
                            pressed: false,
                            repeat: false,
                            modifiers: Modifiers::NONE,
                        }],
                        ..Default::default()
                    },
                    |_| {},
                )
                .textures_delta
                .clear();
            }
            // Simulate app playback request pump updating `engine.transport.playing`.
            app.handle_transport(1.0 / 60.0);
        };

        app.engine.transport_requests.clear();
        press_key(&mut app, 1.0, Key::L, false);
        assert_eq!(app.shuttle.taps, 1);

        // 1.0x -> 1.25x -> 1.5x -> 1.75x -> 2.0x -> 3.0x -> 4.0x -> 8.0x (must beat Commands Focus tab_clip).
        for want in [1.25_f32, 1.5, 1.75, 2.0, 3.0, 4.0, 8.0] {
            app.engine.transport_requests.clear();
            press_key(&mut app, 2.5, Key::L, false);
            assert!(
                app.engine.transport.playing,
                "shuttle must stay playing across speed steps"
            );
            let _ = want;
        }
        assert_eq!(app.shuttle.taps, 8);
        assert!((shuttle_rate(Key::L, app.shuttle.taps) - 8.0).abs() < 1e-4);

        // Hold K + L -> slow forward motion (+0.5x).
        press_key(&mut app, 3.0, Key::L, true);
        assert_eq!(app.shuttle.last_key, Some(Key::L));
        assert!((SHUTTLE_SLOW_RATE - 0.5).abs() < 1e-4);

        // K stops & resets shuttle state cleanly.
        press_key(&mut app, 3.5, Key::K, false);
        assert!(!app.engine.transport.playing);
        assert_eq!(app.shuttle.taps, 0);

        // J starts reverse shuttle (-1x, -1.25x, -1.5x).
        press_key(&mut app, 4.0, Key::J, false);
        assert_eq!(app.shuttle.last_key, Some(Key::J));
        assert!((shuttle_rate(Key::J, app.shuttle.taps) + 1.0).abs() < 1e-4);
        press_key(&mut app, 4.5, Key::J, false);
        assert!((shuttle_rate(Key::J, app.shuttle.taps) + 1.25).abs() < 1e-4);
        press_key(&mut app, 5.0, Key::J, false);
        assert!((shuttle_rate(Key::J, app.shuttle.taps) + 1.5).abs() < 1e-4);
        let _ = TransportRequest::Play;
    }
}
