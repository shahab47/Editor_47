---
name: bistoori-video-editor
description: >-
  Non-destructive multi-camera video podcast editing workflow for Bistoori (بیستوری تصویری) in FilmCraft 47:
  video-first pipeline (audio derived after video), fixed 5-slot running order (Dandane/Sponsor logo,
  1:30 teaser, titraj, synced multicam interview without mid-episode music, outro), mandatory broadcast framing
  calibration (reframe_multicam.py), podcast-grade strip-bleed & -16 LUFS audio polish, active-speaker multicam,
  3-tier ASR policy (TinyASR -> Active AI Model -> Whisper via asr_transcribe.py), strict single-line cut-resilient Persian subtitles
  (fcproj_twin.py), mandatory 480p H.264 8-bit proxies & 16GB-RAM FilmCraft playback tuning (build_proxies.py),
  and 4-gate raw protection.
---

# اسکیل تدوین نسخهٔ تصویری «بیستوری» (`bistoori/video/`) — v3.0 (Zero-Rework Resolve-First)

> **اصل بنیادین بیستوری (Video-First → Audio-Derived):** نسخهٔ صوتی هر اپیزود بیستوری **همیشه پس از تدوین نسخهٔ تصویری** از روی تایم‌لاین تدوین‌شده تولید می‌شود — **مگر اینکه یک اپیزود نسخهٔ تصویری نداشته باشد**. در نسخهٔ تصویری، **موسیقی میانی وسط گفتگو قرار نمی‌گیرد**.
> **ترتیب قطعی تک‌پاس بدون دوباره‌کاری (`Phase 0..7` + چک‌لیست تله‌ها):** پیش از شروع هر اپیزود جدید، بخش ۰ در [docs/ROADMAP_TAXONOMY.md](docs/ROADMAP_TAXONOMY.md) را اجرا کن تا نتیجهٔ استاندارد پخش **در همان بار اول** و با حداقل توکن حاصل شود! · دارایی‌ها: [assets/README.md](assets/README.md) · راه‌اندازی: [README.md](README.md)

---

## ۱۰ قانون غیرقابل‌مذاکره

