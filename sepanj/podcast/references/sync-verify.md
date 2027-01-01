# سینک ۵ لاین، حذف نشتی و راستی‌آزمایی (`B1..B4`, `D1`)

> **چه زمانی بخوان:** بعد از هر تغییر `.scraft`، برای حذف نشتی شکل‌موجی، یا وقتی `verify_episode.py` خطا می‌دهد.
> **چه زمانی نخوان:** برای درج موزیک (→ [music.md](music.md)) یا برش فیلر (→ [guests-fillers.md](guests-fillers.md)).

## قفل سینک ۰ سمپل + تست فاز ۳-میکروفونی

هر برش یا درج ریپل باید همزمان روی تمام ۵ لاین اعمال شود. پس از هر تغییر `.scraft` اجرای `verify_episode.py` الزامی است:

- `CLIP SYNC: OK` با `drift_errs=0` و `insert_overlaps=0`
- `WAVE SYNC GCC-PHAT ALL PAIRS: OK <= 4.0ms`
- یک بار `--phase-audit` منطقه‌ای با چک `Triangle Closure`، دریفت کلاک و فاز `180°`
- `SPEECH MONO & L/R BALANCE: OK` (بازرسی خودکار همهٔ لاین‌های گفتار در `.scraft` از طریق `shared/scripts/speech_mono_audit.py` برای جلوگیری از پخش استریوی یک‌طرفه یا حذف کانال راست روی لاین مونو)

## جایگاه دقیق Strip-Bleed شکل‌موجی (`D1` — `strip_bleed.py v4.2`)

حتماً **بعد از اتمام برش‌های ریپل (`apply_edits.py`)** و **بلافاصله قبل از `level_project.py`** اجرا شود تا بدون شیفت، مستقل از گین میکروفون‌ها (تست‌شده تا `18 dB` اختلاف گین) و با **پدینگ تطبیقی لبه** (`0.06s/0.08s` در مجاورت گویندهٔ فعال، `0.25s/0.40s` در سکوت) نشتی و Comb-Filtering را کاملاً حذف کند.

## دستور راستی‌آزمایی نهایی

```powershell
& $PY "$SC\verify_episode.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --phase-audit
& $PY "$SC\sync_timecodes.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --raw-tx "<raw_tx.json>" --out-json "<live.json>" --out-srt "<live.srt>"
```

## تفسیر خطاها

| خروجی | معنی | اقدام |
|---|---|---|
| `drift_errs` > 0 | جابه‌جایی تصادفی یک کلیپ | جابه‌جایی را برگردان یا اگر عمدی است در `human_state` قفل کن |
| `insert_overlaps` > 0 | هم‌پوشانی کلیپ روی یک لاین | فقط اورلپ داخل دم فیدآوت موزیک (`music_fade_segues`) مجاز است |
| `WAVE SYNC` > `4.0ms` | سینک شکل‌موجی شکسته | قبل از هر کار دیگری سینک را برگردان |
| `--phase-audit` ناموفق | قطبیت/دریفت | فاز `180°` XLR یا `ppm` دریفت کلاک را بررسی کن |

> اگر `init_report.json` یا استم‌های `8kHz` موجود نیستند، `--phase-audit` کامل در دسترس نیست؛ این را صریح به کاربر اعلام کن و به‌جای آن `verify_episode.py` بدون `--phase-audit` اجرا کن. هرگز نتیجهٔ ناقص را «تایید کامل» اعلام نکن.
