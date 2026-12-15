//! Persistent Export Range memory & Quick Work Area export helper for FilmCraft 47.

use filmcraft_time::{Tick, TimeRange};
use serde_json::{Value, json};

use crate::FilmcraftApp;
use crate::panels::export_mode::ExportUi;
use crate::state::Mode;

pub fn record_export_ui(ex: &mut ExportUi) {
    ex.sticky_range = Some(ex.range.clone());
    ex.sticky_custom = Some((ex.custom_start, ex.custom_end));
}

pub fn record_user_range(app: &mut FilmcraftApp) {
    record_export_ui(&mut app.ui.export);
}

pub fn apply_sticky_range(app: &mut FilmcraftApp) {
    let Some(saved) = app.ui.export.sticky_range.clone() else {
        return;
    };
    if saved == "workArea" && app.session.active_sequence().and_then(|q| q.work_area).is_some() {
        app.ui.export.range = saved;
    } else if saved == "custom" || saved == "entire" {
        app.ui.export.range = saved;
        if let Some((start, end)) = app.ui.export.sticky_custom {
            app.ui.export.custom_start = start;
            app.ui.export.custom_end = end;
        }
    }
}

/// Switches to Export Mode pre-configured to Work Area (or In/Out / Entire Sequence) and persists selection.
pub fn quick_export_work_area(app: &mut FilmcraftApp) -> Result<Value, String> {
    let seq = app.session.active_sequence().ok_or_else(|| "Open a sequence first.".to_string())?;
    if let Some(work) = seq.work_area {
        app.ui.export.range = "workArea".into();
        let _ = TimeRange::from_bounds(work.start, work.end());
    } else if seq.mark_in.is_some() || seq.mark_out.is_some() {
        app.ui.export.range = "inOut".into();
    } else if seq.duration() > Tick::ZERO {
        let _ = app.session.execute(
            "sequence.setWorkArea",
            json!({ "start": 0, "end": seq.duration().0 }),
        );
        app.ui.export.range = "workArea".into();
    } else {
        app.ui.export.range = "entire".into();
    }
    record_user_range(app);
    app.set_mode(Mode::Export);
    Ok(json!({ "mode": "export", "range": app.ui.export.range }))
}

#[cfg(test)]
mod tests {
    use filmcraft_engine::Session;
    use serde_json::json;

    use super::{apply_sticky_range, quick_export_work_area, record_user_range};
    use crate::FilmcraftApp;

    #[test]
    fn quick_export_work_area_sets_work_area_and_opens_export_mode() {
        let mut s = Session::default();
        s.execute("file.openDemoProject", json!({})).unwrap();
        s.execute("file.newSequence", json!({"name": "Exp47"})).unwrap();
        let mut app = FilmcraftApp::new(s, &egui::Context::default());
        app.ui.export.range = "custom".into();
        app.ui.export.custom_start = 1.5;
        app.ui.export.custom_end = 5.5;
        record_user_range(&mut app);
        app.ui.export.range = "entire".into();
        apply_sticky_range(&mut app);
        assert_eq!(app.ui.export.range, "custom");
        assert!((app.ui.export.custom_start - 1.5).abs() < 1e-6);

        let res = quick_export_work_area(&mut app).unwrap();
        assert_eq!(res["mode"], "export");
    }
}