1. **🛑 حفاظت مطلق از فایل خام (صفر حذف):** هنگام دسته‌بندی یا کار روی پوشهٔ اپیزود (`01_raw/`، فایل‌های دوربین‌ها، کارت‌های حافظهٔ سونی و فایل‌های تکراری)، **هیچ فایلی تحت هیچ شرایطی حذف یا بازنویسی نمی‌شود**. تمام فایل‌های خام با اثرانگشت در `scratch/_raw_manifest.json` ثبت و Read-Only قفل می‌شوند؛ فایل‌های تکراری/خارج‌از‌اپیزود صرفاً به `01_raw/duplicates_and_outtakes/` منتقل می‌شوند و هرگز پاک نمی‌شوند.
2. **ترتیب ثابت ۵ اسلات، دارایی‌های برندینگ رسمی (`bistoori/video/assets/` و `bistoori/video/assets_local/`)، تیتراژ After Effects و لوگوی گوشهٔ صفحه (همیشه همین ساختار):**
   1. **اسلات ۱ — لوگوی اینترو (`bistoori/video/assets/intro/logo_intro_dandane.mp4`، `10.20s` پیش‌فرض همیشگی):** همیشه ابتدای اپیزود قرار می‌گیرد (تنها در صورت وجود اسپانسر مستقل جایگزین می‌شود؛ صدای استریو روی `-17.5 LUFS`). **بدون لوگوی گوشه!**
   2. **اسلات ۲ — تیزر `01:30` (۱ دقیقه و ۳۰ ثانیه) + لوگوی گوشهٔ بیستوری (`V2`):** بلافاصله پس از اینترو، برش‌های منتخب از همین فایل‌های تصویری تدوین‌شده ← **تا زمان پایان و تأیید تدوین اصلی، جای آن به اندازهٔ دقیق `90.0s` خالی می‌ماند و پس از اتمام تدوین با استانداردهای زیر ساخته می‌شود:**
      - **روایت چندپرده‌ای و پرحرارت (Multi-Act Arc):** گزینش بهترین و پرتنش‌ترین لحظات مصاحبه با جملات ۱۰۰٪ کامل و بدون ضمایر گنگ (نه صرفاً ترتیب خطی مصاحبه)، چیده‌شده روی `MC_Interview_Master` با تنوع زوایای `Cam1 / Cam2 / Cam3`.
      - **افکت بصری کنتراست پایین (`Lumetri` / گرید کلیپ):** اعمال غیرمخرب کنتراست پایین (`contrast: -32, faded_film: 18, saturation: 86`) روی تمام کلیپ‌های ویدیویی تیزر برای تفکیک سینمایی از بدنهٔ مصاحبه.
      - **ترنزیشن ویدیویی + افکت صوتی روی تک‌تک کات‌های تیزر:** بین هر دو کلیپ در تیزر باید ترنزیشن بومی همراه با افکت صوتی استریوی ۲کاناله (`A5_Teaser_SFX`: انواع `whoosh` و `cinematic boom`) منطبق با پیک ترنزیشن قرار بگیرد.
      - **موسیقی هیجانی استریو زیر تیزر (`A3_Teaser_Music`):** انتخاب‌شده از **کتابخانهٔ رسمی `bistoori/video/assets_local/music/`** (پس از شنیدار مستقیم `read_file`) و داک‌شده با `build_teaser_music.py` (`48kHz/24-bit Stereo`، `HPF 75Hz`، حفرهٔ کلام `2.2kHz -3dB`، زیر گفتار `-31.5 LUFS` و اوج تنفس/ترنزیشن `-21.5 LUFS`، فید نرم به تیتراژ). (موسیقی میانی در بدنهٔ مصاحبه همچنان ممنوع است!)
      - **تایتل گرافیکی اجباری تیزر (`V3_Teaser_Title` از روی `bistoori/video/assets/logo/bistoori_typo.psd`):** با اسکریپت `bistoori/video/scripts/build_teaser_title.py` شمارهٔ اپیزود (زرد)، نام مهمان (سفید بولد) و عنوان/مقام پزشکی مهمان (سفید سمی‌بولد) به‌روز شده و **الزاماً در ۳ نقطه — ابتدا، وسط و انتهای اسلات ۲ (تیزر)** — داخل کادر امن (بالای زیرنویس و خارج از صورت و واترمارک) قرار می‌گیرد.
   3. **اسلات ۳ — تیتراژ آغازین (`bistoori/video/assets_local/titraj/Titrajh Eslah Shode .Finalaep folder`، `~39.6s` + دنبالهٔ L-Cut موسیقی `~6s`):** دقیقاً **بعد از تیزر و قبل از مصاحبه** قرار می‌گیرد. فایل افتر افکت یک **Missing File تعمدی** (`C0353.MP4`) دارد که در هر اپیزود با یک تصویر متحرک تمیز از **مهمان همان اپیزود** جایگزین و رندر می‌شود (`bistoori/video/scripts/build_episode_titraj.py` با موتور `aerender.exe` یا کامپوزیتور دقیق بومی کی‌فریم‌های `assets/titraj/aep_keyframes.json` + اسکریپت `ae_replace_titraj_guest.jsx`). **قانون L-Cut پایان تیتراژ:** صدای کامل و بریده‌نشدهٔ `bistoori/assets/MusicWithVocal.mp3` روی `A1` با پایان تصویر تیتراژ قطع نمی‌شود، بلکه **`+6s` دنبالهٔ طبیعی آکورد پایانی پیانو** با داکینگ نرم (`-9.5 dB`) زیر شروع مصاحبه (`Slot 4`) می‌رود و طبیعی محو می‌شود! **بدون لوگوی گوشه!**
   4. **اسلات ۴ — شروع اپیزود (مصاحبهٔ مولتی‌کمرای زنده) + لوگوی گوشهٔ بیستوری (`V2`):** بلافاصله پس از تیتراژ؛ بدون موسیقی میانی؛ تعویض هوشمند دوربین بر اساس گویندهٔ فعال (`Active-Speaker Multicam`).
   5. **اسلات ۵ — اوترو (`bistoori/video/assets/outro/logo_outro_bistoori.mp4`، `6.52s` پیش‌فرض همیشگی):** همیشه انتهای اپیزود قرار می‌گیرد (صدای استریو روی `-17.5 LUFS`). **بدون لوگوی گوشه!**
   - **قانون قفل‌شدهٔ لوگوی گوشهٔ صفحه (`bistoori/video/assets/logo/logo_bistoori.psd` ← `bistoori/video/assets/logo/bistoori_watermark_1080p.png`):**
     - **مکان و ابعاد استاندارد پخش (همیشه یکسان — `+1/3` بزرگ‌تر از نسخهٔ اولیه):** پایین سمت راست درون **`90% Title Safe`** (فاصلهٔ `96 px` از راست، `54 px` از پایین ← **`X: 1696..1824, Y: 898..1026`** روی `1920×1080`)، ابعاد دقیق **`128 × 128 px`** (`6.67%` عرض فریم، شفافیت `84%` + سایهٔ نرم ظریف، صفر تداخل با زیرنویس تک‌خطی وسط-پایین).
     - **حضور انحصاری:** **فقط** روی **اسلات ۲ (تیزر)** و **اسلات ۴ (مصاحبه)**؛ روی اینترو، تیتراژ و اوترو هرگز نباشد! (همچنین در `match_multicam_color.py` اسلات‌های ۱، ۳ و ۵ و لایه‌های `V2/V3` هرگز نباید عضو Color Group دوربین‌ها شوند!)
