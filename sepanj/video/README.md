# Sepanj Video Editor (`Editor_47 / sepanj / video`)

> **ریپازیتوری مادر:** [`https://github.com/shahab47/Editor_47.git`](https://github.com/shahab47/Editor_47.git) — مسیر این ماژول: `sepanj/video/` (بخش تصویری/ویدیویی پروژهٔ سپنج؛ برای آشنایی با فولدربندی کل مخزن به [README ریشه](../../README.md) مراجعه کنید).

یک پکیج کامل، یک‌پارچه و پورتابل (قابل استفاده توسط **هر هوش مصنوعی** مثل Antigravity، Claude Code، Codex، Cursor یا Gemini CLI روی **هر کامپیوتر جدید**) برای تبدیل فایل فتوشاپ لایه‌باز (`.psd`) و صدای نهایی پادکست‌های **سپنج** به ویدیوی استاندارد **«سپنج تصویری / سپنج یوتیوبی»** با خروجی یکسان و بدون خطا.

<p align="center">
  <img src="docs/preview_sepanj_video.jpg" width="720" alt="Sepanj Video Template Preview" />
</p>

---

## ۱. نقشهٔ تک‌مرجعی فایل‌ها (Single Source of Truth)

| فایل / پوشه | نقش دقیق |
|---|---|
| `README.md` *(همین فایل)* | راهنمای راه‌اندازی روی سیستم جدید (Node.js، FFmpeg، Python، مرورگر Remotion و نصب پلاگین) |
| `SKILL.md` | **مرجع واحد عملیاتی («سپنج تصویری»)** — قوانین طلایی، حفاظت فایل خام و فاز ۰ تا ۵ |
| `docs/WORKFLOW_ARCHITECTURE.md` | **سند معماری و مشخصات ثابت بصری** (`1080p`، `1 Mbps`، `30fps`، اکولایزر میز، بنرهای ۵ دقیقه‌ای، چانک ۲۵k) |
| `docs/logs/` | **لاگ تجربیات و درس‌آموخته‌های اپیزودها** (`ep1_to_ep4_history_log.md`، `ep5_log.md`...) — ردیابی‌شده در گیت |
| `assets/` | **فایل‌های عمومی و ثابت همهٔ اپیزودها** (`dashed_stroke_only.png`، `red_circle_logo.png`، `bistoori_podcast.png` و `remotion-plugin/`) روی گیت‌هاب تا ظاهر هیچ دو اپیزودی متمایز نشود |
| `studio/` | **پروژهٔ عمومی واحد Remotion** (`SepanjVideo.tsx`، تنظیمات گرادیان/انیمیشن/تایمر و `package-lock.json`) ذخیره روی گیت‌هاب |
| `scripts/` | اسکریپت‌های پورتابل (`env_config.py`، `raw_guard.py`، `prepare_sepanj.py`، `render_sepanj.py`، `make_cover.py` برای کاور یوتیوب از PSD) |
| `references/` | **دانش تدریجی:** `troubleshooting.md` (خطاهای تأییدشده و قاعدهٔ توقف) — فقط وقتی خطا دیدی بخوان |
| `docs/state/<episode>/` | **حافظهٔ پایدار پروژه:** `state.json` (هش ورودی‌های `.psd`/صدا + خروجی رندرشده) و `STATE.md` — پروتکل: [shared/docs/project_state_protocol.md](../../shared/docs/project_state_protocol.md) |
| `episodes/` *(ایگنور در گیت ❌)* | **محل فایل‌های خام و خروجی هر اپیزود** (مثلاً `episodes/sepanj 5/` یا هر مسیر `*_local/`) — فایل‌های میانی فقط در `scratch/` ساخته می‌شوند |

---

## ۲. راهنمای راه‌اندازی روی کامپیوتر جدید (یک‌دستوری و خودکار)

پس از کلون کردن `Editor_47` روی هر سیستم جدید (ویندوز، مک یا لینوکس)، مطمئن شوید **Python 3.9+** و **Node.js 20+** نصب هستند و سپس دستور زیر را اجرا کنید:

```powershell
# ۱. تست سلامت ابزارها
python sepanj/video/scripts/env_config.py

# ۲. نصب خودکار تمام موارد کمبود (پکیج‌های پایتون، FFmpeg، npm install، مرورگر Remotion و پلاگین Remotion):
python sepanj/video/scripts/env_config.py --bootstrap
```

خروجی `EXIT=0` و `"ok": true` به معنای آماده بودن ۱۰۰٪ سیستم است!

---

## ۳. شروع تولید یک اپیزود جدید (مثلاً سپنج ۵)

1. فایل‌های خام (`*.psd` و فایل صوتی مستر `*.mp3`/`*.wav`) را در `sepanj/video/episodes/sepanj 5/` (یا هر پوشهٔ دلخواه محلی) بگذارید.
2. فایل [SKILL.md](SKILL.md) را کامل بخوانید.
3. به ترتیب اجرا کنید:
   - `python sepanj/video/scripts/prepare_sepanj.py --dir "<episode_dir>"` (قفل حفاظتی فایل خام + استخراج هوشمند PSD و FFT در `scratch/`)
   - `python sepanj/video/scripts/render_sepanj.py --preview-only` (رندر `frame_test_150.png` و تایید بصری)
   - `python sepanj/video/scripts/render_sepanj.py` (رندر چانکی ۲۵,۰۰۰ فریمی `1 Mbps` + ادغام با صدای مستر + اسکرین‌شات‌های کنترل کیفیت)
