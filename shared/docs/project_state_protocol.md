# پروتکل «حافظهٔ پروژه» — `state.json` و `STATE.md`

> **وضعیت:** ✅ پیاده‌سازی‌شده (2026-12-16)
> **موتور مشترک:** [`shared/scripts/project_state.py`](../scripts/project_state.py)
> **مصرف‌کنندگان:** `sepanj/podcast/`، `bistoori plus/`، `sepanj/video/`
> **مربوط:** [AGENTS.md](../../AGENTS.md) بخش ۳ · طرح معماری: [docs/superpowers/specs/2026-12-16-project-memory-and-skill-routing-design.md](../../docs/superpowers/specs/2026-12-16-project-memory-and-skill-routing-design.md)

---

## ۱. مسئله‌ای که حل می‌کند

هر بار که یک چت جدید روی یک اپیزود شروع می‌شود، ساختار پروژه (لاین‌ها، تعداد کلیپ‌ها، جای موزیک‌ها، بازهٔ مهمان‌ها) از نو کشف می‌شد؛ حتی وقتی خودِ دستیار در چت قبلی همان ساختار را ساخته بود. این کار در عمل بزرگ‌ترین اتلاف زمان و توکن بود.

قاعدهٔ جدید: **ساختار یک بار ثبت می‌شود؛ تا وقتی فایل پروژه بیت‌به‌بیت تغییر نکرده، دوباره تحلیل نمی‌شود.**

---

## ۲. محل فایل‌ها (گیت‌ردیابی‌شده)

```
<module>/docs/state/<episode>/
  state.json      # ماشین‌خوان — هش پروژه + خلاصهٔ ساختار + تاریخ تغییرها
  STATE.md        # خوانا برای انسان — از state.json تولید می‌شود
  analysis/       # کش JSON تحلیل‌های سنگین (مثلاً music_analyzer)
```

نمونه: `sepanj/podcast/docs/state/sepanj6/state.json`

این مسیرها **در گیت ذخیره می‌شوند** (برخلاف `episodes/`، `*_local/`، `Backups/` و `scratch/`) تا روی هر سیستم و هر چت جدید در دسترس باشند.

> **چرا `docs/state` و نه `scratch`؟** چون `scratch/` ایگنور است و با پاک‌سازی از بین می‌رود؛ حافظهٔ پروژه باید پایدار باشد.

---

## ۳. قرارداد سه‌حالته (تنها چیزی که دستیار باید حفظ کند)

```powershell
python shared/scripts/project_state.py --check --module "<module_dir>" --episode "<episode>" --project "<project_file>"
```

خط اول خروجی: `STATUS: missing|fresh|changed`

| وضعیت | معنی | اقدام مجاز |
|---|---|---|
| `missing` | state نیست، خراب است، یا `schema_version` نامطابق دارد | **یک‌بار** snapshot کامل مجاز است |
| `fresh` | هش فایل پروژه با state یکی است | ساختار را از `state.json` بخوان و **هیچ تحلیل ساختاری مجددی نکن** |
| `changed` | فایل پروژه تغییر کرده | فقط `project_diff.py diff` بزن، تغییر انسان را ثبت کن، بعد ادامه بده |

**قاعدهٔ آهنین:** هرگز state با وضعیت `changed` را بدون اجرای `diff` مبنای تصمیم نگیر.

---

## ۴. Schema نسخهٔ ۱

```json
{
  "schema_version": 1,
  "skill": "sepanj-podcast",
  "episode": "sepanj6",
  "generated_at": "2026-12-16T06:20:11",
  "project": {
    "path": "D:/Editor_47-main/sepanj/podcast/episodes/sepanj6/sepanj 6.scraft",
    "sha256": "…",
    "size": 2271466,
    "mtime": "2026-12-16T06:07:41"
  },
  "structure": {
    "tracks": [
      {"name": "ghanad 6", "kind": "audio", "clip_count": 469},
      {"name": "Music", "kind": "audio", "clip_count": 12}
    ],
    "music_slots": [
      {"clip_id": 8413, "name": "Homayoun", "start_s": 3701.525, "end_s": 3815.3,
       "source_base": "Homayoun Shajarian.wav", "gain_db": -10.56,
       "fade_in_s": 0.4, "fade_out_s": 3.5}
    ],
    "timeline_duration_s": 8485.92
  },
  "last_ai_change": {
    "time": "2026-12-16T06:07:41",
    "stage": "phase19_move_homayoun_barge",
    "tool": "apply_edits.py v3.3",
    "summary": "…",
    "sha256_before": "…",
    "sha256_after": "…"
  },
  "last_human_change": {
    "time": "2026-12-15T20:10:02",
    "diff_file": "…/sepanj 6.scraft",
    "sha256": "…",
    "summary": {"global_human_cuts_count": 0, "shift_s": -77.307}
  },
  "pending_review": false,
  "analysis_cache": {},
  "notes": []
}
```

