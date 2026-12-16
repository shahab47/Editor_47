# طراحی: حافظهٔ پروژه + مسیریابی اسکیل‌ها (Podcast Projects)

- **تاریخ:** 2026-12-16
- **وضعیت:** پیش‌نویس — در انتظار تأیید انسان
- **دامنه:** `sepanj/podcast/`، `bistoori plus/`، `sepanj/video/` (پادکست تصویری)
- **خارج از دامنه:** تغییر هستهٔ OpenCode، بازنویسی فایل‌های خام، موتور کامل برای ریلزها در این پاس

---

## ۱. صورت مسئله

در کار جابه‌جایی آهنگ سپنج ۶، با وجود اینکه ساختار پروژه قبلاً توسط همین دستیار ساخته/بررسی شده بود، بخش زیادی از زمان صرف بازکشف ساختار، تحلیل مجدد و آزمون‌وخطای CLI شد. شواهد:

- `scratch/ai_baseline.json` وجود دارد، اما در `scratch/` (ایگنور) است و با هر پاس بازنویسی می‌شود.
- `scratch/human_state.json` برای `Music` و `Guests` فقط تعداد کلیپ و فهرست سورس می‌دهد؛ جابه‌جایی/تریم/گین/فید کلیپ‌به‌کلیپ ثبت نمی‌شود.
- شیفت سراسری تایم‌لاین (حدود `-77.307s` در سپنج ۶) در `human_shift_locks` دیده نشد، چون diff فقط شیفت تک‌لاین را تشخیص می‌دهد.
- `sepanj/podcast/SKILL.md` و `bistoori plus/SKILL.md` به‌عنوان skill در `.agents/skills/` entrypoint ندارند؛ بنابراین از طریق `skill` tool قابل انتخاب نیستند و هر بار باید کل فایل بزرگ خوانده شود.
- `music_analyzer.py` داخلی و سریع است (دو اجرا در کار اخیر: `11.4s` و `14.7s`)، اما کش ندارد و نتیجهٔ تصمیم در state ذخیره نمی‌شود.
- رفتارهای تأییدشدهٔ SoundCraft CLI (مثل destructive بودن `edit.insert_silence` و خطای decode برخی MP3های 48kHz) در هیچ سند قابل خواندن برای دستیار ثبت نشده بود.

**نتیجه:** مشکل اصلی «کمبود تحلیل» نیست؛ «نبود حافظهٔ وضعیت ماشین‌خوان و نبود مسیر کوتاه برای بارگذاری دانش» است.

---

## ۲. اهداف و غیراهداف

### اهداف

1. در شروع هر کار، ابتدا مشخص شود به کدام skill و کدام بخش از دانش نیاز است؛ نه خواندن همهٔ اسکیل‌ها.
2. اگر پروژه از آخرین state تغییر نکرده باشد، ساختار از state خوانده شود و تحلیل مجدد انجام نشود.
3. اگر انسان تغییر داده باشد، تغییرات به‌صورت ماشین‌خوان و قابل‌فهم ثبت شوند؛ از جمله:
   - جابه‌جایی/تریم/گین/فید کلیپ‌های `Music` و `Guests`
   - شیفت سراسری تایم‌لاین
   - تغییر سورس‌ها و تنظیمات میکسر
4. نتیجهٔ تحلیل‌های سنگین (مثل `music_analyzer`) با کلید هش فایل کش شود و دوباره اجرا نشود.
5. رفتارهای تأییدشده و خطاهای تکرارشوندهٔ SoundCraft CLI در یک playbook ثبت شوند تا آزمون‌وخطا تکرار نشود.
6. ساده‌ترین مسیر برای کارهای کوچک حفظ شود: state و routing نباید خودشان باعث کندی شوند.

### غیراهداف

- تغییر کد یا رفتار هستهٔ OpenCode.
- ذخیرهٔ فایل صوتی/تصویری خام در گیت.
- اعمال خودکار ادیت بر اساس state؛ state فقط مرجع خواندن است.
- ساخت موتور کامل برای `atiye/reels` و `reels/voice_type_1` در این پاس (فقط قانون مشترک).
- جایگزینی `project_diff.py` یا pipeline فعلی؛ state لایهٔ حافظه روی همان‌هاست.

