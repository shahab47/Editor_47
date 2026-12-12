//! Multi-monitor window management:
//! - Remembers monitor position, logical size and maximized state of the separate Mix window AND
//!   detachable native OS tool windows (Transport, Big Counter, Video, Video Universe, Plugin windows)
//!   in `ui.json`.
//! - Dispatches keyboard shortcuts while any detached OS window has focus (without double-firing on
//!   embedded fallback backends).
//! - Makes `Cmd/Ctrl+=` switch focus bidirectionally between Edit (Monitor 1) and Mix (Monitor 2+).
//! - Keeps the main window on Edit when the separate Mix window is closed.
//! - Surfaces `Window › Mix in Separate Window` right under `Window › Edit` without scrolling.

use crate::{MainWindow, SoundApp};
use serde_json::{Value, json};
use std::collections::BTreeMap;

const DEFAULT_MIX_SIZE: [f32; 2] = [1100.0, 720.0];
const MIN_MIX_SIZE: [f32; 2] = [480.0, 320.0];

/// Saved geometry for an OS window (`ui.json`, backwards-compatible via `#[serde(default)]`).
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct WindowGeometry {
    pub pos: Option<[f32; 2]>,
    pub size: Option<[f32; 2]>,
    pub maximized: bool,
}

/// Saved multi-monitor geometry for the separate Mix window and detached tool windows (`ui.json`).
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct MixWindowLayout {
    pub pos: Option<[f32; 2]>,
    pub size: Option<[f32; 2]>,
    pub maximized: bool,
    pub tools: BTreeMap<String, WindowGeometry>,
}

/// Frozen per-open snapshot stored in egui temp data so dragging/resizing never feeds back into
/// `ViewportBuilder` and fights the OS window manager.
#[derive(Debug, Clone, Default)]
struct InitialSnapshot {
    geom: WindowGeometry,
    last_frame: u64,
}

/// Configuration for a detachable native OS tool window.
pub struct ToolWindowSpec<'a> {
    pub key: &'a str,
    pub title: &'a str,
    pub default_size: [f32; 2],
    pub min_size: [f32; 2],
    pub resizable: bool,
    pub persist: bool,
    pub focus: bool,
    pub fallback_pos: Option<[f32; 2]>,
}

impl<'a> ToolWindowSpec<'a> {
    pub fn new(key: &'a str, title: &'a str, default_size: [f32; 2]) -> Self {
        Self {
            key,
            title,
            default_size,
            min_size: [180.0, 64.0],
            resizable: true,
            persist: true,
            focus: false,
            fallback_pos: None,
        }
    }
}

/// Per-frame feedback reported by [`show_tool_window`].
#[derive(Debug, Clone, Copy, Default)]
pub struct ToolWindowOutcome {
    pub focused: bool,
    pub outer_pos: Option<[f32; 2]>,
}

fn sane_size(size: Option<[f32; 2]>, min_size: [f32; 2], default_size: [f32; 2]) -> [f32; 2] {
    match size {
        Some([w, h]) if w.is_finite() && h.is_finite() && w >= min_size[0] && h >= min_size[1] => {
            [w.min(16_384.0), h.min(16_384.0)]
        }
        _ => default_size,
    }
}

fn sane_pos(pos: Option<[f32; 2]>) -> Option<[f32; 2]> {
    match pos {
        Some([x, y]) if x.is_finite() && y.is_finite() && x.abs() <= 32_768.0 && y.abs() <= 32_768.0 => Some([x, y]),
        _ => None,
    }
}

fn snapshot_key(key: &str) -> egui::Id {
    egui::Id::unique(("soundcraft.custom_window.initial", key))
}

