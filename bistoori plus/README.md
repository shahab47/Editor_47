# Bistoori Plus (`Editor_47 / bistoori plus`)

پادکست صوتی **بیستوری پلاس**: هر قسمت شامل چند مهمان سولو است و ترتیب ثابت دارد (تیتراژ چندپرده‌ای با هارمونی روایی ← سلام ← موزیک خالی بیستوری با شروع فوری ← مقدمه ← موزیک شروع الزامی ← مهمان/آهنگ با چیدمان یکی‌درمیان خانم/آقا … ← اوترو). قوانین کامل (شامل ایمنی ادیت هم‌زمان کاربر): [SKILL.md](SKILL.md).

| مسیر | نقش | گیت |
|---|---|---|
| `SKILL.md` | **Router** قوانین غیرقابل‌مذاکره + جدول مسیریابی + Quick start (حدود ۷۰ خط) | ✅ |
| `references/` | **دانش تدریجی (Progressive Disclosure):** `assembly.md` (۹ slot + `episode.json` + Playbook)، `music.md` (آهنگ/کادانس/اوترو)، `guests.md` (فیلر/تپق/`pad`/تراز)، `state.md` (حافظهٔ پروژه + `A4.3`)، `troubleshooting.md` (خطاهای CLI) — برای هر کار فقط یک فایل | ✅ |
| `docs/state/<episode>/` | **حافظهٔ پایدار پروژه:** `state.json` (هش `.scraft`/`timeline.json` + `structure.timeline`) و `STATE.md` — پروتکل: [shared/docs/project_state_protocol.md](../shared/docs/project_state_protocol.md) | ✅ |
| `assets/` | فایل‌های ثابت < 15MB (`MusicKhali Bistoori.mp3`؛ فایل اوترو ثابت «تشکرها» هم اینجا بگذارید) | ✅ |
| `scripts/` | ابزارهای پورتابل (پایتون خالص، بدون `pip`) | ✅ |
| `docs/logs/` | لاگ هر اپیزود | ✅ |
| `Podcast/<episode>/` | فایل‌های خام هر اپیزود (`mihman/`، `ahang/`، …) | ❌ ایگنور |

## شروع روی سیستم جدید
```powershell
python "bistoori plus/scripts/env_config.py"
python "bistoori plus/scripts/build_plan.py" --episode "bistoori plus/Podcast/<Episode>" --init
python "bistoori plus/scripts/build_plan.py" --episode "bistoori plus/Podcast/<Episode>"
python "bistoori plus/scripts/assemble_episode.py" --episode "bistoori plus/Podcast/<Episode>" --plan "bistoori plus/Podcast/<Episode>/scratch/edit_plan.json"
python shared/scripts/speech_mono_audit.py --scraft "bistoori plus/Podcast/<Episode>/<Episode>.scraft"
```
پیش‌نیاز: SoundCraft v0.21+، FFmpeg، Python 3.9+ (مثل [سپنج](../sepanj/podcast/README.md)).

> **یادداشت نام‌گذاری:** نام پوشهٔ `bistoori plus` را کاربر تعیین کرده (دارای فاصله)؛ فایل‌های خام موجود جابه‌جا نشدند.

> **طرح و قانون ثبت‌شده (پیاده‌سازی‌نشده):** «چرخهٔ یادگیری از اختلاف ادیت انسان و ماشین» (`A4.3`) طبق [طرح مشترک](../shared/docs/edit_learning_loop.md) — موتور مشترک آیندهٔ `shared/scripts/edit_learning.py`؛ دفتر ثبت ساختاری هر اپیزود در `docs/learning/<episode>/` (فعلاً ساخته نشده) و قانون آن در [SKILL.md](SKILL.md) بند ۱۱ ثبت شده است.