---

## ۳. معماری پیشنهادی

### لایهٔ ۱ — مسیریابی اسکیل و disclosure تدریجی

#### ۳.۱. قاعدهٔ سراسری در `AGENTS.md`

یک بخش کوتاه «مسیریابی اسکیل» اضافه می‌شود:

1. کار را در یک خط دسته‌بندی کن.
2. فقط entrypoint مربوط به همان دسته را load کن.
3. entrypoint مشخص می‌کند برای این نوع کار کدام فایل(های) `references/` خوانده شود.
4. هرگز همهٔ `references/` یا همهٔ skillها را یک‌جا نخوان.
5. فقط در «راه‌اندازی اولیه/بازبینی کامل» خواندن کل مرجع مجاز است.

جدول مسیریابی (نمونه):

| کار | entrypoint |
|---|---|
| ادیت صوتی سپنج | `.agents/skills/sepanj-podcast-editor/SKILL.md` |
| مونتاژ بیستوری پلاس | `.agents/skills/bistoori-plus-podcast-editor/SKILL.md` |
| سپنج تصویری | `.agents/skills/sepanj-video-editor/SKILL.md` |
| زیرنویس ریلز آتیه | `.agents/skills/atiye-reels/SKILL.md` |
| ریلز صوت‌محور | `.agents/skills/voice-reels-type-1/SKILL.md` |

#### ۳.۲. افزودن entrypointهای گم‌شدهٔ پادکست

- `.agents/skills/sepanj-podcast-editor/SKILL.md` (جدید)
- `.agents/skills/bistoori-plus-podcast-editor/SKILL.md` (جدید)

هر entrypoint باید کم‌حجم باشد (هدف: کمتر از ~۱۰۰ خط) و شامل:

- قوانین هستهٔ غیرقابل‌مذاکره (حفاظت خام، ساختار ۵ لاین، state-first)
- جدول «نوع کار → فقط این reference را بخوان»
- دستورهای کوتاه شروع (state check، diff، verify)
- ارجاع به `references/` برای جزئیات

#### ۳.۳. شکستن SKILL.mdهای بزرگ

برای هر پروژهٔ پادکست، `SKILL.md` به «هسته + router» تبدیل می‌شود و جزئیات به `references/` منتقل می‌شوند:

**سپنج صوتی:**
```
sepanj/podcast/
  SKILL.md                     # هسته + router
  references/
    workflow.md                # فاز ۰..۸
    music.md                   # F3، analyzer، جای‌گذاری
    guests-fillers.md          # مهمان، فیلر، splice
    sync-verify.md             # ۵ لاین، drift، GCC-PHAT
    state.md                   # state، human diff، reuse
    troubleshooting.md         # SoundCraft CLI playbook
```

**بیستوری پلاس:**
```
bistoori plus/
  SKILL.md
  references/
    assembly.md                # ترتیب ۹ slot و مونتاژ
    state.md
    troubleshooting.md
```

**سپنج تصویری:**
```
sepanj/video/
  SKILL.md
  references/
    workflow.md                # prepare/render
    state.md                   # input/output hash و reuse
    troubleshooting.md
```

قواعد:

- متن از `SKILL.md` **منتقل** می‌شود، کپی نمی‌شود.
- `README.md` و `docs/ROADMAP_TAXONOMY.md` به مسیرهای جدید اشاره می‌کنند.
- هر فایل reference در ابتدا مشخص می‌کند «برای چه نوع کاری است» و «چه چیزهایی را نخوان».
- entrypointهای فعلی `atiye-reels`، `sepanj-video-editor`، `voice-reels-type-1` هم بازبینی می‌شوند تا همان الگو را رعایت کنند.

---

### لایهٔ ۲ — موتور state

#### ۳.۴. ماژول مشترک `shared/scripts/project_state.py`

مسئولیت‌های عمومی (بدون منطق پروژه‌ای):