3. **۱۰۰٪ غیرمخرب + قانون همگانی مولتی‌کمرای زنده و قفل لینک صدا/تصویر (`Universal Linked Live Multicam`) + کارگردانی هدفمند و فشرده‌سازی سکوت/فیلر:** هرگز ویدیوی خام را ری‌انکود یا نسخهٔ `_clean`/`_norm` تولید نکن.
   - **قانون همگانی مولتی‌کمرای زنده + اتصال قفل‌شدهٔ صدا و تصویر (`Linked Video+Audio Multicam`):** هر زمان در هر تدوین تصویری **۲ تصویر هم‌زمان یا بیشتر** وجود داشته باشد، کل تایم‌لاین مصاحبه و تیزر **الزاماً باید روی یک Multicam Clip / Multi-Camera Source Sequence زنده** چیده شود (هرگز فلت‌شده نباشد!) **و کلیپ‌های ویدیوی `V1` باید به‌صورت Linked به کلیپ‌های صدای هم‌تراز (`A_Guest` / `A_Host`) متصل باشند** (در **DaVinci Resolve Studio** با `fcproj_to_resolve_multicam.py v2.0`: برش هم‌تراز صدا روی مرزهای `V1` بدون افت فید در Through-Edit + ترک‌های `Mono` واقعی + `srcCh="1"` برای سونی + `tl.SetClipsLinked([v, *a], True)`) تا درگ/تریم هر لبه، تصویر و صدا را هم‌زمان و بدون به‌هم‌ریختن سینک جابه‌جا کند (و `Alt+Drag` امکان J/L-Cut و کلیدهای `1/2/3` تعویض زندهٔ دوربین بدون تخریب Strip-Bleed را بدهند).
   - **تشخیص گویندهٔ فعال معنایی (`Semantic Active-Speaker` — منع بلعیدن پرسش‌های `1.1–2.9s`):** هر پرسش یا جملهٔ مستقل مجری/مهمان (حتی کوتاه در بازهٔ `1.1–2.9s` مانند *«پس طبیعتاً شما مشهدی هستید دیگه»* یا واکنش مستقلِ پس از مکث) **الزاماً کات روی دوربین گوینده می‌گیرد** (سقف کور `min_shot_s=3.0s` منسوخ است)؛ تنها هم‌آوایی‌های کوتاهِ هم‌پوشانِ زیر صدای گویندهٔ فعال (`< 1.0s`) روی نمای گوینده می‌مانند.
   - **فشرده‌سازی سکوت‌های مرده (`≥ 0.72s → 0.24–0.28s`) + پالایش فیلرهای کشیده (`عِههه/اوم`) + اصلاح شروع‌های ناتمام روی مرز کات (`C5: Turn-Opening False-Start Trim`) + کات هدفمند (ممنوعیت کات ساعتی کور):**
     - سکوت‌های مردهٔ مرز تغییر گوینده (`Host ↔ Guest`) همیشه فشرده و بلافاصله روی گویندهٔ جدید کات می‌خورند.
     - **اصلاح شروع ناتمام روی مرز کات (`C5` — Zero-Cost Head Trim):** هرگاه بلافاصله پس از کات به گویندهٔ جدید (`0..2.5s` ابتدای نما)، نفس سنگین یا جملهٔ رهاشده/ناتمام (مانند *«[نفس] این قصه… ← سؤال بسیار خوبیه پرسیدید»*) پیش از جملهٔ تمیز اصلی بیاید، پس از تأیید شنیداری/بصری نقطهٔ ورود همان نما با حفظ `0.10–0.18s` پری‌رول نرم جلو برده می‌شود (**صفر کات اضافه، صفر جامپ‌کات**؛ موارد احساسی/تفکر عمیق/شیمی طنز هرگز حذف نمی‌شوند — جزئیات در `ROADMAP_TAXONOMY.md` بخش `C5`).
     - سکوت‌های مردهٔ وسط صحبت مهمان (`≥ 0.72s`) و فیلرهای تأییدشده (`--excise-fillers`) **روی تایم‌لاین اصلی** (بدون تخریب `MC_Interview_Master`!) بریده می‌شوند و **الزاماً دقیقاً در لحظهٔ برش با تغییر زاویه (`Cam1 ↔ Cam2` با قانون ۳۰ درجه) یا نمای واکنش `Cam3`** پنهان می‌گردند.
     - **اصول نرخ کات و ریتم (استاندارد پخش — جزئیات در `ROADMAP_TAXONOMY.md` بخش `C3–C5` و `G1`):** میانگین طول نما **`ASL = 6–12s`** (`~3–6` کات/دقیقه)، **کول‌داون هم‌گوینده `Cam1 ↔ Cam2` حداقل `8.0s`** (کف اضطراری `6.5s` فقط برای سکوت بلند `≥1.2s` یا فیلر تأییدشده)، سقف سکون نما **`≤ 22–25s`**، هرگز کات ساعتی مکانیکی و هرگز پینگ‌پونگ عصبی (`Machine-Gun`) نزند؛ پس از هر فشرده‌سازی/اصلاح، متن زیرنویسِ کیو اصلاح‌شده به‌روز و کل زیرنویس با `fcproj_twin.py remap-srt` همگام می‌شود.
   - **ترمیم پیوستگی نقاط قطع‌شده (`Break-Seamless Stitching`):** در تمام نقاط قطع دوربین/تماس/باتری، جملات تکراری یا مدیریتیِ شروع مجدد باید دقیق حذف و اتصال با **کات دوربین متضاد** (`Host ↔ Guest` یا `Cam1 ↔ Cam2` یا Reaction Cutaway) نامحسوس ترمیم شود؛ بخش‌های اضافه‌شدهٔ پس از خداحافظی پیش از خداحافظی رسمی مجری چیده می‌شوند.
