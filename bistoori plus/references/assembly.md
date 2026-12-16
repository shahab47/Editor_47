# مونتاژ اپیزود بیستوری پلاس — ترتیب ۹ slot، `episode.json` و Playbook

> **چه زمانی بخوان:** ساخت یا بازسازی ترتیب یک اپیزود، پر کردن `episode.json`، یا اجرای `build_plan.py`.
> **چه زمانی نخوان:** ادیت موزیک یک آهنگ (→ [music.md](music.md))، تمیزکاری ویس مهمان (→ [guests.md](guests.md))، یا شروع چت روی اپیزود موجود (→ [state.md](state.md)).

## ترتیب ثابت هر اپیزود (Slots)

1. **`titraj`** — تیتراژ: چند تکهٔ برگزیدهٔ صحبت مهمانان (پوشهٔ `titraj/`، به‌ترتیب نام فایل).
2. **`greeting`** — سلام دکتر سیامک شایان‌امین + معرفی شمارهٔ پادکست.
3. **`music_khali`** — `MusicKhali Bistoori.mp3` (ثابت، در [assets/](../assets/)).
4. **`intro`** — مقدمهٔ دکتر شایان‌امین.
5. **`opening_music`** — موزیک شروع پادکست.
6. **`guest_i`** ← **`song_i`** برای i = 1..N (مهمان‌ها و پس از هر کدام آهنگش).
7. **`outro_variable`** (متغیر: «این پادکست شمارهٔ … بیستوری بود که در … ماه … منتشر شد») ← **`outro_fixed`** (تشکرها، فایل ثابت) با **`outro_music`** زیر هر دو.

> اگر آخرین مهمان آهنگ نداشت، `song_N` در `episode.json` را `null` بگذار؛ هر آهنگ کسری در گزارش `build_plan.py` به کاربر اعلام می‌شود.

## نام‌گذاری فایل‌های هر اپیزود (`Podcast/<episode>/`)

`titraj/` · `greeting.*` · `MusicKhali Bistoori.mp3` (یا از `assets/`) · `intro.*` · `opening_music.*` · `mihman/<guest>.m4a` · `ahang/آهنگ <guest>.mp3` (تطبیق خودکار با نام مهمان) · `outro_variable.*` · `outro_fixed.*` · `outro_music.*`. نام‌های دلخواه دیگر را در `episode.json` مشخص کن.

## Playbook فاز ۰..۶

```powershell
$PY="python"; $SC="bistoori plus/scripts"; $EP="bistoori plus/Podcast/<Episode Name>"; $SCR="$EP/scratch"
& $PY "$SC/env_config.py"                                   # فاز ۰ (فقط سیستم جدید)
& $PY "$SC/build_plan.py" --episode "$EP" --init            # فاز ۱: episode.json اولیه (بازنویسی نمی‌کند)
# episode.json را کامل کن (شمارهٔ اپیزود، ماه/سال، ترتیب مهمان‌ها)
& $PY "$SC/build_plan.py" --episode "$EP"                   # فاز ۱: تایم‌لاین + لیست کسری‌ها
& $PY "$SC/scan_fillers.py" --guest-file "<guest.m4a>" --scratch "$SCR"   # فاز ۲ برای هر ویس
& $PY "$SC/music_analyzer.py" ...                           # فاز ۳: کادانس هر آهنگ
# فاز ۴: مونتاژ غیرمخرب در SoundCraft + ترازسازی  |  فاز ۵: شنیدن مرزها و اوترو  |  فاز ۶: خروجی Bounce و لاگ
```

- **لیست فوری کسری‌ها:** بلافاصله پس از `build_plan.py` فایل‌های نیامده (سلام، مقدمه، موزیک شروع، آهنگ‌ها، اوترو…) را به کاربر اعلام کن؛ به دنبال لینک دانلود نگرد.
- خروجی `build_plan.py` در `scratch/timeline.json` و بعد از فاز ۱ در `docs/state/<episode>/state.json` ثبت می‌شود؛ جزئیات: [state.md](state.md).

## ابزارهای `scripts/` (کپی مستقل از سپنج؛ پایتون خالص)

| ابزار | وظیفه در بیستوری پلاس |
|---|---|
| `env_config.py` | کشف خودکار `soundcraft-cli`/`ffmpeg` (فاز ۰) |
| `raw_guard.py` | قفل Read-Only + `SHA-256` فایل‌های خام + `safe_remove` |
| `build_plan.py` | **جدید:** بررسی فایل‌ها، `episode.json`، تایم‌لاین ۹-slotی (`scratch/timeline.json`) و گزارش کسری‌ها |
| `scan_fillers.py` + `filler_profiles.json` | فیلر/تپق/نفس/سکوت مهمان‌ها و دکتر (`--guest-file`) |
| `music_analyzer.py` | ورود خواننده و کادانس پایان برای آهنگ‌ها |
| `prepare_asset.py` | تبدیل/نرمالایز فقط برای کدک ناسازگار |
| `project_diff.py`, `sync_dsp.py` | وابستگی‌های داخلی ابزارهای بالا (همگام‌سازی ادیت دستی / DSP) |

> مرحلهٔ مونتاژ خودکار در DAW (`assemble_episode.py` با `soundcraft-cli`) در **اپیزود اول** ساخته و اینجا مستند می‌شود؛ تا آن زمان مونتاژ از روی `timeline.json` انجام می‌شود.
