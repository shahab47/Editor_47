---
name: bistoori-podcast-editor
description: >-
  Non-destructive multitrack editing workflow for main "Bistoori" (بیستوری) 2-line interview podcast episodes:
  fixed sequence (host intro #1, MusicWithVocal, host intro #2, teaser/titraj, synced 2-line interview with
  3 Sepanj-style topic-break music inserts, goodbye, host intro #3 episode number, Bistoori intro, and closing
  remarks under MusicAromBistori bed).
---

# اسکیل پادکست «بیستوری» — v1.0 (تک‌مرجعی / الهام‌گرفته از سپنج و بیستوری پلاس)

> **قانون دائمی تولید (Video-First → Audio-Derived):** نسخهٔ صوتی هر اپیزود بیستوری **همیشه پس از تدوین نسخهٔ تصویری** (در [`bistoori/video/`](video/SKILL.md) با **FilmCraft 47**) از روی تایم‌لاین تدوین‌شده استخراج و تکمیل می‌شود (سپس در نسخهٔ صوتی، ۳ موسیقی میانی و مقدمه/اوترو صوتی اضافه می‌گردند) — **مگر اینکه یک اپیزود نسخهٔ تصویری نداشته باشد**.
> این ماژول ساختار **ترکیبی** دارد: بخش مصاحبهٔ دو‌لاینه از قوانین **سپنج** (سینک دقیق، ادیت غیرمخرب، ۳ وقفهٔ موسیقی روی مرز تغییر بحث، تراز صدا و حذف نشتی در صورت نیاز) پیروی می‌کند و بخش مقدمه/تیتراژ/اوترو از قوانین **بیستوری پلاس** (چیدمان ترتیبی ثابت، کلیپ‌های مستقل غیرمخرب و زیرصدای اوترو).

## قوانین هستهٔ غیرقابل‌مذاکره

1. **🛑 حفاظت از فایل‌های خام:** هیچ فایل خامی در `episodes/<episode>/raw/`، `C:\Edit\...` یا `assets/` حذف، جابه‌جا یا بازنویسی نمی‌شود. پاک‌سازی فقط داخل `episodes/<episode>/scratch/` مجاز است.
2. **۱۰۰٪ غیرمخرب:** هیچ فایل `_trimmed`/`_norm`/`_clean` ساخته نشود؛ تمام برش‌ها، فیدها و `clip.gain`ها فقط داخل پروژهٔ DAW (SoundCraft / `.scraft`) انجام می‌شوند.
3. **چیدمان ثابت اسلات‌های بیستوری (همیشه همین روال):**
   1. `intro_part1`: معرفی شمارهٔ اپیزود توسط دکتر شایان (از فایل `مقدمه <N>.wav`)
   2. `opening_music_vocal`: پخش `assets/MusicWithVocal.mp3`
   3. `intro_part2`: ادامهٔ صحبت‌های دکتر شایان (معرفی موضوع و مهمان از فایل `مقدمه <N>.wav`)
   4. `titraj`: تیزر/تیتراژ (هر نقل‌قول یک کلیپ مستقل و غیرمخرب از مصاحبه)
   5. `interview_main`: دو لاین مصاحبهٔ سینک‌شده، تقسیم‌شده به ۴ بخش با **۳ موسیقی میانی** (`music_1`، `music_2`، `music_3`) — هر موسیقی دقیقاً **پس از پایان یک بحث و پیش از شروع بحث جدید** (الگوی سپنج)
   6. `goodbye`: خداحافظی انتهای مصاحبه
   7. `outro_episode_number`: جملهٔ پایانی فایل `مقدمه <N>.wav` («این صدو... اپیزود پادکست بیستوری بود...»)
   8. `outro_bistoori_intro`: فایل ثابت/جداگانهٔ معرفی بیستوری (دکتر شایان)
   9. `outro_closing`: فایل صحبت‌های آخر *(در صورت وجود)*
   - **زیرصدای اوترو:** `assets/MusicAromBistori.mp3` به‌صورت مداوم زیر بندهای **۷، ۸ و ۹** تا پایان اپیزود (با ducking ملایم و فید خروج نرم).