4. **استاندارد صوتی ۱۰۰٪ غیرمخرب با افکت‌ها + دروازهٔ صفر-کلمهٔ-بریده (`D1..E3` + `A_TAIL_SAFE` + `polish_resolve_audio.py`):**
   - **🛑 اصل مطلق غیرمخرب بودن صدا (فقط افکت‌های قابل‌برگشت!):** هرگز صدای خام را تخریبی دی‌نویز/ری‌انکود نکن! تمام حذف ریورب، حذف نویز و تراز لودنس **فقط با افکت‌های زنده و برگشت‌پذیر** در DaVinci Resolve Studio انجام می‌شوند: **Track-level Neural `Voice Isolation`** (یا پریست Fairlight با VST3های `iZotope RX 11 De-reverb / Dialogue Isolate` + `FabFilter Pro-L 2` که روی سیستم نصب هستند) + **`AudioDialogueLeveler`** (با هدروم ورودی ایمن تا پیک خام کلیپ نکند) + متر لودنس پروژه روی `-16 LUFS`.
   - **اعداد استاندارد پخش یوتیوب و پادکست ویدیویی (تأیید اجباری با رندر آزمایشی Deliver WAV + شنیدار مستقیم `read_file`):**
     - **لودنس (`Integrated / Dialogue-Gated LUFS`):** **`-15.5 ± 0.5 LUFS`** (نقطهٔ طلایی یوتیوب `-14` و پادکست `-16`).
     - **`Active Speech RMS`:** **`-16.5 ± 1.0 dBFS`** برای هر دو گوینده؛ **اختلاف مجری↔مهمان `≤ ± 0.8 LU`**؛ **`LRA = 4–7 LU`**؛ **`True Peak ≤ -1.5 dBTP`**؛ **کف نویز `≤ -60 dBFS`**.
   - **دروازهٔ صفر-کلمهٔ-بریده (`A_TAIL_SAFE` — منع ناتمام‌ماندن جملات مثل «بشه؟»):** پدینگ Strip-Bleed کنار گویندهٔ فعال حداقل **`post_ov ≥ 0.28s`** (در سکوت **`post_sil ≥ 0.45s`**) و دنبالهٔ حذف سکوت حداقل **`keep_tail_s ≥ 0.28s`**؛ پیش از تحویل، اسکن خودکار شکل‌موج روی کل مرزهای بلاک‌ها و لبه‌های صوتی الزامی است تا هیچ جمله یا هجای پایانی بریده نشود.
   - **تک‌منبع بودن صدای هر شخص + تفکیک مونو/استریو:** فقط میکروفون تمیز هر گوینده روی ترک **مونو (`Mono`)**؛ صدای `Cam2` خاموش؛ لاین‌های اینترو/تیتراژ/اوترو/تیزر/SFX **استریوی ۲کانالهٔ واقعی**.
5. **دوقلوی دیجیتال FilmCraft و زیرنویس مقاوم به کات و جابه‌جایی (`fcproj_twin.py`):**
   - پیش از هر تغییر یا پس از هر ادیت دستی کاربر در FilmCraft 47، دستور `python shared/scripts/fcproj_twin.py sync --fcproj "<prj.fcproj>"` اجرا می‌شود (`~0.04s`، ۰ توکن) تا نقشهٔ کامل `raw ↔ live` تمام فایل‌ها (حتی درون مولتی‌کمرا پس از صدها کات و جابه‌جایی) و تغییرات `actor="human"` vs `actor="ai"` ثبت شود.
   - هر کیو زیرنویس در `04_transcripts/` شناسنامهٔ کامل `(source_file, raw_start, raw_end, speaker, text)` دارد؛ پس از هر کات یا جابه‌جایی، `fcproj_twin.py remap-srt` کل زیرنویس فارسی (و لاین Caption داخل FilmCraft) را به‌صورت خودکار با تایم‌لاین زنده همگام نگه می‌دارد.
6. **استاندارد زیرنویس تک‌خطی مطلق (`Strict Single-Line Subtitles Only`):**
   - **قانون مطلق تک‌خطی:** هیچ زیرنویسی در هیچ بخش ویدیو (چه تیزر و چه بدنهٔ مصاحبه) **تحت هیچ شرایطی نباید بیش از ۱ خط باشد** (`max_lines = 1`، صفر کاراکتر `\n`). هر جملهٔ طولانی باید در مرزهای طبیعی دستوری فارسی (بدون شکستن ترکیب اضافی و بدون رهاکردن حروف ربط «و/که/از/در» در انتهای خط) به کیوهای پیاپی تک‌خطی (`≤ 42–44` کاراکتر، مدت `0.9–4.2s`) تقسیم شود.
   - کدگذاری `UTF-8` بدون BOM، ارقام فارسی (`۰–۹`)، حروف استاندارد (`ی`/`ک`)، نیم‌فاصلهٔ دقیق، حفظ لحن محاوره‌ای گویندگان، هم‌تراز با کات‌های دوربین، کنترل اجباری با `fc_subtitles.assert_strict_single_line` و `shared/scripts/srt_validator.py` و **تایید بصری طولانی‌ترین زیرنویس با `filmcraft-cli render`** برای اطمینان از صفر خط‌شکنی خودکار (auto-wrap) در FilmCraft (`Vazirmatn`, سایز `44`).
