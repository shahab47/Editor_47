# دستورالعمل اجرایی سپنج ۷ به بعد (Turnkey Playbook)

> **چه زمانی بخوان:** اجرای کامل یک اپیزود جدید از صفر تا صد.
> **چه زمانی نخوان:** کار روی یک اپیزود موجود (مثلاً جابه‌جایی یک آهنگ یا یک برش) — فقط reference همان کار.

فرض کن `$PY = "python"`، `$SC = "sepanj/podcast/scripts"`، `$PRJ = "sepanj/podcast/episodes/sepanj 7/sepanj 7.scraft"` (پوشهٔ ایگنور در گیت!) و `$SCR = "sepanj/podcast/episodes/sepanj 7/scratch"`:

> **قبل از فاز ۰:** `python shared/scripts/project_state.py --check --module "sepanj/podcast" --episode "<episode>" --project "$PRJ"` — اگر `fresh` بود، ساختار را از `state.json` بخوان و مراحل ساختاری را دوباره اجرا نکن. جزئیات: [state.md](state.md).

### فاز ۰: تست سلامت سیستم (فقط بار اول روی سیستم جدید)
```powershell
& $PY "$SC\env_config.py"
```

### فاز ۱: راه‌اندازی کامل اپیزود + رفع دریفت خام + پارت‌های `16kbps` (`~19s`)
```powershell
& $PY "$SC\ep_init.py" --scraft "$PRJ" --scratch "$SCR" --apply-raw-drift
```
- `$SCR\greeting_000_090.mp3` را با `read_file` بشنو و سلام را تمیز + اینترو را غیرمخرب روی `Music` قرار بده.

### فاز ۲: ترنسکرایب ۳-سطحی (`TinyASR → Active AI Model → Whisper`) + لیست فوری کسری‌ها
- مطابق [`shared/docs/asr_policy.md`](../../../shared/docs/asr_policy.md)، ترنسکرایب بخش‌های گفتاری (`seg_*.mp3` و ویس مهمان‌ها) با ابزار واحد `python shared/scripts/asr_transcribe.py transcribe "<audio>" --lang fa --out-json "<out.json>"` اجرا می‌شود:
  1. **اولویت ۱ — `TinyASR`:** پیش‌فرض سریع و آفلاین با تایم‌استمپ کلمه‌ای.
  2. **اولویت ۲ — مدل هوش مصنوعی فعال (`Active AI Model`):** اگر `TinyASR` نتوانست یا نیاز به ثبت عینی `[تپق: ...]` روی بخش‌های حساس بود، با `read_file` مستقیم.
  3. **اولویت ۳ — `Whisper` (محلی):** پشتیبان نهایی در صورت ناتوانی سطح ۱ و ۲ (`--ai-unavailable`).
- نتیجه در `transcripts\*_transcript.json` ذخیره و لیست کسری‌های آهنگ/مهمان فوری به کاربر اعلام شود.

### فاز ۳: اسکن فیلرها (`P1..P5`) + تپق‌ها (`P6`) برای گویندگان و مهمان‌ها
```powershell
# گویندگان استودیو:
& $PY "$SC\scan_fillers.py" --init-report "$SCR\init_report.json" --scratch "$SCR" --raw-tx "<raw_tx.json>" --top-n 100
# هر ویس مهمان (دقیقاً مثل گویندگان!):
& $PY "$SC\scan_fillers.py" --guest-file "<guest.m4a>" --scratch "$SCR"
```
- فایل‌های `filler_v2_batch_*.mp3`، `stutter_p6_batch_*.mp3` و `guest_*_batch_*.mp3` را با `read_file` تایید کن و کل برش‌ها، `guest_cuts`، `guest_splices` و درج‌های موزیک/مهمان را در یک `plan.json` واحد جمع کن.

### فاز ۴: اعمال یکجای غیرمخرب کل برش‌ها، مهمان‌ها و موزیک‌ها (قفل ۵ لاین)
```powershell
& $PY "$SC\apply_edits.py" --scraft "$PRJ" --plan "$SCR\plan.json" --scratch "$SCR" --init-report "$SCR\init_report.json"
& $PY "$SC\verify_episode.py" --scraft "$PRJ" --init-report "$SCR\init_report.json"
```

### فاز ۵: حذف نشتی شکل‌موجی بدون شیفت (`~12s` آنالیز + اعمال)
```powershell
& $PY "$SC\strip_bleed.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --scratch "$SCR" --apply
```

### فاز ۶: ترازسازی غیرمخرب گویندگان + محافظت `Guests`/`Music`/`Master` (`~18s`)
```powershell
& $PY "$SC\level_project.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --scratch "$SCR"
```

### فاز ۷: راستی‌آزمایی نهایی (۰ سمپل + شکل موج + فاز ۳-میکروفونی) + آپدیت تایم‌کد (`0.10s`)
```powershell
& $PY "$SC\verify_episode.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --phase-audit
& $PY "$SC\sync_timecodes.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --raw-tx "<raw_tx.json>" --out-json "<live.json>" --out-srt "<live.srt>"
```

### فاز ۸ (اختیاری — پس از هر دور ادیت دستی انسان در SoundCraft): همگام‌سازی بدون تکرار (`~0.15s` | `0` توکن)
```powershell
& $PY "$SC\project_diff.py" diff --scraft "$PRJ" --init-report "$SCR\init_report.json" --scratch "$SCR" --raw-tx "<raw_tx.json>" --out-json "<live.json>" --out-srt "<live.srt>"
```
- فایل `$SCR\human_state.json` ساخته و زیرنویس زنده آپدیت می‌شود؛ سپس هر اسکریپتی (`scan_fillers`/`apply_edits`/`strip_bleed`/`level_project`/`verify_episode`) فقط روی کارهای باقی‌مانده عمل می‌کند و ادیت‌های دستی و میکسر/پلاگین‌های انسان را دست‌نخورده نگه می‌دارد!
- جزئیات کامل تفکیک ادیت انسان: [state.md](state.md)
