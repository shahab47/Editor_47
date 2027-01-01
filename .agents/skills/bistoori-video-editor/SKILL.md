---
name: bistoori-video-editor
description: >-
  Router for Bistoori Video (بیستوری تصویری) multi-camera podcast editing in DaVinci Resolve Studio
  (via davinci-resolve-mcp v11.18.13), Premiere Pro, or FilmCraft 47: video-first workflow (audio derived
  after video), fixed 5-slot running order, MANDATORY Linked Video+Audio live Multicam in every NLE whenever
  >=2 cameras exist (fcproj_to_resolve_multicam.py), semantic active-speaker cutting, dead-air/filler/false-start
  tightening with motivated jump-cut hiding (ASL 6-12s, >=8s same-speaker cooldown), mandatory cross-camera
  eye-line alignment (16:9 32-33.3% & 9:16 35-40% safe zones) & broadcast scope-verified multi-camera color
  matching (RGB Parade, Waveform IRE, Vectorscope 123° I-Line, False Color, Resolve Color Groups), podcast-grade
  strip-bleed & -16 LUFS mono audio polish, 3-tier ASR policy (TinyASR -> Active AI Model -> Whisper),
  strict single-line cut-resilient Persian subtitles, and mandatory 480p H.264 8-bit proxies & 16GB-RAM tuning.
---

# Bistoori Video Editor — Skill Router

مرجع واحد و کامل تمام قوانین، ساختار ۵ اسلاتی، **قانون همگانی مولتی‌کمرای زنده با لینک قفل‌شدهٔ صدا و تصویر (`Linked Video+Audio Multicam`) در تمام نرم‌افزارها (DaVinci Resolve / Premiere Pro / FilmCraft)**، کارگردانی هدفمند (`Semantic Active-Speaker`، فشرده‌سازی سکوت مرده و فیلر با پنهان‌کردن جامپ‌کات، نرخ کات `ASL 6–12s` و کول‌داون `≥ 8s`)، راهنمای اتصال MCP به DaVinci Resolve (`davinci-resolve-mcp v11.18.13`)، قاب‌بندی استاندارد تلویزیونی، پروکسی سبک `480p H.264 8-bit`، سیاست سراسری ۳-سطحی ASR (`TinyASR → Active AI Model → Whisper`) و زیرنویس تک‌خطی مطلق در پوشهٔ اصلی ماژول نگهداری می‌شود:

- **قوانین و دستورالعمل اجرایی تک‌پاس بدون دوباره‌کاری (Router — v3.0):** [`bistoori/video/SKILL.md`](../../../bistoori/video/SKILL.md)
- **دارایی‌های برندینگ رسمی (گیت `< 15 MB` + قالب AE و کتابخانهٔ موسیقی تیزر `assets_local/music/`):** [`bistoori/video/assets/README.md`](../../../bistoori/video/assets/README.md) · واترمارک `128×128`: [`bistoori/video/assets/logo/bistoori_watermark_1080p.png`](../../../bistoori/video/assets/logo/bistoori_watermark_1080p.png) · تایتل تیزر: [`bistoori/video/assets/logo/bistoori_typo.psd`](../../../bistoori/video/assets/logo/bistoori_typo.psd)
- **اسکریپت‌های تولید تیزر، تیتراژ و صدای غیرمخرب:** [`build_teaser_title.py`](../../../bistoori/video/scripts/build_teaser_title.py) · [`build_teaser_music.py`](../../../bistoori/video/scripts/build_teaser_music.py) · [`build_episode_titraj.py`](../../../bistoori/video/scripts/build_episode_titraj.py) · [`polish_resolve_audio.py`](../../../bistoori/video/scripts/polish_resolve_audio.py)
- **رودمپ کامل تک‌پاس (`Phase 0..7`) و دسته‌بندی `A..G`:** [`bistoori/video/docs/ROADMAP_TAXONOMY.md`](../../../bistoori/video/docs/ROADMAP_TAXONOMY.md)
- **مبدل مولتی‌کمرای زنده به DaVinci Resolve (FCPXML 1.9):** [`bistoori/video/scripts/fcproj_to_resolve_multicam.py`](../../../bistoori/video/scripts/fcproj_to_resolve_multicam.py)
- **ابزار ساخت/اتصال پروکسی ۴۸۰p و بهینه‌سازی رم:** [`bistoori/video/scripts/build_proxies.py`](../../../bistoori/video/scripts/build_proxies.py)
- **ابزار قاب‌بندی استاندارد مولتی‌کمرا:** [`bistoori/video/scripts/reframe_multicam.py`](../../../bistoori/video/scripts/reframe_multicam.py)
- **ابزار ادغام ترنسکرایب بومی هوش مصنوعی (تک‌خطی):** [`bistoori/video/scripts/assemble_native_subs.py`](../../../bistoori/video/scripts/assemble_native_subs.py)
- **دوقلوی دیجیتال FilmCraft و نگاشت زیرنویس مقاوم به کات:** [`shared/scripts/fcproj_twin.py`](../../../shared/scripts/fcproj_twin.py)
- **دروازهٔ یک‌بارهٔ کالرگریدینگ (Opt-In — پیش از فاز ۴):** [`shared/docs/color_grading_policy.md`](../../../shared/docs/color_grading_policy.md) · ارکستراتور: [`packages/color-grading/SKILL.md`](../../../packages/color-grading/SKILL.md) · ابزار: `python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"`
- **لاگ اپیزودها:** [`bistoori/video/docs/logs/`](../../../bistoori/video/docs/logs/)

پیش از هر کار روی اپیزود تصویری بیستوری، ابتدا `bistoori/video/SKILL.md` را بخوان و وضعیت پروژهٔ زنده (`scratch/project_state.json`) را بررسی کن.