7. **سیاست سراسری ۳-سطحی تبدیل گفتار به متن (`TinyASR → Active AI Model → Whisper`):**
   - مطابق [`shared/docs/asr_policy.md`](../../shared/docs/asr_policy.md)، تبدیل گفتار به متن و تولید زیرنویس خام در تمام اپیزودها **همیشه دقیقاً با همین ترتیب ۳-سطحی** از طریق `shared/scripts/asr_transcribe.py` (و `bistoori/video/scripts/transcribe_bistoori.py --engine auto`) اجرا می‌شود:
     1. **اولویت ۱ — `TinyASR` (تلگرام، آفلاین INT4 — `packages/tinyasr/`):** اجرای فوق‌سریع با مدل فارسی `fa` (یا `en-fa`)، تایم‌استمپ دقیق کلمه‌ای، Silero VAD و `--context-title` (نام مجری، مهمان و اصطلاحات اپیزود).
     2. **اولویت ۲ — مدل هوش مصنوعی فعال (`Active AI Model`):** تنها اگر `TinyASR` نتوانست انجام دهد یا خطا/خروجی نامعتبر داد، خود مدل هوش مصنوعی فعال (مثل Antigravity با `read_file` روی چانک‌های `≤ 8` دقیقه و ادغام با `bistoori/video/scripts/assemble_native_subs.py`) وارد کار می‌شود.
     3. **اولویت ۳ — `Whisper` (محلی):** تنها اگر هر دو لایهٔ ۱ و ۲ نتوانستند انجام دهند، `whisper.cpp` (CUDA/CPU) یا `faster-whisper` به‌عنوان پشتیبان نهایی اجرا می‌گردد.
8. **خط لولهٔ یک‌بارهٔ قاب‌بندی سینمایی (`G0.1..G0.5`) + یکسان‌سازی رنگ و نور چنددوربینه با اسکوپ‌ها (`G3`):**
   - **ترتیب ثابت ۵-گامی قاب‌بندی (پیش از رنگ، برای حذف کامل دوباره‌کاری — `reframe_multicam.py`):**
     1. **قانون ۱۸۰ درجه و تقابل جهت نگاه (`Shot / Reverse-Shot` + `Horizontal Flip QC`):** مجری متمایل به ثلث چپ (نگاه به راست) و مهمان نمای سه‌رخ متمایل به ثلث راست (نگاه به چپ)؛ در صورت هم‌جهت‌بودن نگاه در ضبط آنلاین، دوربین سه‌رخِ **بدون متن/لوگوی خوانا** (`Invisible Flip Test`) به‌صورت غیرمخرب `Flip Horizontal` می‌شود.
     2. **تراز افق و خطوط هندسی (`Horizon Leveling`):** چرخش دقیق (`rotation` تا `±0.1°`) برای صاف‌کردن لبهٔ میز، قفسه و خطوط عمودی دیوار (حذف کامل شیب ناخواسته / Dutch Tilt).
     3. **همسان‌سازی ابعاد بدنی و دکور در `Action Safe (90%)`:** یکسان‌سازی اندازهٔ سر (`~28–31%`) و عرض شانهٔ مجری و مهمان (`±10–15%`)، حذف عناصر مزاحم (وایت‌برد/در/پریز)، و قرارگیری المان‌های زیبای دکور و برندینگ (مجسمهٔ سرو، تندیس‌ها، ماگ «بیستوری») داخل کادر امن `90% Action Safe`.
     4. **چیدمان افقی (`Lead Room`) و هم‌ترازی عمودی خط چشم (`Eye-Line Alignment`):** در **همهٔ دوربین‌ها و سکانس‌ها** روی یک خط واحد (`±1.5%`) — در **`16:9` (`1920×1080`)** روی **`32–33.3%`** (`Headroom 10–14%`) و در **`9:16` عمودی اینستاگرام/تیک‌تاک (`1080×1920`)** روی **`35–40%`** (`672–768 px`, `Headroom 8–12%`, کادر امن جهانی `X: 120–780 px, Y: 288–1248 px`).
     5. **دروازهٔ ۴ گوشهٔ چرخیده (صفر حاشیهٔ سیاه) + تایید بصری یک‌باره** ← سپس ورود به مرحلهٔ رنگ (`G3`).
   - **دروازهٔ تأیید یک‌بارهٔ کالرگریدینگ (`Opt-In Gate` — [`shared/docs/color_grading_policy.md`](../../shared/docs/color_grading_policy.md)):** پیش از ورود به فاز ۴ (`G3`)، حتماً `python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"` را اجرا کن. اگر وضعیت `PENDING` بود، **فقط یک‌بار** از کاربر بپرس که آیا کالرگریدینگ/تطبیق رنگ انجام شود یا نه (`خیر` / `فنی و تطبیق دوربین` / `فنی + Look خلاقانه`) و تصمیم را با `color_grading_gate.py decide` ثبت کن. در صورت `DECLINED` فاز رنگ کاملاً رد می‌شود؛ در صورت `ACCEPTED` از طریق ارکستراتور [`packages/color-grading/SKILL.md`](../../packages/color-grading/SKILL.md) (و `plan` ضدتکرار با بازاستفاده از `_raw_manifest.json` و پروکسی‌ها) همراه با [`davinci-resolve-color-workflow.md`](../../packages/color-grading/references/davinci-resolve-color-workflow.md) و `match_multicam_color.py` اجرا می‌شود:
   - **تصحیح و یکسان‌سازی رنگ و نور چنددوربینه با اسکوپ‌ها (`G3` — `match_multicam_color.py`):**
     - **گروه‌بندی مکانی دوربین‌ها:** ابتدا تشخیص دوربین‌های هم‌مکان (`Location A`: مثلاً `Cam1 + Cam2` اتاق مهمان ← وایت‌بالانس، دیوار/چوب/لباس و رنگ پوست ۱۰۰٪ یکسان!) و تفکیک از دوربین لوکیشن مجزا (`Location B`: `Cam3` مجری ← هم‌ترازی نوردهی پوست `IRE`، رنگ پوست و کنتراست).
     - **ممیزی اجباری با ۴ آنالیزور استاندارد (`Scopes`):** **RGB Parade** (وایت‌بالانس خنثی و حذف قالب سبز/نارنجی)، **Luma Waveform** (سایه `2–6 IRE`، پوست **`50–62 IRE`**، هایلایت `≤ 95 IRE` و سقف قانونی `100 IRE`)، **Vectorscope** (نشاندن رنگ پوست دقیقاً روی **خط `123° I-Line ± 3°`** با اشباع طبیعی `10–13`) و **False Color** (کنترل بصری توزیع نوردهی و صفر کلیپینگ قرمز).
     - **اعمال غیرمخرب در DaVinci Resolve Studio:** از طریق **Color Groups (`Group Pre-Clip`)** + **3D `.cube` LUT** کالیبره‌شده به‌ازای هر دوربین/پارت نوری تا هم کل کلیپ‌های یک دوربین یکپارچه اصلاح شوند و هم گرید سطح کلیپ (مثل کنتراست پایین تیزر) سالم روی آن بنشیند — همراه با شیت مقایسه‌ای **قبل/بعد + ۴ اسکوپ واقعی**.
