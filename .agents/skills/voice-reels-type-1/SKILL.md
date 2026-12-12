---
name: voice-reels-type-1
description: >-
  Generate "Reels for Voices Type 1" (1080x1920 9:16 vertical Instagram poster/audio videos with 10% zoom, ethereal lighting, and Instagram player UI without audio visualizer) in Editor_47/reels/voice_type_1.
---

# Reels for Voices — Type 1 (`reels/voice_type_1/`)

Read and follow the complete standalone module documentation:
- [reels/voice_type_1/SKILL.md](../../../reels/voice_type_1/SKILL.md)
- [reels/voice_type_1/README.md](../../../reels/voice_type_1/README.md)
- [reels/voice_type_1/docs/WORKFLOW_ARCHITECTURE.md](../../../reels/voice_type_1/docs/WORKFLOW_ARCHITECTURE.md)

## Quick Playbook
1. Verify/auto-install tools:
   ```powershell
   python reels/voice_type_1/scripts/env_config.py --bootstrap
   ```
2. Prepare clip assets & protect raw inputs (`--username`, `--no-effects`, `--no-face-box` supported):
   ```powershell
   python reels/voice_type_1/scripts/prepare_reel.py --dir "<CLIP_DIR>"
   ```
3. Preview & render final MP4:
   ```powershell
   python reels/voice_type_1/scripts/render_reel.py --preview-only
   python reels/voice_type_1/scripts/render_reel.py
   ```
