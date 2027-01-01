# پروتکل دوقلوی دیجیتال صوتی و همگام‌سازی زنده با SoundCraft (`shared/docs/json_twin_protocol.md`)

> **دامنهٔ اجرا (الزامی برای تمام پروژه‌های صوتی و پادکستی Editor_47):** بیستوری، بیستوری پلاس، سپنج و تمام پروژه‌های آینده.
> **هدف کلان:** کاهش **۷۰ تا ۹۰ درصدی مصرف توکن صوتی/تصویری**، حذف کامل چرخهٔ تکراری «رندر ← گوش‌دادن ← حدس ← رندر دوباره»، و حفظ همگام‌سازی ۱۰۰٪ بین ادیت‌های دستی کاربر در **SoundCraft** و درک مدل هوش مصنوعی.

---

## ۱. اصل «هر فایل فقط یک‌بار گوش داده شود» (`media_twin.py`)

هر فایل صوتی خام (گفتار یا موسیقی) یک **دوقلوی JSON پایدار** مبتنی بر `SHA-256` در `<episode>/scratch/media_profiles/<stem>_<sha8>.json` (با فهرست مرکزی `media_index.json`) دارد:

1. **فاز A — اسکن DSP صفر-توکن (`~0.25s` برای هر فایل):**
   ```powershell
   python shared/scripts/media_twin.py scan-dir --episode "<ep_dir>" --dir "<ep_dir>/mihman" --kind speech
   python shared/scripts/media_twin.py scan-dir --episode "<ep_dir>" --dir "<ep_dir>/ahang"  --kind music
   python shared/scripts/media_twin.py status   --episode "<ep_dir>"
   ```
   - ثبت خودکار `sha256`، مدت، نرخ نمونه‌برداری، کانال‌ها، `LUFS`/`RMS`/`True Peak`، استراتژی مونو (`speech_mono_audit`) یا گین‌های مستقل و زیرصدا (`music_bed_level`)، سکوت ابتدا/انتها، جزایر گفتار (`vad_segments`) و دره‌های سکوت (`long_silences`).
2. **فاز B — یک‌بار شنیدن یا ورود `.srt` (`annotate` / `import-srt`):**
   - اگر `.srt` موجود باشد: `python shared/scripts/media_twin.py import-srt --episode "<ep>" --file "<audio>" --srt "<file.srt>"` (۰ توکن!).
   - اگر صوت یک‌بار توسط مدل شنیده شد، بلافاصله تمام یافته‌ها (`speaker`، `gender`، `summary`، `suggested_song`، `transcript_segments`، `titraj_candidates`، `verified_cuts`) با `media_twin.py annotate` در JSON همان فایل ذخیره می‌شود و `titraj_candidates` به‌صورت خودکار با `snap_cut.py` روی دره‌های سکوت قفل می‌شوند.
3. **قانون مطلق پس از ثبت:** هرگاه `media_twin.py status` وضعیت یک فایل را **`SKIP_LISTEN`** (`listened: true` و تطابق `sha256`) اعلام کرد، **گوش‌دادن مجدد به فایل خام ممنوع است**؛ مدل تمام تحلیل‌ها (تیتراژ، تپق، نام آهنگ، خلاصه، زمان‌بندی) را صرفاً از روی همین JSON سبک می‌خواند.

---

## ۲. دوقلوی زندهٔ تایم‌لاین SoundCraft و همگام‌سازی انسان↔هوش مصنوعی (`scraft_twin.py`)

برای اینکه مدل پس از ده‌ها کات و جابه‌جایی **هیچ فایلی را گم نکند** و **تمام ادیت‌های دستی شما در SoundCraft را دقیق بفهمد**، فایل سبک `<episode>/scratch/project_twin.json` در `~0.05s` (۰ توکن) ساخته و همگام نگه داشته می‌شود:

```powershell
# همگام‌سازی پس از هر ذخیرهٔ دستی کاربر در SoundCraft (ثبت خودکار actor="human"):
python shared/scripts/scraft_twin.py sync --scraft "<prj.scraft>"

# نمای فشردهٔ وضعیت فعلی پروژه، تکه‌تکه‌شدن فایل‌ها و پریست‌ها برای مدل:
python shared/scripts/scraft_twin.py brief --scraft "<prj.scraft>"

# پیدا کردن جای دقیق یک ثانیه از فایل خام روی تایم‌لاین زنده (یا تشخیص اینکه بریده شده!):
python shared/scripts/scraft_twin.py where --scraft "<prj.scraft>" --file "<stem>" --raw-s 57.5
```