قواعد ثابت:

- `schema_version` تنها نسخهٔ معتبر `1` است؛ هر چیز دیگری در `load_state` معادل «فایل خراب» و در نتیجه `missing` است.
- نوشتن همیشه atomic است (`.tmp` + `os.replace`) تا قطع برق/کرش، فایل نیمه‌نوشته باقی نگذارد.
- همهٔ متن‌ها UTF-8 و همهٔ زمان‌ها ISO-8601 بدون منطقهٔ زمانی (زمان محلی سیستم).

---

## ۵. چه چیزی در state می‌رود و چه چیزی نمی‌رود

| داخل `state.json` ✅ | خارج از state ❌ |
|---|---|
| هش و اندازه و `mtime` فایل پروژه | هیچ فایل صوتی/تصویری |
| نام و تعداد کلیپ هر لاین | متن کامل ترنسکریپت |
| `Music`/`Guests` به‌صورت **سطح-کلیپ** (start/length/offset/gain/fade/source) | تمام کلیپ‌های لاین گویندگان (فقط خلاصه) |
| خلاصهٔ تغییر انسان (شیفت سراسری، برش‌ها، قفل میکسر) | نمونه‌های صوتی پیش‌نمایش (فقط در `scratch/`) |
| کش تحلیل به‌صورت فایل JSON جدا در `analysis/` (کلید = هش فایل صوتی + پارامترها) | خود فایل تحلیل با حجم بزرگ |

هدف: `state.json` زیر چند صد کیلوبایت بماند تا خواندنش ارزان باشد.

> کلید `analysis_cache` در schema فعلاً **رزرو** است و هیچ اسکریپتی آن را پر نمی‌کند؛ کش تحلیل‌ها فایل‌به‌فایل داخل `analysis/` نوشته می‌شود. برای استفاده از کش `music_analyzer.py`:
> ```powershell
> python sepanj/podcast/scripts/music_analyzer.py --songs "<song.mp3>" --cache-dir "sepanj/podcast/docs/state/<episode>/analysis"
> ```

---

## ۶. مالکیت: چه کسی state را می‌نویسد

| ماژول | نویسندهٔ state | trigger |
|---|---|---|
| `sepanj/podcast/` | `project_diff.save_baseline()` (از `ep_init`، `apply_edits`، `strip_bleed`، `level_project`) + `project_diff.py snapshot` | هر پاس ماشین |
| `sepanj/podcast/` | `project_diff.py diff` | پس از ادیت دستی انسان |
| `bistoori plus/` | `build_plan.py` + `project_diff.py snapshot/diff` | ساخت تایم‌لاین و هر پاس |
| `sepanj/video/` | `prepare_sepanj.py` (ورودی‌ها) + `render_sepanj.py` (خروجی) | آماده‌سازی و رندر |

هیچ اسکریپتی اجازهٔ نوشتن در state ماژول دیگر را ندارد.

---

## ۷. تولید `STATE.md`

```powershell
python shared/scripts/project_state.py --markdown --module "<module_dir>" --episode "<episode>"
```

`STATE.md` هرگز دستی ویرایش نمی‌شود؛ منبع حقیقت `state.json` است و مارک‌داون فقط نمای انسانی آن.

---

## ۸. رفتار در خطا (مهم)

- **state خراب/ناقص:** `load_state` مقدار `None` می‌دهد → `missing`. هیچ exception ای به بیرون درز نمی‌کند.
- **فایل پروژه حذف/جابه‌جا شده:** `changed` با `current_sha256: None` → پیش از هر کاری مسیر پروژه را با کاربر تایید کن.
- **`shared/` در دسترس نیست** (کپی مستقل یک ماژول): اسکریپت‌های ماژول باید فقط یک هشدار چاپ کنند و pipeline اصلی را متوقف نکنند.
- **state قدیمی‌تر از schema:** `missing`؛ مهاجرت خودکار وجود ندارد و نباید حدس زده شود.