fn load_or_freeze_snapshot(ctx: &egui::Context, key: &str, fresh: impl FnOnce() -> WindowGeometry) -> WindowGeometry {
    let now = ctx.cumulative_frame_nr();
    let id = snapshot_key(key);
    ctx.data_mut(|d| {
        if let Some(mut snap) = d.get_temp::<InitialSnapshot>(id)
            && now.saturating_sub(snap.last_frame) <= 1
        {
            snap.last_frame = now;
            let geom = snap.geom.clone();
            d.insert_temp(id, snap);
            return geom;
        }
        let geom = fresh();
        d.insert_temp(id, InitialSnapshot { geom: geom.clone(), last_frame: now });
        geom
    })
}

fn clear_snapshot(ctx: &egui::Context, key: &str) {
    ctx.data_mut(|d| d.remove_temp::<InitialSnapshot>(snapshot_key(key)));
}

fn read_viewport_state(ctx: &egui::Context) -> (bool, bool, Option<egui::Rect>, Option<egui::Rect>, bool) {
    ctx.input(|i| {
        let vp = i.viewport();
        (
            vp.focused.unwrap_or(false),
            vp.maximized.unwrap_or(false),
            vp.inner_rect,
            vp.outer_rect,
            vp.close_requested(),
        )
    })
}

fn record_geometry(geom: &mut WindowGeometry, maximized: bool, inner: Option<egui::Rect>, outer: Option<egui::Rect>, min_size: [f32; 2]) {
    geom.maximized = maximized;
    if !maximized {
        if let Some(r) = inner {
            let s = [r.width().round(), r.height().round()];
            if s[0] >= min_size[0] && s[1] >= min_size[1] {
                geom.size = Some(s);
            }
        }
        if let Some(r) = outer {
            let p = [r.min.x.round(), r.min.y.round()];
            if sane_pos(Some(p)).is_some() {
                geom.pos = Some(p);
            }
        }
    }
}

/// Show the Mix window in its own native OS window, remembering its monitor position/size and
/// handling keyboard shortcuts while focused.
pub fn show_separate_mix(app: &mut SoundApp, ctx: &egui::Context) {
    let title = format!(
        "{}  —  {}  —  {}",
        app.engine.session().name,
        crate::localization::text("Mix"),
        crate::os_window::name_for(crate::os_window::identity())
    );
    let vp_id = egui::ViewportId::from_hash_of("soundcraft.mix");
    let initial = load_or_freeze_snapshot(ctx, "mix", || WindowGeometry {
        pos: app.ui.mix_window.pos,
        size: app.ui.mix_window.size,
        maximized: app.ui.mix_window.maximized,
    });
    let mut builder = crate::os_window::builder()
        .with_title(title)
        .with_inner_size(sane_size(initial.size, MIN_MIX_SIZE, DEFAULT_MIX_SIZE))
        .with_min_inner_size(MIN_MIX_SIZE);
    if let Some(pos) = sane_pos(initial.pos) {
        builder = builder.with_position(pos);
    }
    if initial.maximized {
        builder = builder.with_maximized(true);
    }

    ctx.show_viewport_immediate(vp_id, builder, |ui, class| {
        ui.set_style(ui.ctx().global_style());
        if std::mem::take(&mut app.focus_mix) {
            ui.ctx().send_viewport_cmd(egui::ViewportCommand::Focus);
        }

        let (focused, maximized, inner, outer, close_requested) = read_viewport_state(ui.ctx());
        app.mix_focused = focused;
        let mut geom = WindowGeometry {
            pos: app.ui.mix_window.pos,
            size: app.ui.mix_window.size,
            maximized: app.ui.mix_window.maximized,
        };
        record_geometry(&mut geom, maximized, inner, outer, MIN_MIX_SIZE);
        app.ui.mix_window.pos = geom.pos;
        app.ui.mix_window.size = geom.size;
        app.ui.mix_window.maximized = geom.maximized;

        // Dispatch global shortcuts while the separate Mix OS window has focus (avoid double-firing
        // on embedded fallback backends where the root viewport already ran shortcuts::handle).
        if class != egui::ViewportClass::EmbeddedWindow {
            crate::shortcuts::handle(app, ui.ctx());
        }
        crate::mix_window::show(app, ui);

        if close_requested {
            clear_snapshot(ctx, "mix");
            close_separate_mix(app);
        }
    });
}