9. **تایید حلقهٔ بستهٔ بصری/شنیداری و همگام‌سازی دوقلو پیش از تحویل:** هر تغییر ساختاری روی قاب، تیزر یا زیرنویس باید با رندر واقعی `filmcraft-cli render`، چک صفر مدیای آفلاین (`filmcraft-cli export`)، تایید سلامت ۱۰۰٪ مانفیست خام (`_raw_manifest.json`) و `fcproj_twin.py sync` بسته شود.
10. **پروکسی سبک `480p H.264 8-bit` و بهینه‌سازی پخش برای سیستم‌های ۱۶ گیگابایت رم (`Mandatory Proxy & Lightweight Playback`):**
    - **الزامی برای هر پروژهٔ تصویری بیستوری (`bistoori/video/scripts/build_proxies.py`):** پیش از تحویل پروژه به کاربر، برای تمام فایل‌های ویدیویی سنگین (به‌ویژه `4K` سونی، `HEVC 10-bit` و توصیهٔ پیش‌فرض `--scope all` برای کل دوربین‌های مولتی‌کمرا) باید پروکسی سبک **`480p (854×480) H.264 8-bit` (`yuv420p`, `-g 15 -bf 0` بدون B-frame برای اسکرَب آنی، `2ch/48kHz AAC` با حفظ تفکیک کانال چپ/راست سونی، `-movflags +faststart`)** در `03_project/proxies/` ساخته و به پروژه وصل شود (در **DaVinci Resolve** برای کلیپ‌های سونی دارای `Start TC` و صدای `PCM`، ریمکس بدون افت `.mov` با `-c:v copy -c:a pcm_s16le -timecode <Start TC>` تا `LinkProxyMedia` ۱۰۰٪ متصل شود). خروجی نهایی همیشه از فایل خام اصلی گرفته می‌شود.
    - **پروتکل دائمی اتصال به DaVinci Resolve Studio از طریق MCP (`davinci-resolve-mcp v11.18.13`):**
      هر زمان پروژهٔ تصویری در **DaVinci Resolve Studio** انجام می‌شود، ایجنت دقیقاً طبق این ۵ گام متصل و کار می‌کند:
      1. **پیش‌نیاز DaVinci Resolve:** بازبودن **DaVinci Resolve Studio** (`21.1+`) با تنظیم **Preferences ▸ General ▸ External scripting using = Local**.
      2. **تست سلامت نصب managed (`C:\Users\shkh\AppData\Local\davinci-resolve-mcp`):**
         `& "C:\Users\shkh\AppData\Local\davinci-resolve-mcp\venv\Scripts\python.exe" "C:\Users\shkh\AppData\Local\davinci-resolve-mcp\scripts\doctor.py"`
         *(باید `[OK] Resolve scripting connection: DaVinci Resolve Studio ...` و `fusionscript.dll` تایید شود.)*
      3. **نصب / فعال‌سازی فقط همین یک MCP (سیاست On-Demand برای صرفه‌جویی در رم):**
         - اگر در `C:\Users\shkh\.gemini\config\mcp_config.json` ثبت نشده بود:
           `& "C:\Users\shkh\AppData\Local\davinci-resolve-mcp\venv\Scripts\python.exe" "C:\Users\shkh\AppData\Local\davinci-resolve-mcp\install.py" --clients antigravity --no-venv`
         - اگر قبلاً ثبت و `disabled` بود:
           `agy mcp enable "davinci-resolve"`
         - تمام MCPهای دیگر باید `disabled: true` باقی بمانند.
      4. **بارگذاری ابزارها در نشست فعال Antigravity:** یادآوری به کاربر برای کلیک روی **Refresh** در بخش **Customizations ▸ Installed ▸ MCP Servers** *(در همان نوبت و پیش از Refresh، ایجنت می‌تواند با همان API رسمی `DaVinciResolveScript` و `fusionscript.dll` کارهای فنی را نیز بدون معطلی اجرا کند).*
      5. **غیرفعال‌سازی پس از اتمام کار:** بلافاصله پس از پایان کار با DaVinci Resolve:
         `agy mcp disable "davinci-resolve"` (یا اجرای `C:\Users\shkh\.gemini\config\scripts\disable-all-mcps.ps1`).
    - **قوانین پروژه، قاب `4K` و مولتی‌کمرا در DaVinci Resolve Studio:**
      - دیتابیس زندهٔ پروژه‌های Resolve در `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Resolve Project Library` نگهداری می‌شود (پوشهٔ `C:\Users\shkh\DaVinci Resolve Media` صرفاً کش/مدیای پیش‌فرض است)؛ پس از هر مرحلهٔ مهم باید بکاپ پورتابل `.drp` در `03_project/davinci/` ذخیره و در `scratch/project_state.json` ثبت شود.
      - **الزام مولتی‌کمرای زنده در Resolve:** هرگز تایم‌لاین فلت‌شده تحویل نده؛ با `bistoori/video/scripts/fcproj_to_resolve_multicam.py` تایم‌لاین را به‌صورت **`Multicam Clip` واقعی (`MC_Interview_Master` + `<mc-clip>`)** وارد کن تا کاربر با Multicam Viewer و کلیدهای `1/2/3` هر لحظه بین دوربین‌ها شیفت کند.
      - **تلهٔ زوم `4K` هنگام انتقال از FilmCraft به Resolve:** در Resolve حالت پیش‌فرض `Scale entire image to fit` کلیپ `3840×2160` را در `Zoom=1.0` به `1920×1080` فیت می‌کند؛ بنابراین هر `scale` روی `4K` در FilmCraft (مثلاً `56%`) باید در Resolve **۲ برابر** شود (`ZoomX/Y = 1.12`) تا حاشیهٔ سیاه دور تصویر نیفتد.
      - **خط قرمز API زیرنویس در Resolve:** هرگز `tl.ImportIntoTimeline(srt_path)` را روی `.srt` صدا نزن (باعث کرش Resolve می‌شود)؛ فایل `.srt` را در پوشهٔ `Subtitles` در Media Pool وارد کن تا کاربر با ۱ کلیک (**Insert Selected Subtitles to Timeline Using Timecode**) آن را دقیقاً روی `00:00:06:06` بنشاند.
      - پس از انتقال به Resolve حتماً ۶ مورد بررسی شود: ۱) زنده بودن `Multicam` و زوم کلیپ‌های `4K` (صفر حاشیهٔ سیاه)، ۲) **لینک‌بودن صدا و تصویر (`SetClipsLinked` + ترک‌های `Mono` واقعی برای گفتار و `srcCh="1"` برای سونی)** تا درگ/تریم هر لبه صدا و تصویر را هم‌زمان حرکت دهد، ۳) لینک‌بودن `16/16` پروکسی ۴۸۰p در Media Pool، ۴) سطح صدای موسیقی تیزر (`-24.5 dB` استریو به‌جای `0 dB` خام)، ۵) وجود زیرنویس تک‌خطی فارسی همگام‌شده در `Subtitles`، و ۶) بکاپ `.drp` در `03_project/davinci/`.
    - **تنظیمات ثابت FilmCraft (`preferences.json` از طریق `--apply-prefs`):**
      - `media.enableProxies: true` و `media.hardwareDecoding: true`
      - `memory.frameCacheMb: 320` (بازهٔ بهینهٔ `256–384 MB` به‌جای `768 MB`)
      - `playback.draftDecode: true` و `playback.hardwareDecoding: "auto"`
      - `projectPanel.thumbnails: false`
    - **چک‌لیست رابط کاربری و سیستم (یادآوری ثابت هنگام تحویل):**
      1. در منوی آچار تایم‌لاین: خاموش‌کردن **Show Video Thumbnails** (و در صورت نیاز موقتاً **Show Audio Waveforms**).
      2. در **Program Monitor**: قرار دادن رزولوشن پخش روی **`1/4`**.
      3. پیش از بازکردن پروژه روی سیستم ۱۶ گیگابایتی: بستن برنامه‌های سنگین پس‌زمینه (Whisper، DaVinci Resolve، تب‌های اضافی مرورگر).
      4. اقدام کمکی ویندوز: نصب **HEVC Video Extensions** برای انتقال دیکد `Cam2` به سخت‌افزار (همراه با پروکسی الزامی برای `4K`).

