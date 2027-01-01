---
name: sepanj-video-editor
description: >-
  Generate standardized "Sepanj Visual / YouTube" («سپنج تصویری» / «سپنج یوتیوبی») 1080p 1Mbps MP4 podcast videos from a Photoshop (.psd) file and audio file (.mp3/.wav) in Editor_47/sepanj/video.
---

# Sepanj Video Editor (`sepanj/video/`)

Read and follow the complete single-source documentation in:
- [sepanj/video/SKILL.md](../../../sepanj/video/SKILL.md)
- [sepanj/video/README.md](../../../sepanj/video/README.md)
- [sepanj/video/docs/WORKFLOW_ARCHITECTURE.md](../../../sepanj/video/docs/WORKFLOW_ARCHITECTURE.md)

## Quick Playbook
1. Verify/auto-install environment (`node_modules`, Chromium, Python libs, FFmpeg, Remotion plugin):
   ```powershell
   python sepanj/video/scripts/env_config.py --bootstrap
   ```
2. Prepare episode assets (inside `<episode>/scratch/` with 4-gate raw protection):
   ```powershell
   python sepanj/video/scripts/prepare_sepanj.py --dir "<EPISODE_DIR>"
   ```
3. Preview still check & full chunked render (25,000-frame chunks, `1 Mbps`, `1920x1080 @ 30fps`):
   ```powershell
   python sepanj/video/scripts/render_sepanj.py --preview-only
   python sepanj/video/scripts/render_sepanj.py
   ```

## Routing & State

| نوع کار | چه چیزی بخوان |
|---|---|
| معماری PSD/صدا، لایه‌ها، ویژوالایزر، پریست رندر | [sepanj/video/SKILL.md](../../../sepanj/video/SKILL.md) (فقط همین یک فایل) |
| آماده‌سازی/رندر و خطاهای تأییدشده | [sepanj/video/references/troubleshooting.md](../../../sepanj/video/references/troubleshooting.md) |
| دروازهٔ یک‌بارهٔ کالرگریدینگ (پیش از رندر/خروجی) | [shared/docs/color_grading_policy.md](../../../shared/docs/color_grading_policy.md) · `color_grading_gate.py status` ← در صورت تأیید کاربر [packages/color-grading/SKILL.md](../../../packages/color-grading/SKILL.md) |

- اگر `sepanj/video/docs/state/<episode>/state.json` موجود و `fresh` است، ورودی‌ها (`.psd`/صدا) را دوباره تحلیل نکن؛ `render_sepanj.py` خودش می‌گوید `STATE: output already fresh; use --force to re-render`.
- پروتکل حافظه: [shared/docs/project_state_protocol.md](../../../shared/docs/project_state_protocol.md) · خطاهای CLI: [shared/docs/soundcraft_cli_notes.md](../../../shared/docs/soundcraft_cli_notes.md)
- دو خطای پیاپی در یک دستور ⇒ توقف و گزارش به کاربر.