- `fingerprint(paths)` → `sha256` پایدار از فایل پروژه/ورودی‌ها
- `load_state(path)` / `save_state(path, data)` → نوشتن atomic و UTF-8
- `check_state(state_path, project_paths)` → `fresh | changed | missing`
- `render_markdown(state)` → تولید `STATE.md`
- `record_ai_change(...)` / `record_human_change(...)` → به‌روزرسانی خلاصه و timestamp
- اعتبارسنجی schema

#### ۳.۵. محل state

```
<module>/docs/state/<episode>/
  state.json          # ماشین‌خوان، کوچک، گیت‌ردیابی‌شده
  STATE.md            # خلاصهٔ خوانا برای انسان
  analysis/           # کش JSON تحلیل‌ها (بدون فایل صوتی)
```

برای سه پروژهٔ پادکست. فایل‌های صوتی پیش‌نمایش همچنان فقط در `scratch/` می‌مانند.

#### ۳.۶. schema پیشنهادی `state.json`

```json
{
  "schema_version": 1,
  "skill": "sepanj-podcast",
  "episode": "sepanj6",
  "project": {
    "path": ".../sepanj 6.scraft",
    "sha256": "...",
    "size": 2271466,
    "mtime": "2026-12-16T06:07:41"
  },
  "structure": {
    "tracks": [
      {"name": "ghanad 6", "clip_count": 469, "kind": "audio"},
      {"name": "Music", "clip_count": 12, "kind": "audio"}
    ],
    "sources": [
      {"id": 8410, "name": "آهنگ های بهاره خامنه پور", "path": "Audio Files/...", "frames": 0, "sample_rate": 44100}
    ],
    "music_slots": [
      {"clip_id": 8413, "name": "...", "start_s": 3701.525, "end_s": 3815.3, "source_id": 8410, "offset": 4758369, "length": 5017444, "gain_db": -10.56, "fade_in_s": 0.4, "fade_out_s": 3.5}
    ],
    "guest_segments": [
      {"source": "bahareh_khamenehpour_clean_01.wav", "start_s": 3695.304, "end_s": 3701.525, "clip_count": 1}
    ],
    "timeline_duration_s": 8485.92
  },
  "last_ai_change": {
    "time": "...",
    "tool": "apply_edits.py v3.3",
    "stage": "phase19_move_homayoun_barge",
    "summary": "..."
  },
  "last_human_change": {
    "time": "...",
    "diff_file": ".../human_state.json",
    "summary": {
      "global_shift_s": -77.307,
      "music_changes": 3,
      "guest_changes": 0,
      "mixer_locks": ["Master 1"]
    }
  },
  "pending_review": false,
  "analysis_cache": {
    "<sha256>": "analysis/barge_khazan.json"
  },
  "notes": []
}
```

#### ۳.۷. اتصال به `project_diff.py`

در هر دو نسخهٔ سپنج و بیستوری پلاس:

- `snapshot`: علاوه بر `ai_baseline.json`، state پایدار را می‌نویسد.
- `diff`: خروجی `human_state.json` را غنی می‌کند و state را با `last_human_change` به‌روزرسانی می‌کند.
- `save_baseline`: بعد از هر پاس ماشین، `last_ai_change` را ثبت می‌کند.

افزودنی‌های `human_state`:

- `human_insert_changes`:
  - برای هر کلیپ `Music/Guests`: `added | removed | moved | trimmed | gain_changed | fade_changed`
  - قبل/بعد: `start`, `length`, `offset`, `source`, `gain_db`, `fade_in`, `fade_out`
- `human_global_shift`:
  - تشخیص شیفت سراسری با تطبیق کلیپ‌های پایدار (source + offset + length)
  - `shift_samples`, `shift_s`, `affected_from_s`, `affected_to_s`
- `human_source_changes`: سورس‌های اضافه/حذف‌شده
- خلاصهٔ کوچک برای `STATE.md`

#### ۳.۸. اتصال به سپنج تصویری

