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

## Routing & State

| نوع کار | چه چیزی بخوان |
|---|---|
| معماری رندر، پلیر اینستاگرام، زوم و افکت نور | [`reels/voice_type_1/SKILL.md`](../../../reels/voice_type_1/SKILL.md) (فقط همین یک فایل) |
| آماده‌سازی کلیپ، حفاظت فایل خام، خطای ابزار | [`reels/voice_type_1/README.md`](../../../reels/voice_type_1/README.md) + [`reels/voice_type_1/docs/WORKFLOW_ARCHITECTURE.md`](../../../reels/voice_type_1/docs/WORKFLOW_ARCHITECTURE.md) فقط در صورت نیاز |
| دروازهٔ یک‌بارهٔ کالرگریدینگ (پیش از رندر نهایی) | [`shared/docs/color_grading_policy.md`](../../../shared/docs/color_grading_policy.md) · `color_grading_gate.py status` ← در صورت تأیید کاربر [`packages/color-grading/SKILL.md`](../../../packages/color-grading/SKILL.md) (مسیر سبک display-referred) |

- اگر `docs/state/<clip>/state.json` موجود و `fresh` است، ورودی‌ها (پوستر/صدا) را دوباره تحلیل نکن (این ماژول فعلاً state نمی‌نویسد؛ قاعده برای آینده است).
- پروتکل حافظه: [`shared/docs/project_state_protocol.md`](../../../shared/docs/project_state_protocol.md) · خطاهای تأییدشدهٔ CLI: [`shared/docs/soundcraft_cli_notes.md`](../../../shared/docs/soundcraft_cli_notes.md)
- دو خطای پیاپی در یک دستور ⇒ توقف و گزارش به کاربر.
