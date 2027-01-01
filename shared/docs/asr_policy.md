# سیاست سراسری تبدیل گفتار به متن (ASR) در همهٔ پروژه‌های Editor_47 (`shared/docs/asr_policy.md`)

> **دامنهٔ اجرا (الزامی و همگانی):** تمام پروژه‌های فعلی و آیندهٔ `Editor_47` — شامل **بیستوری تصویری (`bistoori/video/`)**، **بیستوری صوتی (`bistoori/`)**، **بیستوری پلاس (`bistoori plus/`)**، **سپنج (`sepanj/podcast/` و `sepanj/video/`)**، **ریلز آتیه آنلاین (`atiye/reels/`)**، **ریلز صوتی (`reels/voice_type_1/`)** و هر پروژهٔ جدید.
> **ابزار واحد اجرا:** [`shared/scripts/asr_transcribe.py`](../scripts/asr_transcribe.py) · **پکیج لایهٔ اول:** [`packages/tinyasr/`](../../packages/tinyasr/README.md)

---

## ۱. زنجیرهٔ الزامی ۳-سطحی تبدیل گفتار به متن (3-Tier ASR Fallback Chain)

در **تمام** پروژه‌های Editor_47، هرگاه نیاز به تبدیل گفتار به متن (ترنسکرایب، تولید زیرنویس `.srt`، استخراج تایم‌کد کلمات، یا پر کردن دوقلوی صوتی `media_twin.py`) وجود داشته باشد، **همیشه دقیقاً به همین ترتیب** عمل می‌شود و هر لایه فقط در صورت ناتوانی/خطای لایهٔ قبلی وارد کار می‌شود:

| اولویت (Tier) | موتور / روش | محل و ماهیت | چه زمانی سراغ سطح بعدی می‌رویم؟ |
|---|---|---|---|
| **۱ — پیش‌فرض همهٔ پروژه‌ها** | **TinyASR** (تلگرام، INT4) | [`packages/tinyasr/`](../../packages/tinyasr/README.md) — آفلاین، فوق‌سریع، ~۴۶ MB رم، مدل فارسی `fa` (FLEURS WER 5.5%) و دوزبانه `en-fa`، تایم‌استمپ کلمه‌ای + نقطه‌گذاری + Silero VAD + Context Biasing | اگر نصب/مدل آماده نباشد، زبان پشتیبانی نشود، خطای اجرا/تایم‌اوت رخ دهد، یا خروجی خالی/معیوب باشد |
| **۲ — پشتیبان اول** | **مدل هوش مصنوعی فعال** *(Active AI Model)* | همان هوش مصنوعی که کاربر در لحظه با آن کار می‌کند (مثلاً **Antigravity** با `read_file` مستقیم صوت روی چانک‌های `≤ 8` دقیقه، یا هر مدل چندرسانه‌ای فعال دیگر) | اگر مدل فعال قابلیت شنیدار بومی صوت نداشته باشد، به سقف توکن/حجم یا خطا بخورد، یا محیط کاملاً غیرتعاملی/اسکریپتی باشد |
| **۳ — پشتیبان نهایی** | **Whisper** (محلی) | `whisper.cpp` (با CUDA یا CPU، مثلاً `whisper-cli.exe` + `ggml-large-v3-turbo-q5_0.bin` از `WHISPER_CPP_DIR` یا `~/.cache/whisper_cpp_cuda`)، یا `faster-whisper` / `whisper` CLI | اگر هر سه لایه شکست بخورند، اجرای ابزار متوقف و گزارش کامل هر سه تلاش (`attempts`) به کاربر اعلام می‌شود |

---

## ۲. قوانین عملیاتی همراه با زنجیرهٔ ASR

1. **ادغام با اصل «هر فایل فقط یک‌بار گوش داده شود» (`media_twin.py`):**
   - پیش از اجرای ASR روی فایل‌های یک اپیزود، وضعیت `media_twin.py status` چک شود؛ اگر فایل `SKIP_LISTEN` بود و ترنسکریپت معتبر داشت، دوباره ترنسکرایب نشود.
   - پس از پایان موفق هر لایه (TinyASR / AI / Whisper)، با آرگومان `--episode "<ep_dir>"` یا `media_twin.py import-srt` نتیجه در دوقلوی JSON فایل ثبت شود.