4. **اعداد ثابت صدا + استریو موسیقی + زیرصدای استاندارد (هماهنگ با `shared/docs/audio_standards.md`):**
   - **تفکیک قطعی استریو/مونو:** تمام لاین‌های موسیقی (`Music`، `Titraj Music`، `Outro Music`) باید **همیشه استریوی ۲کانالهٔ واقعی (`Stereo`, `pan=[-1.0, 1.0]`)** باقی بمانند تا استریو ایمیجینگ و فضاسازی موسیقی از دست نرود (هرگز مونو یا به `.L`/`.R` تقسیم نشوند). تمام لاین‌های گفتار (مجری / مهمان / دکتر شایان) **مونو** و روی **`-16.0 LUFS`** هستند (`shared/scripts/speech_mono_audit.py --scraft` هر دو را کنترل می‌کند).
   - موسیقی‌های مستقل (آغازین و میانی): **`-17.5 LUFS`** · مدت پیشنهادی هر موسیقی میانی: **`60..90s`**
   - **موسیقی زیر صدا (تیتراژ / اوترو — محاسبهٔ صفر-توکن با `shared/scripts/music_bed_level.py`):** زیرصدای خلوت **`-30..-34 LUFS`** (`-32..-36 dBFS RMS`) · زیرصدای استاندارد/اوترو (`MusicAromBistori` / `ahang akhar`) **`-34..-36 LUFS`** (`-36..-38 dBFS RMS`؛ **`-18..-20 dB`** زیر گفتار) · زیرصدای شلوغ **`-36..-38 LUFS`** (`-38..-40 dBFS RMS` + سایدچین مولتی‌بند `1.5–4 kHz`).
   - لیمیتر `Master`: **`-1.5 dB`** · سقف پیک: **`-1.0 dBFS`**
   - `pad` گفتار↔موزیک: **`0.35–0.40s`** · میکروفید برش‌های گفتار: **`10–15ms`** · فید خروج موسیقی اوترو: **`3.5–4.5s`** (`Exponential`)
5. **دوقلوی JSON (هر فایل فقط یک‌بار گوش داده شود) + سیاست سراسری ۳-سطحی ASR + همگام‌سازی SoundCraft + لاگ در گیت:** هر تبدیل گفتار به متن روی فایل‌های اپیزود مطابق [`shared/docs/asr_policy.md`](../shared/docs/asr_policy.md) با زنجیرهٔ **`1. TinyASR` ← `2. مدل هوش مصنوعی فعال` ← `3. Whisper`** از طریق `shared/scripts/asr_transcribe.py` انجام می‌شود. هر فایل خام پس از اولین ترنسکرایب/شنیدن یا ورود `.srt` با `shared/scripts/media_twin.py` در JSON ثبت شود تا دوباره پردازش/گوش داده نشود؛ پس از هر ادیت دستی یا ماشینی در SoundCraft، `shared/scripts/scraft_twin.py sync` اجرا شود تا نقشهٔ `raw ↔ live` و تغییرات انسان/ماشین همیشه آپدیت بماند (مرجع: [../shared/docs/json_twin_protocol.md](../shared/docs/json_twin_protocol.md)). تمام گزارش‌ها و تایم‌کدهای هر اپیزود در `docs/logs/bistoori_<N>_log.md` ثبت شوند (هرگز داخل `episodes/`).

## جدول مسیریابی
- نقشهٔ راه و کدگذاری معماری: [docs/ROADMAP_TAXONOMY.md](docs/ROADMAP_TAXONOMY.md)
- جزئیات اجرایی و تایم‌کدهای اپیزود ۱۳۹: [references/workflow.md](references/workflow.md)
- لاگ اپیزود ۱۳۹: [docs/logs/bistoori_139_log.md](docs/logs/bistoori_139_log.md)
- ابزارهای مشترک محیط/حفاظت: [../shared/scripts/raw_guard.py](../shared/scripts/raw_guard.py) · [../shared/scripts/env_config.py](../shared/scripts/env_config.py)