---

## دستورات پرکاربرد (`Quick Start`)

```powershell
# ۱) همگام‌سازی دوقلوی FilmCraft پس از هر ذخیره (انسان یا ماشین، ~0.04s)
python shared/scripts/fcproj_twin.py sync --fcproj "<episode>/03_project/<ep>.fcproj"

# ۲) ساخت و اتصال خودکار پروکسی سبک 480p H.264 8-bit + بهینه‌سازی تنظیمات رم/پخش FilmCraft
python bistoori/video/scripts/build_proxies.py --fcproj "<prj.fcproj>" --scope all --workers 2 --apply-prefs --frame-cache-mb 320

# ۳) کالیبراسیون غیرمخرب قاب‌بندی استاندارد همهٔ دوربین‌ها + رندر شیت تایید قانون یک‌سوم
python bistoori/video/scripts/reframe_multicam.py --fcproj "<prj.fcproj>" --profile "<framing_profile.json>" --verify-dir "<verify_dir>"

# ۴) تبدیل گفتار به متن ۳-سطحی (TinyASR -> Active AI -> Whisper) و تولید raw_transcript.json تک‌خطی و شناسنامه‌دار
python bistoori/video/scripts/transcribe_bistoori.py --scriptivox-map "<scriptivox_map.json>" --out-dir "<04_transcripts>"
# (یا در صورت ورود به لایهٔ ۲ و ادغام چانک‌های ترنسکرایب بومی هوش مصنوعی:)
python bistoori/video/scripts/assemble_native_subs.py --manifest "<chunks_manifest.json>" --scriptivox-map "<scriptivox_map.json>" --out-raw-tx "<raw_tx.json>" --out-readable "<readable.txt>" --max-chars 44

# ۵) بازنگاشت خودکار زیرنویس تک‌خطی به تایم‌لاین زنده پس از کات/جابه‌جایی + ایمپورت در FilmCraft
python bistoori/video/scripts/build_teaser_and_subs.py --fcproj "<prj.fcproj>" --raw-tx "<raw_tx.json>" --out-srt "<live.srt>" --import-captions

# ۶) تبدیل مولتی‌کمرای زنده به DaVinci Resolve Studio (FCPXML 1.9 + کل ترک‌های صوتی + بکاپ .drp)
python bistoori/video/scripts/fcproj_to_resolve_multicam.py --fcproj "<prj.fcproj>" --out-xml "<03_project/davinci/ep_multicam.fcpxml>" --drp-out "<03_project/davinci/ep.drp>"

# ۷) ساخت گرافیک تایتل گلیچ افقی تیزر + LUT مافیایی/نئونوآر + SFX گلیچ + موسیقی داک‌شدهٔ استریو
python bistoori/video/scripts/build_teaser_noir_lut.py
python bistoori/video/scripts/build_teaser_glitch_sfx.py
python bistoori/video/scripts/build_teaser_title.py --episode "اپیزود <عدد>" --guest "<نام مهمان>" --title "<مقام پزشکی>" --out-1080p "<02_assets/ep_teaser_typo_1080p.png>" --out-glitch-mov "<02_assets/ep_teaser_typo_glitch_1080p.mov>"
python bistoori/video/scripts/build_teaser_music.py --track "bistoori/video/assets_local/music/<track>" --plan "<scratch/teaser_plan.json>" --out "<02_assets/teaser_music.wav>"

# ۸) اصلاح صدای ۱۰۰٪ غیرمخرب در Resolve Studio (Voice Isolation + Dialogue Leveler + رندر آزمایشی WAV)
python bistoori/video/scripts/polish_resolve_audio.py --host-vi 76 --guest-vi 36 --host-vol-delta -1.5 --guest-vol-delta 0.0 --host-dl-out 4.2 --guest-dl-out 2.6 --verify-dir "<verify_dir>" --tag final

# ۹) اتصال و قطع MCP داوینچی (On-Demand)
& "C:\Users\shkh\AppData\Local\davinci-resolve-mcp\venv\Scripts\python.exe" "C:\Users\shkh\AppData\Local\davinci-resolve-mcp\scripts\doctor.py"
agy mcp enable "davinci-resolve"
# (پس از پایان کار:) agy mcp disable "davinci-resolve"

# ۱۰) دروازهٔ تأیید یک‌بارهٔ کالرگریدینگ + برنامهٔ ضدتکرار (پیش از فاز ۴ رنگ)
python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"
python shared/scripts/color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision accept|decline --scope technical_match|full_look --nle resolve --project-type multicam_interview --protected "Slot1_Intro,Slot3_Titraj,Slot5_Outro,V2_Watermark,V3_Teaser_Title"
python shared/scripts/color_grading_gate.py plan --episode-dir "<EPISODE_DIR>" --camera-count 3

# ۱۱) پیدا کردن جای زندهٔ هر ثانیه از هر فایل خام یا تشخیص منبع هر لحظهٔ تایم‌لاین
python shared/scripts/fcproj_twin.py where --fcproj "<prj.fcproj>" --file "20261114_092643" --raw-s 120.5
python shared/scripts/fcproj_twin.py source-at --fcproj "<prj.fcproj>" --live-s 300.0
```
