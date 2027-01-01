# بخش عمومی و مشترک مخزن (`shared/`)

این پوشه محل نگهداری **ابزارها، قوانین پایه، اسکریپت‌های پورتابل و دارایی‌های عمومی** است که در چند پروژه و تمپلیت مختلف (مانند `atiye/reels/` و پروژه‌های آینده) به‌صورت مشترک استفاده می‌شوند تا تمپلیت‌های مخزن از هم واگرا نشوند و کد تکراری ساخته نشود.

---

## مرز دقیق میان `shared/` و `<project>/<medium>/assets/`

| نوع فایل | مسیر صحیح | مثال |
|---|---|---|
| ابزارهای مشترک بین چند پروژه (حفاظت فایل خام، کشف ابزارهای سیستم، اعتبارسنج `.srt`، ابزارهای مشترک رندر/FFmpeg) | `shared/scripts/` | `raw_guard.py`، `env_config.py`، `srt_validator.py` |
| فونت‌ها، استانداردها یا المان‌های عمومی قابل استفاده در همهٔ پروژه‌ها (`< 15 MB`) | `shared/assets/` | فونت استاندارد `Vazirmatn` و… در آینده |
| مستندات عمومی یا الگوهای مشترک ساختاری | `shared/` | همین فایل و راهنماهای مشترک |
| رجیستری عمومی کانال‌ها و نگاشت پروژه ← کانال (فقط متادیتای عمومی، بدون راز) | `shared/channels/` و `shared/scripts/channels.py` | `shared/channels/registry.json` (رازها فقط در `channels_local/<platform>/<channel-id>/` ایگنور) |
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
5. **`upstream_check.py`**: رصد ریپازیتوری‌ها و کتابخانه‌های بالا‌دستی ثبت‌شده در [`docs/upstream-libraries/`](../docs/upstream-libraries/README.md) — مقایسهٔ commit/نسخه/کالکشن‌های skills و effects با baseline گیت (`--update-baseline` فقط بعد از بازبینی). قانون: [docs/upstream-libraries/README.md](../docs/upstream-libraries/README.md) و بخش ۵ [AGENTS.md](../AGENTS.md)
   ```powershell
   python shared/scripts/upstream_check.py --selftest
   python shared/scripts/upstream_check.py
   python shared/scripts/upstream_check.py --repo opus-motion-library --json
   ```
6. **`pkg.py`**: رجیستری پکیج‌های عمومی [`packages/`](../packages/README.md) و اتصالات سرویس‌های بیرونی [`connections/`](../connections/README.md) — فهرست/جست‌وجوی وظیفه‌محور (فارسی/انگلیسی با نرمال‌سازی نیم‌فاصله؛ خروجی هر بخش جدا و `--section` برای محدودکردن)، نمایش manifest، نصب runtime فقط در پوشهٔ ایگنور `*_local/` (دو نوع `python-pip` و `github-release-binary` با SHA-256 پین‌شده؛ برای هر دو بخش `packages/` و `connections/`) و اجرای entrypoint. قانون: [packages/README.md](../packages/README.md)، [connections/README.md](../connections/README.md) و بخش‌های ۶ و ۷ [AGENTS.md](../AGENTS.md)
   ```powershell
   python shared/scripts/pkg.py --selftest
   python shared/scripts/pkg.py list
   python shared/scripts/pkg.py list --section connections
   python shared/scripts/pkg.py search "دانلود ویدیو"
   python shared/scripts/pkg.py install yt-dlp
   python shared/scripts/pkg.py run yt-dlp --version
   python shared/scripts/pkg.py install youtube
   python shared/scripts/pkg.py run youtube -version
   python shared/scripts/pkg.py install telegram
   python shared/scripts/pkg.py run telegram --version
   ```