/// Shows `body` in its own native OS window (Transport, Big Counter, Video, Video Universe, or
/// built-in Plugin windows) so it can be moved freely across monitors. Remembers position and size
/// when `spec.persist` is true, and dispatches keyboard shortcuts while focused.
pub fn show_tool_window(
    app: &mut SoundApp,
    ctx: &egui::Context,
    spec: &ToolWindowSpec<'_>,
    open: &mut bool,
    mut body: impl FnMut(&mut SoundApp, &mut egui::Ui),
) -> ToolWindowOutcome {
    if !*open {
        clear_snapshot(ctx, spec.key);
        return ToolWindowOutcome::default();
    }
    let initial = load_or_freeze_snapshot(ctx, spec.key, || {
        let mut geom = if spec.persist {
            app.ui.mix_window.tools.get(spec.key).cloned().unwrap_or_default()
        } else {
            WindowGeometry::default()
        };
        if geom.pos.is_none() {
            geom.pos = spec.fallback_pos;
        }
        geom
    });
    let mut builder = crate::os_window::builder()
        .with_title(spec.title)
        .with_inner_size(sane_size(initial.size, spec.min_size, spec.default_size))
        .with_min_inner_size(spec.min_size)
        .with_resizable(spec.resizable);
    if let Some(pos) = sane_pos(initial.pos) {
        builder = builder.with_position(pos);
    }
    if initial.maximized {
        builder = builder.with_maximized(true);
    }

    let vp_id = egui::ViewportId::from_hash_of(("soundcraft.tool_window", spec.key));
    let mut outcome = ToolWindowOutcome::default();
    ctx.show_viewport_immediate(vp_id, builder, |ui, class| {
        ui.set_style(ui.ctx().global_style());
        let native = class != egui::ViewportClass::EmbeddedWindow;
        if spec.focus && native {
            ui.ctx().send_viewport_cmd(egui::ViewportCommand::Focus);
        }

        let (focused, maximized, inner, outer, close_requested) = read_viewport_state(ui.ctx());
        outcome.focused = focused;
        outcome.outer_pos = outer.and_then(|r| sane_pos(Some([r.min.x.round(), r.min.y.round()])));
        if spec.persist && native {
            let entry = app.ui.mix_window.tools.entry(spec.key.to_string()).or_default();
            record_geometry(entry, maximized, inner, outer, spec.min_size);
        }

        if native {
            ui.painter().rect_filled(ui.max_rect(), 0.0, crate::theme::Tokens::current().window_bg);
            crate::shortcuts::handle(app, ui.ctx());
        }
        egui::Frame::NONE.inner_margin(egui::Margin::same(6)).show(ui, |ui| body(app, ui));

        if close_requested {
            clear_snapshot(ctx, spec.key);
            *open = false;
        }
    });
    outcome
}

/// Moves `Window › Mix in Separate Window` to right under `Window › Edit`, visible without scrolling.
pub fn place_mix_separate_item(roots: &mut [crate::menus::MenuNode]) {
    let path = "Window > Mix in Separate Window";
    let Some(window) = roots.iter_mut().find(|n| n.path == "Window") else { return };
    let Some(from) = window.children.iter().position(|n| n.path == path) else { return };
    let node = window.children.remove(from);
    let at = window.children.iter().position(|n| n.path == "Window > Edit").map_or(window.children.len(), |i| i + 1);
    window.children.insert(at, node);
}

/// Closing the separate Mix window leaves the main window on Edit (instead of replacing Edit with Mix).
pub fn close_separate_mix(app: &mut SoundApp) {
    app.ui.mix_separate = false;
    app.mix_focused = false;
    app.ui.window = MainWindow::Edit;
    app.focus_edit = true;
}

