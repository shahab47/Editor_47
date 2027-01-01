// Bistoori Video — Automatic After Effects Titraj Guest Clip Replacement Script
// Usage (when Adobe After Effects is installed):
//   AfterFX.exe -r "ae_replace_titraj_guest.jsx"
// Reads args from sibling JSON file: ae_titraj_job.json
//   { "aep_path": "...", "guest_clip_path": "...", "save_aep_path": "..." }

(function () {
    var scriptFile = new File($.fileName);
    var jobFile = new File(scriptFile.parent.fsName + "/ae_titraj_job.json");
    if (!jobFile.exists) {
        alert("Missing ae_titraj_job.json next to script.");
        return;
    }
    jobFile.open("r");
    var raw = jobFile.read();
    jobFile.close();
    var job = eval("(" + raw + ")");

    app.beginSuppressDialogs();
    var projFile = new File(job.aep_path);
    if (!projFile.exists) {
        app.endSuppressDialogs(false);
        return;
    }
    app.open(projFile);

    var guestFile = new File(job.guest_clip_path);
    var replaced = 0;
    for (var i = 1; i <= app.project.numItems; i++) {
        var item = app.project.item(i);
        if (item instanceof FootageItem) {
            var isMissing = item.footageMissing;
            var nm = (item.name || "").toLowerCase();
            if (isMissing || nm.indexOf("c0353") !== -1 || nm.indexOf("c0002") !== -1) {
                item.replace(guestFile);
                replaced++;
            }
        }
    }

    var outAep = new File(job.save_aep_path);
    app.project.save(outAep);
    app.endSuppressDialogs(false);
})();