7. **`channels.py`**: رجیستری کانال‌ها و نگاشت «پروژه ← کانال» در [`shared/channels/registry.json`](../channels/registry.json) (فقط متادیتای عمومی؛ هیچ راز/توکنی در آن نیست). اعتبارنامهٔ OAuth هر کانال (رازها/توکن‌ها) فقط در `channels_local/<platform>/<channel-id>/` (ایگنور با `**/*_local/`) نگهداری می‌شود؛ اتصال `connections/youtube` با `--channel` یا مسیر پروژه کانال را تشخیص می‌دهد، `private_only` را اعمال می‌کند (فقط `private` بدون `publishAt`) و `channelId` خروجی را با رجیستری تطبیق می‌دهد. راهنما: [`connections/youtube/README.md`](../connections/youtube/README.md)
   ```powershell
   python shared/scripts/channels.py --selftest
   python shared/scripts/channels.py list
   python shared/scripts/channels.py resolve --project "sepanj/video" --json
   python shared/scripts/channels.py check
   ```
8. **`speech_mono_audit.py`**: بازرس مشترک تفکیک استریو/مونو برای **بیستوری، بیستوری پلاس، سپنج و همهٔ پروژه‌های آینده** — ممیزی مونو بودن لاین‌های گفتار (تشخیص استریوی یک‌طرفه `|L-R| > 3 dB` و مشکل فاز `corr < 0.45`) **به‌همراه گیت اجباری استریو بودن ۲کانالهٔ واقعی تمام لاین‌های موسیقی** (`Music`، `Titraj Music`، `Outro Music`…) برای حفظ استریو ایمیجینگ و فضاسازی:
   ```powershell
   python shared/scripts/speech_mono_audit.py --selftest
   python shared/scripts/speech_mono_audit.py --files "<voice1>" "<voice2>"
   python shared/scripts/speech_mono_audit.py --scraft "<project.scraft>"
   ```
9. **`music_bed_level.py`**: محاسبه‌گر سریع و صفر-توکن (`~0.2s`) بلندی **موسیقی مستقل و موسیقی زیر صدا** (LUFS، RMS، True Peak و چک ۲کانالهٔ استریو روی برش فعال `[start..end]`) و تولید دقیق `clip.gain` غیرمخرب برای حالت‌های `standalone` (`-17.5 LUFS`)، `sparse` (`-32 LUFS`)، `standard` (`-34 LUFS`) و `dense` (`-37 LUFS`) با پشتیبانی از `--sidechain-duck-db`. مرجع استاندارد: [docs/audio_standards.md](docs/audio_standards.md)
   ```powershell
   python shared/scripts/music_bed_level.py --selftest
   python shared/scripts/music_bed_level.py --file "<song.mp3>" --start 0 --end 147.6 --mode sparse --sidechain-duck-db 5.0
   ```
