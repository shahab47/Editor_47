# بخش عمومی و مشترک مخزن (`shared/`)

این پوشه محل نگهداری **ابزارها، قوانین پایه، اسکریپت‌های پورتابل و دارایی‌های عمومی** است که در چند پروژه و تمپلیت مختلف (مانند `atiye/reels/` و پروژه‌های آینده) به‌صورت مشترک استفاده می‌شوند تا تمپلیت‌های مخزن از هم واگرا نشوند و کد تکراری ساخته نشود.

---

## مرز دقیق میان `shared/` و `<project>/<medium>/assets/`

| نوع فایل | مسیر صحیح | مثال |
|---|---|---|
| ابزارهای مشترک بین چند پروژه (حفاظت فایل خام، کشف ابزارهای سیستم، اعتبارسنج `.srt`، ابزارهای مشترک رندر/FFmpeg) | `shared/scripts/` | `raw_guard.py`، `env_config.py`، `srt_validator.py` |
| فونت‌ها، استانداردها یا المان‌های عمومی قابل استفاده در همهٔ پروژه‌ها (`< 15 MB`) | `shared/assets/` | فونت استاندارد `Vazirmatn` و… در آینده |
| مستندات عمومی یا الگوهای مشترک ساختاری | `shared/` | همین فایل و راهنماهای مشترک |
| لوگو، آواتار، پس‌زمینه، جینگل یا تنظیمات اختصاصی **یک برند/پروژه خاص** (`< 15 MB`) | `<project>/<medium>/assets/` | مثلاً لوگوی اختصاصی `atiye/reels/assets/` در فاز ۲ |
| فایل‌های خام اپیزود/ریلز و خروجی‌های کاری | `<project>/<medium>/episodes/` یا `*_local/` *(ایگنور در گیت ❌)* | فایل‌های صوتی/ویدیویی خام و `.srt`های کاری هر کلیپ |

---

## ابزارهای موجود در `shared/scripts/`

1. **`env_config.py`**: کشف خودکار و بدون مسیر ثابتِ `python`، `ffmpeg`، `ffprobe` (و به‌صورت اختیاری `soundcraft-cli`) در ویندوز، مک و لینوکس:
   ```powershell
   python shared/scripts/env_config.py --require ffmpeg,ffprobe
   ```
2. **`raw_guard.py`**: سیستم حفاظت ۴-دروازه‌ای از فایل‌های خام (قفل Read-Only سیستم‌عامل، اثرانگشت `SHA-256`، `safe_remove` محدود به `scratch/`، و `assert_not_raw_output`):
   ```powershell
   python shared/scripts/raw_guard.py selftest
   ```
3. **`srt_validator.py`**: اعتبارسنج استاندارد فایل‌های `.srt` فارسی (تک‌خطی بودن، پیوستگی و صعودی بودن تایم‌کد، تطابق با طول فایل صوتی/ویدیویی، چک مرزبندی جامپ‌کات‌ها با `--section-srt`، هشدارهای رسم‌الخط فارسی و محاسبهٔ امن مسیر خروجی در کنار فایل مبدا):
   ```powershell
   python shared/scripts/srt_validator.py --selftest
   ```
4. **`project_state.py`**: حافظهٔ پایدار و ماشین‌خوان وضعیت پروژه (هش فایل پروژه + خلاصهٔ ساختار) و پاسخ به «آیا پروژه از آخرین ثبت ماشین تغییر کرده؟» در چند میلی‌ثانیه — `missing` / `fresh` / `changed`. جزئیات: [docs/project_state_protocol.md](docs/project_state_protocol.md)
   ```powershell
   python shared/scripts/project_state.py --selftest
   python shared/scripts/project_state.py --check --module "sepanj/podcast" --episode sepanj6 --project "<project.scraft>"
   ```

---

## طرح‌ها و اسناد پایه

- **[docs/project_state_protocol.md](docs/project_state_protocol.md)** — ✅ **پیاده‌سازی‌شده.** پروتکل `docs/state/<episode>/state.json` + `STATE.md`، قرارداد سه‌حالتهٔ `missing`/`fresh`/`changed` و قاعدهٔ «اول state، بعد تحلیل».
- **[docs/soundcraft_cli_notes.md](docs/soundcraft_cli_notes.md)** — ✅ **پیاده‌سازی‌شده.** رفتارهای تأییدشده و خطاهای تکرارشوندهٔ SoundCraft CLI + قاعدهٔ توقف پس از دو خطا.
- **[docs/edit_learning_loop.md](docs/edit_learning_loop.md)** — 📝 طرح و قانون «چرخهٔ یادگیری از اختلاف ادیت انسان و ماشین» (`A4.3`) برای سپنج و بیستوری پلاس (**پیاده‌سازی‌نشده**؛ مستقل از حافظهٔ پروژه). موتور مشترک آیندهٔ آن `shared/scripts/edit_learning.py` خواهد بود؛ در حال حاضر فقط طرح و قانون ثبت شده و اسکریپت/پوشهٔ داده‌ای ساخته نشده است.
