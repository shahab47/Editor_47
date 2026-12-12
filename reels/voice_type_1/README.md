# Reels for Voices — Type 1 (`Editor_47 / reels / voice_type_1`)

> **ریپازیتوری مادر:** [`https://github.com/shahab47/Editor_47.git`](https://github.com/shahab47/Editor_47.git) — مسیر این ماژول مستقل: `reels/voice_type_1/`.

قالب پورتابل، مستقل و آمادهٔ اجرا برای تولید ریلزهای اینستاگرامی صوت‌محور روی پوستر گرافیکی در ابعاد عمودی `1080 × 1920 @ 30fps` با **Remotion + FFmpeg**.

<p align="center">
  <img src="docs/preview_type_1.jpg" width="320" alt="Reels for Voices Type 1 Preview" />
</p>

---

## ۱. ساختار این ماژول (مستقل و خودبسنده)

| فایل / پوشه | نقش دقیق |
|---|---|
| `README.md` *(همین فایل)* | راهنمای راه‌اندازی خودکار روی سیستم جدید و استفادهٔ سریع |
| `SKILL.md` | **مرجع واحد عملیاتی (`voice-reels-type-1`)** — مشخصات بصری، حفاظت فایل خام و فازهای اجرا |
| `docs/WORKFLOW_ARCHITECTURE.md` | مستندات دقیق لایه‌بندی `9:16`، افکت‌های نوری، منطق زوم ۱۰٪ و پلیر |
| `docs/logs/` | لاگ تجربیات و نکات طراحی (`reel_01_dr_bahare_log.md`...) |
| `assets/` | آواتار پیش‌فرض (`default_avatar.png` — ردیابی‌شده در گیت!) |
| `studio/` | پروژهٔ عمومی Remotion (`VoiceReelType1.tsx`، `package-lock.json` و تنظیمات ثابت) روی گیت‌هاب |
| `scripts/` | اسکریپت‌های مستقل (`env_config.py`، `raw_guard.py`، `prepare_reel.py`، `render_reel.py`) |
| `episodes/` *(ایگنور در گیت ❌)* | محل فایل‌های خام (پوستر + صدا) و ویدیوی خروجی هر کلیپ (یا مسیر `*_local/`) |

---

## ۲. راه‌اندازی خودکار روی کامپیوتر جدید

```powershell
# ۱. تست سلامت ابزارها
python reels/voice_type_1/scripts/env_config.py

# ۲. نصب خودکار موارد کمبود (Pillow، FFmpeg، npm install، Remotion Chromium و پلاگین Remotion):
python reels/voice_type_1/scripts/env_config.py --bootstrap
```

---

## ۳. تولید یک ریلز جدید

1. پوستر (`.jpg`/`.png`) و فایل صوتی (`.mp3`/`.wav`/`.m4a`) را در پوشه‌ای مانند `reels/voice_type_1/episodes/clip_01/` (یا پوشه دلخواه) قرار دهید. در صورت داشتن آواتار اختصاصی، آن را با نام `avatar.png` کنار فایل‌ها بگذارید.
2. دستورات زیر را اجرا کنید:
   ```powershell
   python reels/voice_type_1/scripts/prepare_reel.py --dir "<clip_dir>"
   python reels/voice_type_1/scripts/render_reel.py --preview-only
   python reels/voice_type_1/scripts/render_reel.py
   ```