10. **`snap_cut.py`** (`v1.1`): اسنپ خودکار لبه‌های برش گفتار به درهٔ سکوت واقعی با **فیلتر میان‌گذر گفتار (`280–3600 Hz`) + نرخ عبور از صفر (`ZCR`)** برای محافظت از صامت‌های بی‌واک فارسی (`ح/س/ش/ف/ت/ک`) حتی در ضبط‌های پرنویز (`~0.04s`).
11. **`media_twin.py`**: موتور **«هر فایل فقط یک‌بار گوش داده شود»** — ساخت و کش دوقلوی JSON برای هر فایل صوتی (`scratch/media_profiles/<stem>_<sha8>.json`) شامل مشخصات DSP، جزایر گفتار/سکوت، ترنسکریپت (`import-srt`/`annotate`)، نقل‌قول‌های اسنپ‌شده، داده‌های `music_analyzer` و وضعیت `SKIP_LISTEN`.
12. **`scraft_twin.py`**: دوقلوی زندهٔ تایم‌لاین SoundCraft (`scratch/project_twin.json` در `~0.05s`) — نقشهٔ کامل تکه‌تکه‌شدن `raw ↔ live` و برش‌های داخلی برای هر فایل + ثبت خودکار تغییرات دستی کاربر (`actor="human"` + تولید `human_state.json` و گزینهٔ `--sync-durable-state`) در کنار تغییرات ماشین (`actor="ai"`).
13. **`smart_bounce.py`**: بانس پنجره‌ای سریع (`~4s` به‌جای بانس کامل ۸۰ دقیقه‌ای) فقط `±8s` حول نقاط تغییرکرده (`--from-last-diff` / `--points`) در یک فایل واحد `audit_reel.mp3`.
14. **`scraft_ops.py`**: عملیات جراحی بدون آسیب روی `.scraft` (`inspect`، `apply-preset`، `reorder-units`، `audit-lufs`) با حفظ ۱۰۰٪ ادیت‌های دستی و تزریق خودکار پریست [`shared/assets/presets/fabfilter_promb_titraj_sc.json`](assets/presets/fabfilter_promb_titraj_sc.json).
15. **`contact_sheet.py` + `remotion_runner.py`**: موتور مشترک رندر چانکی Remotion/FFmpeg، تأیید تعداد فریم `ffprobe` (مقاوم به خطای کاذب `UV_HANDLE_CLOSING` ویندوز/Node 24) و ترکیب فریم‌های تست ویدیو/ریلز در **یک تصویر شبکهٔ برچسب‌دار** (`verify_contact_sheet.jpg`) برای سپنج ویدیویی، ریلز تیپ ۱ و فاز ۲ آتیه آنلاین.
16. **`pacing_polish.py`** (`C3.2` / `C4.2`): فشرده‌سازی مکث‌های درون‌جمله‌ای (`0.50..1.09s`) و تضعیف بدون شیفت نفس‌های تیز (`-12 dB`) در `< 0.5s` با **محافظت خودکار از بازه‌های `poem`/`singing`** ثبت‌شده در `media_twin`.
17. **`edit_learning.py`** (`A4.3` فاز ۱): موتور مشترک چرخهٔ یادگیری از اختلاف ادیت انسان و ماشین روی پایهٔ `scraft_twin.py` (`record-ai`، `check` با سیاست پرسش یک‌باره، `dismiss`، `classify` ساختاری ۶دسته‌ای بدون تغییر خودکار پروفایل‌ها).
18. **هستهٔ تک‌مرجعی پادکست (`N ≥ 2` لاین هم‌زمان + سولو — مشترک بین سپنج، بیستوری و بیستوری پلاس):** `ep_init.py`، `strip_bleed.py`، `verify_episode.py`، `sync_timecodes.py`، `level_project.py`، `scan_fillers.py` (مجهز به `--batch-dir`)، `filler_profiles.json`، `music_analyzer.py` (متصل به `music_bed_level` و `media_twin`)، `prepare_asset.py`، `sync_dsp.py` و `project_diff.py` — با شیم ۵خطی در پوشهٔ `scripts/` ماژول‌ها (و `raw_guard.py` واحد روی هر ۵ ماژول صوتی و ویدیویی).
19. **`asr_transcribe.py`**: اجراکنندهٔ سراسری ۳-سطحی تبدیل گفتار به متن برای **تمام** پروژه‌های Editor_47 با ترتیب دائمی **`1. TinyASR (packages/tinyasr) → 2. Active AI Model (مثل Antigravity) → 3. Whisper (محلی)`**، خروجی استاندارد JSON/SRT تک‌خطی فارسی، Context Biasing و ادغام خودکار با `media_twin.py`. مرجع: [docs/asr_policy.md](docs/asr_policy.md)
    ```powershell
    python shared/scripts/asr_transcribe.py --selftest
    python shared/scripts/asr_transcribe.py status
    python shared/scripts/asr_transcribe.py transcribe "<input.mp3>" --lang fa --out-json "<out.json>" --out-srt "<out.srt>"
    ```