- `prepare_sepanj.py`: state را با هش `.psd` و فایل صوتی، config، تعداد فریم visualizer و مسیر خروجی می‌نویسد.
- `render_sepanj.py`: بعد از رندر، هش/حجم/مدت خروجی را ثبت می‌کند.
- در اجرای بعدی:
  - اگر هش ورودی‌ها یکی بود و `visualizer_data.json` موجود بود، `--skip-fft` به‌صورت پیش‌فرض پیشنهاد/استفاده شود.
  - اگر خروجی نهایی موجود و هش آن مطابق state بود، رندر دوباره پیشنهاد نشود.

#### ۳.۹. بیستوری پلاس

- `build_plan.py`: state اولیه از `episode.json` + `timeline.json` + سورس‌ها.
- `apply_edits.py`: پس از مونتاژ، state را به‌روزرسانی کند.
- `project_diff.py`: مثل سپنج، human diff را ثبت کند.

---

### لایهٔ ۳ — کش تحلیل و playbook خطا

#### ۳.۱۰. `music_analyzer.py`

- افزودن `--cache-dir` (پیش‌فرض: `docs/state/<episode>/analysis`) و `--force`.
- کلید کش: `sha256(audio) + vocal_start + min_dur + max_dur`.
- در cache hit: چاپ یک خلاصهٔ یک‌خطی و بازگشت سریع.
- ذخیرهٔ `recommendation.json` کوچک شامل:
  - `trim_start_s`, `trim_dur_s`, `gain_db`, `cadence_score`, `source_sha256`
- قاعده در skill: تحلیل هر فایل جدید فقط یک بار؛ اجرای دوباره فقط با `--force` یا تغییر پارامتر.

#### ۳.۱۱. `shared/docs/soundcraft_cli_notes.md`

ثبت رفتارهای تأییدشده:

- `edit.insert_silence` برای ripple مناسب نیست و محتوای قبلی را overwrite می‌کند.
- برای MP3های 48kHz/بزرگ که `file.import_audio` خطای `cannot allocate decoded audio` می‌دهد:
  1. `soundcraft-cli convert --bit-depth 32f --rate 44100 --no-dither`
  2. import فایل WAV تبدیل‌شده
  3. فقط در صورت شکست، JSON injection به‌عنوان fallback
- قبل از command ناشناخته: `soundcraft-cli commands` / `describe <command>`
- `edit.mode slip` قبل از عملیات جابه‌جایی
- فید `exponential` نگاشت مستقیم به `Exponential` دارد.
- حداکثر یک کپی scratch و یک تست برای هر command ناشناخته.

#### ۳.۱۲. قاعدهٔ توقف و timebox

در `AGENTS.md` و entrypointهای پادکست:

- خطای اول: یک retry هدفمند، سپس fallback مستند.
- خطای دوم پیاپی: توقف و پرسش از کاربر؛ نه ادامهٔ آزمون‌وخطا.
- جست‌وجوی باینری/مهندسی معکوس فایل اجرایی ممنوع.
- کار ساده: یک بکاپ، یک اسکریپت اعمال، یک پاس verify؛ بیش از یک شبیه‌سازی کامل لازم نیست.
- اگر کار از حدود ۱۰ دقیقه گذشت و هنوز به اعمال نرسیده، وضعیت را گزارش کن و مسیر را عوض کن.

---

## ۴. فازهای اجرا

### فاز ۱ — Routing و شکستن اسکیل‌ها (بدون تغییر رفتار پروژه)

- افزودن قاعدهٔ مسیریابی به `AGENTS.md`
- ساخت دو entrypoint گم‌شدهٔ پادکست
- شکستن `sepanj/podcast/SKILL.md`، `bistoori plus/SKILL.md`، `sepanj/video/SKILL.md` به هسته + `references/`
- به‌روزرسانی `README.md`ها و `ROADMAP_TAXONOMY.md`
- تست: همهٔ لینک‌ها معتبر، entrypointها کم‌حجم، هیچ محتوایی گم نشده

### فاز ۲ — State engine + سپنج صوتی

- `shared/scripts/project_state.py`
- اتصال `project_diff.py` سپنج
- تولید state برای `sepanj6`
- تست: state با پروژهٔ فعلی مطابق است؛ تغییر ساختگی → `changed`؛ diff تغییرات Music/Guests و شیفت سراسری را نشان می‌دهد

