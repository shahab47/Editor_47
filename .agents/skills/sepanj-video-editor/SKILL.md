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