20. **`color_grading_gate.py`**: دروازهٔ اجباری تأیید یک‌باره (`Opt-In Gate`)، برنامه‌ریز ضدتکرار (`plan`)، کش فرادادهٔ `ffprobe` با بازاستفاده از `_raw_manifest.json` (`intake`)، نمونه‌برداری ۵-فریمی در یک کانتکت‌شیت واحد (`sample-frames`)، و مدیریت `color_state.json` نسخه‌دار (قفل خوش‌بینانه، checkpoint، QC با توقف اجباری پس از ۲ شکست و rollback) برای تمام پروژه‌های تصویری. مرجع: [docs/color_grading_policy.md](docs/color_grading_policy.md) · پکیج: [`packages/color-grading/`](../packages/color-grading/README.md)
    ```powershell
    python shared/scripts/color_grading_gate.py --selftest
    python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"
    python shared/scripts/color_grading_gate.py plan --episode-dir "<EPISODE_DIR>" --camera-count 3
    ```

---

## طرح‌ها و اسناد پایه

- **[docs/color_grading_policy.md](docs/color_grading_policy.md)** — ✅ **پیاده‌سازی‌شده (`shared/scripts/color_grading_gate.py` + `packages/color-grading/`).** سیاست سراسری کالرگریدینگ اختیاری (Opt-In یک‌باره در همهٔ پروژه‌های تصویری)، ماتریس کاربردپذیری پروژه‌ها، پل ضددوباره‌کاری (بازاستفاده از `raw_guard`/`ffprobe`/پروکسی/`contact_sheet`) و بارگذاری تنبل ۱۰ مرجع ماژولار.

- **[docs/asr_policy.md](docs/asr_policy.md)** — ✅ **پیاده‌سازی‌شده (`shared/scripts/asr_transcribe.py`).** سیاست سراسری ۳-سطحی تبدیل گفتار به متن برای همهٔ پروژه‌های Editor_47: **`1. TinyASR → 2. Active AI Model → 3. Whisper`** با قرارداد fallback، نرمال‌سازی فارسی و اتصال به `media_twin.py`.
- **[docs/audio_standards.md](docs/audio_standards.md)** — ✅ **پیاده‌سازی‌شده.** استاندارد کلان استریوبودن ۲کانالهٔ واقعی همهٔ لاین‌های موسیقی، جدول استاندارد جهانی LUFS و RMS برای موسیقی زیر صدا (`sparse`/`standard`/`dense`/`standalone`) و روش کنترل صفر-توکن با `music_bed_level.py` و `speech_mono_audit.py`.
- **[docs/json_twin_protocol.md](docs/json_twin_protocol.md)** — ✅ **پیاده‌سازی‌شده.** پروتکل «هر فایل فقط یک‌بار گوش داده شود» (`media_twin.py`)، دوقلوی زندهٔ SoundCraft (`scraft_twin.py`)، جراحی بدون آسیب (`scraft_ops.py`)، اسنپ لبه (`snap_cut.py`)، بانس پنجره‌ای (`smart_bounce.py`) و پریست `FabFilter Pro-MB`.
- **[docs/project_state_protocol.md](docs/project_state_protocol.md)** — ✅ **پیاده‌سازی‌شده.** پروتکل `docs/state/<episode>/state.json` + `STATE.md`، قرارداد سه‌حالتهٔ `missing`/`fresh`/`changed` و قاعدهٔ «اول state، بعد تحلیل».
- **[docs/soundcraft_cli_notes.md](docs/soundcraft_cli_notes.md)** — ✅ **پیاده‌سازی‌شده.** رفتارهای تأییدشده و خطاهای تکرارشوندهٔ SoundCraft CLI + قاعدهٔ توقف پس از دو خطا.
- **[docs/edit_learning_loop.md](docs/edit_learning_loop.md)** — ✅ **فاز ۱ پیاده‌سازی‌شده (`shared/scripts/edit_learning.py`).** ثبت رویدادهای ماشین/انسان، آرشیو بیس‌لاین‌ها، تشخیص `pending_review` با پرسش یک‌باره و دسته‌بندی ساختاری ۶گانه روی پایهٔ `scraft_twin.py` (بدون تغییر خودکار کد یا پروفایل).