### چه چیزهایی در `project_twin.json` همیشه آپدیت می‌ماند؟
- **`sources_map` (نقشهٔ تکه‌تکه‌شدن فایل‌ها):** برای هر فایل خام نشان می‌دهد الان چند قطعه (`fragments`) دارد، هر قطعه از کدام بازهٔ `raw [start..end]` به کدام بازهٔ `live [start..end]` رفته، چه گین و فیدی دارد، و دقیقاً کدام بازه‌ها (`internal_cuts`) حذف شده‌اند — همراه با متن تقریبی آن لحظه از `media_twin`!
- **`last_diff` و `change_log` (دفتر تغییرات انسان و ماشین):**
  - هر بار شما در SoundCraft دستی کات می‌زنید، کلیپی را تریم یا جابه‌جا می‌کنید، گین/فید را عوض می‌کنید یا تنظیمات `FabFilter Pro-MB` را تغییر می‌دهید و Save می‌کنید، `scraft_twin.py sync` دقیقاً با برچسب **`actor: "human"`** ثبت می‌کند کاربر کجا چه تغییری داده است (`cut_added`, `clip_trimmed`, `clip_gain_changed`, `clip_fade_changed`, `clip_moved`, `track_mixer_changed` + `changed_live_points_s`).
  - هر بار ابزارهای ماشین (`scraft_ops.py`، `assemble_episode.py`) تغییری اعمال می‌کنند، ابتدا `sync --actor human` می‌زنند تا کار دستی شما ثبت شود و سپس تغییر خود را با **`actor: "ai"`** ثبت می‌کنند.

---

## ۳. ابزارهای شتاب‌دهندهٔ صفر-توکن در `shared/scripts/`

| ابزار | کاربرد | صرفه‌جویی |
|---|---|---|
| [`snap_cut.py`](../scripts/snap_cut.py) | تشخیص بریدگی هجا (`EDGE_CLIP_DETECTED`) و اسنپ خودکار لبهٔ برش به درهٔ سکوت واقعی (`20ms RMS`) | حذف ~۸۰٪ برش‌وگوش‌دادن تکراری |
| [`smart_bounce.py`](../scripts/smart_bounce.py) | بانس پنجره‌ای فقط `±8s` حول نقاط تغییرکرده (`--from-last-diff` یا `--points`) به یک فایل کوتاه `audit_reel.mp3` | ~۱۵ برابر سریع‌تر از بانس کامل ۸۰ دقیقه‌ای |
| [`scraft_ops.py`](../scripts/scraft_ops.py) | جراحی بدون آسیب روی `.scraft`: `reorder-units`، `apply-preset`، `audit-lufs`، `inspect` با حفظ ۱۰۰٪ ادیت‌های دستی | حذف اسکریپت‌های یک‌بارمصرف و ریسک بازنویسی |
| [`music_bed_level.py`](../scripts/music_bed_level.py) | محاسبهٔ دقیق `clip.gain` برای موسیقی مستقل (`-17.5`) و زیرصدا (`sparse -32` / `standard -34` / `dense -37`) + چک استریو | ۰ توکن و `< 0.2s` به‌جای رندر-حدس-رندر |
| [`scan_fillers.py`](../scripts/scan_fillers.py) (`--batch-dir`) | اسکن یک‌جای کل پوشهٔ مهمان‌ها + ساخت **یک فایل صوتی واحد** `all_guests_review.mp3` | ~۷۰٪ کمتر فراخوانی صوتی |
| [`contact_sheet.py`](../scripts/contact_sheet.py) | ترکیب فریم‌های تست ویدیو در **یک تصویر شبکهٔ برچسب‌دار** (`verify_contact_sheet.jpg`) | ~۷۵٪ کمتر توکن تصویری |
| [`fabfilter_promb_titraj_sc.json`](../assets/presets/fabfilter_promb_titraj_sc.json) | پریست ذخیرهٔ `FabFilter Pro-MB` (`896B` state) با تزریق خودکار روی `Titraj Music` در اپیزودهای جدید | ۰ ثانیه تنظیم دستی در SoundCraft |

> **همگام‌سازی آینده با SoundCraft 47 (اختیاری):** قالب `project_twin.json` دقیقاً با ساختار JSON داخلی `.scraft` در SoundCraft 47 سازگار است؛ در صورت تمایل در آینده می‌توان با یک پچ سبک (`020_post_save_twin_hook`) کاری کرد که خود SoundCraft پس از هر `Ctrl+S` به‌صورت پس‌زمینه دستور `scraft_twin.py sync` را اجرا کند تا دوقلوی JSON حتی قبل از باز کردن چت همیشه زنده باشد.