/// Bring the main (Edit) OS window to the front when requested from the Mix window, and reset
/// the cached Mix initial-geometry snapshot whenever the separate Mix window is closed.
pub fn apply_root_focus(app: &mut SoundApp, ctx: &egui::Context) {
    if !app.ui.mix_separate {
        app.mix_focused = false;
        clear_snapshot(ctx, "mix");
    }
    if std::mem::take(&mut app.focus_edit) {
        ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
    }
}

/// `window.toggle_mix_edit` (`Cmd/Ctrl+=`):
/// - In single-window mode: toggles between Edit and Mix.
/// - In separate-window mode: switches OS focus bidirectionally between Edit and Mix.
pub fn toggle_mix_edit(app: &mut SoundApp) -> Value {
    if app.ui.mix_separate {
        if app.mix_focused {
            app.focus_edit = true;
            app.focus_mix = false;
        } else {
            app.focus_mix = true;
            app.focus_edit = false;
        }
    } else {
        app.ui.window = if app.ui.window == MainWindow::Edit { MainWindow::Mix } else { MainWindow::Edit };
    }
    json!({"window": app.ui.window, "mix_separate": app.ui.mix_separate})
}

#[cfg(test)]
#[allow(clippy::unwrap_used, clippy::expect_used)]
mod tests {
    use super::*;
    use crate::Services;

    #[test]
    fn custom_mix_in_separate_window_sits_under_edit_in_the_window_menu() {
        let window = crate::menus::tree().into_iter().find(|n| n.path == "Window").expect("Window menu");
        let paths: Vec<&str> = window.children.iter().map(|n| n.path.as_str()).collect();
        let edit = paths.iter().position(|p| *p == "Window > Edit").expect("Edit item");
        assert_eq!(paths.get(edit + 1), Some(&"Window > Mix in Separate Window"));
    }

    #[test]
    fn custom_toggle_mix_edit_switches_focus_bidirectionally_in_separate_mode() {
        let mut app = SoundApp::new(soundcraft_engine::Engine::default(), None, Services::default());
        app.ui.mix_separate = true;
        app.mix_focused = false;
        let _ = toggle_mix_edit(&mut app);
        assert!(app.focus_mix);
        assert!(!app.focus_edit);

        app.focus_mix = false;
        app.mix_focused = true;
        let _ = toggle_mix_edit(&mut app);
        assert!(app.focus_edit);
        assert!(!app.focus_mix);
    }

    #[test]
    fn custom_closing_separate_mix_keeps_edit_window_active() {
        let mut app = SoundApp::new(soundcraft_engine::Engine::default(), None, Services::default());
        app.ui.mix_separate = true;
        app.ui.window = MainWindow::Edit;
        close_separate_mix(&mut app);
        assert!(!app.ui.mix_separate);
        assert_eq!(app.ui.window, MainWindow::Edit);
        assert!(app.focus_edit);
    }

    #[test]
    fn custom_window_geometry_validates_multi_monitor_coordinates() {
        // Negative coordinates are valid for monitors placed left/above the primary display.
        assert_eq!(sane_pos(Some([-1920.0, 0.0])), Some([-1920.0, 0.0]));
        assert_eq!(sane_pos(Some([1920.0, 120.0])), Some([1920.0, 120.0]));
        assert_eq!(sane_pos(Some([f32::NAN, 0.0])), None);
        assert_eq!(sane_size(Some([1920.0, 1080.0]), MIN_MIX_SIZE, DEFAULT_MIX_SIZE), [1920.0, 1080.0]);
        assert_eq!(sane_size(Some([100.0, 100.0]), MIN_MIX_SIZE, DEFAULT_MIX_SIZE), DEFAULT_MIX_SIZE);
    }

    #[test]
    fn custom_tool_window_layout_serializes_with_backwards_compatibility() {
        let legacy: MixWindowLayout = serde_json::from_str(r#"{"pos":[1920,0],"size":[1200,800],"maximized":false}"#).unwrap();
        assert_eq!(legacy.pos, Some([1920.0, 0.0]));
        assert!(legacy.tools.is_empty());
    }
}