### فاز ۳ — بیستوری پلاس + سپنج تصویری

- اتصال state به `build_plan.py`/`apply_edits.py` بیستوری
- همسان‌سازی `project_diff.py` بیستوری با سپنج
- اتصال `prepare_sepanj.py`/`render_sepanj.py`
- تولید state نمونه برای اپیزودهای موجود

### فاز ۴ — کش تحلیل و playbook

- کش `music_analyzer.py`
- `soundcraft_cli_notes.md`
- قواعد توقف/timebox در entrypointها
- (اختیاری) action جدید `music_moves` در `apply_edits.py` برای جابه‌جایی+جایگزینی در یک پاس

### فاز ۵ — مستندسازی و تست نهایی

- به‌روزرسانی `README.md`، `ROADMAP_TAXONOMY.md`، لاگ‌ها
- تست dry-run روی کپی‌ها؛ بدون تغییر فایل خام
- گزارش زمان و مسیرهای load شده برای نمونهٔ واقعی

---

## ۵. معیارهای پذیرش

1. برای یک کار سادهٔ سپنج، دستیار فقط entrypoint + حداکثر یک reference را می‌خواند.
2. اگر `.scraft` تغییر نکرده باشد، `state check` می‌گوید `fresh` و هیچ تحلیل ساختاری دوباره انجام نمی‌شود.
3. اگر انسان کلیپ موزیک را جابه‌جا کند، `human_state` قبل/بعد و شیفت را دقیق نشان می‌دهد.
4. `music_analyzer` برای فایل تکراری در کمتر از ۱ ثانیه از کش پاسخ می‌دهد.
5. خطای import مشابه دیگر ۷ بار تکرار نمی‌شود؛ playbook مسیر جایگزین را می‌دهد.
6. هیچ فایل خامی تغییر نمی‌کند؛ state فقط متادیتاست.
7. کارهای ساده سریع‌تر می‌شوند؛ state و routing خودشان یک مرحلهٔ اجباری سنگین نیستند.

---

## ۶. ریسک‌ها و کاهش آن‌ها

| ریسک | کاهش |
|---|---|
| شکستن اسکیل بزرگ در حین انتقال | انتقال متن به reference + تست لینک‌ها + مقایسهٔ پوشش |
| اضافه‌شدن مرحلهٔ سنگین state به هر کار | state فقط در شروع (check) و بعد از تغییر (update)؛ خواندن ساختار کامل ممنوع |
| بزرگ‌شدن state.json | فقط خلاصه + music/guest clips؛ host clips کامل در state نیست |
| اختلاف دو نسخهٔ `project_diff.py` | تست parity و همان patch در هر دو |
| state قدیمی و گمراه‌کننده | fingerprint اجباری؛ `fresh/changed/missing`؛ state قدیمی هرگز بدون diff استفاده نمی‌شود |
| دوباره‌کاری با تغییر فرمت | schema_version و مهاجرت ساده |

---

## ۷. تصمیم‌های پیش‌فرض (قابل تغییر)

- state در `docs/state/<episode>/` و گیت‌ردیابی‌شده.
- state کامل host clips را ذخیره نمی‌کند؛ فقط خلاصه و بازه‌های کلیدی.
- `Music/Guests` به‌صورت کلیپ‌به‌کلیپ ثبت می‌شوند.
- تحلیل JSON در `docs/state/<episode>/analysis/` گیت می‌شود؛ پیش‌نمایش‌های صوتی در `scratch/`.
- `atiye/reels` و `reels/voice_type_1` فعلاً فقط قانون routing را می‌گیرند، نه state adapter.
- هیچ تغییری در OpenCode core انجام نمی‌شود.

---

## ۸. تأیید مورد نیاز

اگر این طراحی تأیید شود، فاز ۱ (routing + شکستن اسکیل‌ها) شروع می‌شود؛ سپس state engine و بقیهٔ فازها به‌ترتیب، هر فاز با تست و گزارش کوتاه.