2. **ثبت شفاف موتورِ استفاده‌شده:**
   - هر خروجی JSON تولیدشده توسط `shared/scripts/asr_transcribe.py` فیلدهای `engine` (`tinyasr` / `ai` / `whisper`)، `tier` (`1` / `2` / `3`) و تاریخچهٔ تلاش‌ها (`attempts`) را ثبت می‌کند تا همیشه مشخص باشد کدام سطح کار را انجام داده و در صورت افت به سطح بعدی دلیلش چه بوده است.
3. **بهره‌گیری از Context Biasing برای دقت اسامی خاص:**
   - در لایهٔ ۱ (`TinyASR`) با `--context-title` و `--context-desc` (و در لایهٔ ۳ `Whisper` با initial prompt) نام اپیزود، مجری، مهمان و اصطلاحات تخصصی پروژه پاس داده شود تا غلط‌های املایی اسامی خاص به حداقل برسد.
4. **رسم‌الخط فارسی و قانون تک‌خطی زیرنویس:**
   - خروجی فارسی به‌طور پیش‌فرض نرمال‌سازی می‌شود (`ی`/`ک` فارسی، ارقام `۰–۹`، نیم‌فاصلهٔ دقیق).
   - برای پروژه‌هایی با قانون تک‌خطی مطلق (`atiye/reels/` و `bistoori/video/`) پرچم `--single-line --max-chars 42` به‌همراه اعتبارسنج `shared/scripts/srt_validator.py` اجرا می‌شود.
5. **عدم دست‌کاری فایل‌های خام:**
   - تمام فایل‌های صوتی/ویدیویی ورودی فقط به‌صورت Read-Only خوانده می‌شوند؛ تمام خروجی‌ها در پوشهٔ کاری (`scratch/`، `04_transcripts/` یا کنار فایل طبق `check_reels_srt.py --resolve-output`) نوشته می‌شوند.

---

## ۳. دستورهای استاندارد (`Quick Start`)

```powershell
# ۱) بررسی آمادگی هر ۳ لایهٔ ASR روی سیستم فعلی
python shared/scripts/asr_transcribe.py status

# ۲) اجرای خودکار زنجیرهٔ ۳-سطحی (پیش‌فرض: TinyASR -> Active AI Model -> Whisper)
python shared/scripts/asr_transcribe.py transcribe "<input.mp3>" --lang fa --out-json "<out.json>" --out-srt "<out.srt>"

# ۳) اجرا با Context Biasing (نام پادکست، مجری و مهمان) + ثبت خودکار در media_twin
python shared/scripts/asr_transcribe.py transcribe "<input.mp3>" --lang fa --context-title "پادکست بیستوری، دکتر سیامک شایان" --out-json "<out.json>" --out-srt "<out.srt>" --episode "<ep_dir>"

# ۴) حالت غیرتعاملی یا وقتی مدل هوش مصنوعی فعال شنیدار صوت ندارد (اگر TinyASR نتوانست، مستقیم سراغ Whisper می‌رود)
python shared/scripts/asr_transcribe.py transcribe "<input.mp3>" --lang fa --ai-unavailable --out-json "<out.json>" --out-srt "<out.srt>"

# ۵) تست آفلاین منطق زنجیرهٔ ۳-سطحی
python shared/scripts/asr_transcribe.py --selftest
```

### رفتار کد خروج `20` (`NEEDS_AI_TIER2`)
اگر لایهٔ ۱ (`TinyASR`) شکست بخورد و پرچم `--ai-unavailable` نداده باشید، `asr_transcribe.py` با کد خروج `20` و خروجی JSON با `"status": "NEEDS_AI_TIER2"` به ایجنت هوش مصنوعی فعال (مثل Antigravity) اعلام می‌کند که نوبت **لایهٔ ۲ (ترنسکرایب مستقیم توسط خود مدل هوش مصنوعی)** است (و در صورت دادن `--ai-chunks-dir`، فایل‌های طولانی را خودکار به چانک‌های `≤ 8` دقیقه‌ای آماده می‌کند). اگر مدل هوش مصنوعی فعال هم نتواند صوت را بخواند یا به محدودیت بخورد، دستور با `--ai-unavailable` تکرار می‌شود تا **لایهٔ ۳ (`Whisper`)** وارد عمل شود.
