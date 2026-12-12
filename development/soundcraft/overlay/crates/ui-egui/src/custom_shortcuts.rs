//! Custom shortcut hooks:
//! - Fixes Windows/desktop clipboard chords (`Ctrl+X`, `Ctrl+C`, `Ctrl+V` — upstream issue #1408)
//!   by dispatching `egui::Event::Cut`, `Copy`, `Paste` and `PasteImage` when no widget or dialog
//!   owns keyboard focus.

use crate::SoundApp;
use serde_json::json;

/// Dispatch platform clipboard events (`Ctrl+X`, `Ctrl+C`, `Ctrl+V`) emitted by `egui-winit`
/// when `clipboard_shortcuts` is enabled. Must only be called after confirming no text widget
/// or modal dialog owns keyboard focus.
pub fn handle_clipboard_events(app: &mut SoundApp, ctx: &egui::Context) -> bool {
    let commands: Vec<&'static str> = ctx.input(|i| {
        i.events
            .iter()
            .filter_map(|e| match e {
                egui::Event::Cut => Some("edit.cut"),
                egui::Event::Copy => Some("edit.copy"),
                egui::Event::Paste(_) | egui::Event::PasteImage(_) => Some("edit.paste"),
                _ => None,
            })
            .collect()
    });
    for id in &commands {
        let _ = app.run(id, json!({}));
    }
    !commands.is_empty()
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;
    use crate::{MainWindow, Services};

    fn test_app() -> SoundApp {
        let mut app = SoundApp::new(soundcraft_engine::demo::demo_engine(), None, Services::default());
        app.ui.window = MainWindow::Edit;
        app
    }

    #[test]
    fn clipboard_events_dispatch_cut_copy_paste_on_timeline() {
        let ctx = egui::Context::default();
        let mut app = test_app();
        let kick = app.engine.session().track_by_name("Kick").unwrap().id;
        let before = app.engine.session().track(kick).unwrap().clips().len();
        assert!(before > 0);
        let end = app.engine.session().content_end();
        app.run("edit.select", json!({"tracks": [kick.0], "start": 0, "end": end})).unwrap();

        let mut out = ctx.run_ui(egui::RawInput { events: vec![egui::Event::Cut], ..Default::default() }, |ui| {
            assert!(handle_clipboard_events(&mut app, ui.ctx()));
        });
        out.textures_delta.clear();
        assert_eq!(app.engine.session().track(kick).unwrap().clips().len(), 0);
        assert!(app.engine.session().edit.selected_clips.is_empty());

        let mut out = ctx.run_ui(egui::RawInput { events: vec![egui::Event::Paste(String::new())], ..Default::default() }, |ui| {
            assert!(handle_clipboard_events(&mut app, ui.ctx()));
        });
        out.textures_delta.clear();
        assert_eq!(app.engine.session().track(kick).unwrap().clips().len(), before);
    }

    #[test]
    fn paste_image_event_still_pastes_audio_clipboard() {
        let ctx = egui::Context::default();
        let mut app = test_app();
        let kick = app.engine.session().track_by_name("Kick").unwrap().id;
        let end = app.engine.session().content_end();
        app.run("edit.select", json!({"tracks": [kick.0], "start": 0, "end": end})).unwrap();
        app.run("edit.cut", json!({})).unwrap();
        assert_eq!(app.engine.session().track(kick).unwrap().clips().len(), 0);

        let img = std::sync::Arc::new(egui::ColorImage::filled([1, 1], egui::Color32::BLACK));
        let mut out = ctx.run_ui(egui::RawInput { events: vec![egui::Event::PasteImage(img)], ..Default::default() }, |ui| {
            assert!(handle_clipboard_events(&mut app, ui.ctx()));
        });
        out.textures_delta.clear();
        assert!(!app.engine.session().track(kick).unwrap().clips().is_empty());
    }
}
