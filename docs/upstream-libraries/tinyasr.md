# بازبینی کتابخانه و مدل‌های `TinyASR` (`dkaraush/tinyasr` + `TelegramMessenger/TinyASR`)

> **اسنپ‌شات:** 2026-12-29 · **وضعیت ادغام:** ✅ `integrated` در [`packages/tinyasr/`](../../packages/tinyasr/README.md) و [`shared/scripts/asr_transcribe.py`](../../shared/scripts/asr_transcribe.py) · **دسته:** `audio-speech-music`
>
> **مخزن کد (GitHub):** [dkaraush/tinyasr](https://github.com/dkaraush/tinyasr) · **مجوز:** `GPL-3.0-or-later` · **زبان:** Rust (Edition 2024، بدون وابستگی بیرونی) · **شاخهٔ پیش‌فرض:** `main` · **Commit مبنا:** `39021c5372` (2026-12-23) · ~۳٫۱k★
> **مخزن مدل‌ها (HuggingFace):** [TelegramMessenger/TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) · **مجوز:** `GPL-3.0-or-later` · **Revision مبنا:** `7a22af6ecb` (2026-12-23)

## ۱) این کتابخانه چیست؟

**TinyASR** موتور سبک، آفلاین و متن‌باز تبدیل گفتار به متن (ASR) منتشرشده از اکوسیستم **تلگرام** است که برای اجرای فوق‌سریع روی دستگاه‌های معمولی (بدون نیاز به GPU یا سرور ابری) با مدل‌های کوانتیزهٔ **INT4** (~۳۰ تا ۳۸ مگابایت به ازای هر زبان و مصرف رم ~۴۰ تا ۴۶ مگابایت) ساخته شده است.

### قابلیت‌های کلیدی و بنچمارک فارسی

- **دقت بسیار بالای فارسی (`fa.tzf.gz` — ۳۵٫۸ MiB gz):** طبق بنچمارک رسمی مخزن، روی **FLEURS فارسی WER 5.5% / CER 1.9%** و روی **Common Voice 17 فارسی WER 11.7% / CER 3.1%**؛ به‌همراه پک دوزبانهٔ انگلیسی-فارسی **`en-fa.tzf.gz`** (~۳۰٫۱ MiB gz).
- **معماری صفر-وابستگی Rust با هسته‌های SIMD:** پشتیبانی بومی `x86_64` (AVX-512 VNNI / AVX2 / AVX)، ARM NEON و WebAssembly؛ مصرف رم ثابت ~۲ تا ۳ مگابایت برای بافر صوت حتی روی پادکست‌های چندساعته (sliding window).
- **خروجی آمادهٔ زیرنویس و تدوین:** تایم‌استمپ دقیق در سطح کلمه (`Word { text, start, end, join }`)، نقطه‌گذاری خودکار، **Silero VAD** توکار (MIT)، پاراگراف‌بندی خودکار با **`tinypar`** (~۷۰۰ KB)، تشخیص زبان گفتاری ۷۸ زبانه با **`tinylid`** (~۴ MiB) و **Context Biasing** برای هدایت beam search روی اسامی خاص (مثل نام مجری، مهمان و اصطلاحات اپیزود).
- **اولویت اول ASR در Editor_47:** طبق [`shared/docs/asr_policy.md`](../../shared/docs/asr_policy.md)، در تمام پروژه‌های Editor_47 ترتیب دائمی تبدیل گفتار به متن به‌صورت **`1. TinyASR` ← `2. Active AI Model (مثل Antigravity)` ← `3. Whisper`** تعریف شده است.

## ۲) محدودیت‌ها و ریسک‌ها

- **مجوز `GPL-3.0-or-later`:** هم کتابخانهٔ `dkaraush/tinyasr` و هم مدل‌های `TelegramMessenger/TinyASR` تحت GPL-3.0-or-later منتشر شده‌اند (دیتاست آموزشی YODAS v3 تحت CC BY 3.0 و Silero VAD تحت MIT). در Editor_47، wrapper بومی `packages/tinyasr/native_cli/main.rs` نیز تحت همین مجوز است و سایر اسکریپت‌ها صرفاً از طریق فراخوانی subprocess (`pkg.py run tinyasr ...`) با آن تبادل JSON/SRT دارند؛ هیچ کدی از TinyASR وارد باینری‌های غیر-GPL نشده و فایل‌های بیلد/مدل در `runtime_local/` (ایگنور) می‌مانند.
- **نیازمندی بیلد نیتیو روی ویندوز:** بستهٔ غیررسمی PyPI `tinyasr` ویل ویندوز ندارد و متادیتای ناقص دارد؛ بنابراین در Editor_47 مستقیماً سورس رسمی `dkaraush/tinyasr` دانلود و یک CLI سبک بدون وابستگی (`tinyasr-cli.exe`) با `cargo` در `runtime_local/` کامپایل می‌شود (پیش‌نیاز بیلد اولیه: `rustc`/`cargo` با پشتیبانی Rust Edition 2024 + `ffmpeg` برای استریم همهٔ فرمت‌های صوتی/تصویری).
- **قانون تک‌زبانه در نسخهٔ API v10:** از commit `39021c5372` به بعد، هر نشست/فایل باید دقیقاً یک کد زبان (`fa` یا `en` و…) بگیرد و لیست چندزبانه رد می‌شود؛ برای تشخیص خودکار زبان ابتدا `tinylid` (`detect-lang` یا `--lang auto`) اجرا می‌شود.
- **دروازهٔ فارسی/RTL:** مدل `fa` مستقیماً خروجی UTF-8 فارسی (همراه با نقطه‌گذاری و تایم‌استمپ کلمه‌ای) تولید می‌کند. لایهٔ پایتون `packages/tinyasr/run.py` و `shared/scripts/asr_transcribe.py` نرمال‌سازی فارسی (تبدیل `ي`/`ك`/`ة` به `ی`/`ک`/`ه`، ارقام فارسی `۰–۹`، نیم‌فاصلهٔ دقیق و تک‌خطی‌سازی `.srt`) را اعمال و روی فایل واقعی فارسی پروژه تست می‌کنند.

## ۳) مسیر ادغام انتخاب‌شده (پیاده‌سازی‌شده)

1. **پکیج عمومی در [`packages/tinyasr/`](../../packages/tinyasr/README.md):**
   - `package.json`: `kind: "tool"`، `license: "GPL-3.0-or-later"`، `upstreamId: "tinyasr"`، `runtime.type = "package-installer"` با `install.py` و هدف ایگنور `runtime_local`.
   - `native_cli/main.rs`: CLI نیتیو Rust بدون وابستگی بیرونی (فقط `std` + `tinyasr`) که PCM خام `16kHz mono f32le` را از `stdin` استریم می‌کند و خروجی UTF-8 JSON (`text`, `segments`, `words`, `elapsed_s`, `rtf`) تولید می‌کند + زیرفرمان‌های `detect-lang` و `inspect-model`.
   - `install.py`: دانلود tarball پین‌شدهٔ `dkaraush/tinyasr`، کامپایل release `tinyasr-cli`، و دانلود + استخراج `.gz` مدل‌های رسمی `fa.tzf`، `en-fa.tzf`، `silero_vad.onnx`، `tinypar.tpar` و `tinylid.bin` در `runtime_local/`.
   - `run.py`: تبدیل استریمی هر فایل صوتی/تصویری با `ffmpeg` به `tinyasr-cli`، نرمال‌سازی فارسی، ساخت `.srt` تک‌خطی، Context Biasing و مدیریت مدل‌ها (`status`, `models`, `download-model`, `detect-lang`, `transcribe`, `--selftest`).
2. **اجراکنندهٔ سراسری ۳-سطحی در [`shared/scripts/asr_transcribe.py`](../../shared/scripts/asr_transcribe.py):**
   - پیاده‌سازی سیاست [`shared/docs/asr_policy.md`](../../shared/docs/asr_policy.md): اول **TinyASR**، در صورت ناتوانی **مدل هوش مصنوعی فعال (Active AI Model)** و در نهایت **Whisper** محلی (`whisper.cpp` / `faster-whisper`).

## ۴) چه چیزی را رصد می‌کنیم؟

در [`upstreams.json`](upstreams.json) دو ورودی ثبت شده است:
- **`tinyasr` (GitHub — `dkaraush/tinyasr`):** رصد commit شاخهٔ `main`، فایل `Cargo.toml` (`version_regex`)، هدرهای `include/tinyasr.h` و `include/tinylid.h`، `LICENSE` و `README.md`.
- **`tinyasr-models` (HuggingFace — `TelegramMessenger/TinyASR`):** رصد `sha` نسخهٔ مخزن مدل‌های INT4.

```powershell
python shared/scripts/upstream_check.py --repo tinyasr
python shared/scripts/upstream_check.py --repo tinyasr-models
# پس از بررسی تغییرات و به‌روزرسانی پین commit/revision در packages/tinyasr/install.py:
python shared/scripts/upstream_check.py --update-baseline --repo tinyasr
python shared/scripts/upstream_check.py --update-baseline --repo tinyasr-models
```

## ۵) وضعیت تست در این مخزن (2026-12-29)

| بررسی | نتیجه |
|---|---|
| `python shared/scripts/pkg.py install tinyasr` | ✅ دانلود ۲۵ فایل سورس Rust (`793.9 KiB`)، کامپایل نیتیو `tinyasr-cli.exe` (`1167 KiB`) و نصب مدل‌های `fa.tzf` (`38.26 MiB`)، `en-fa.tzf` (`33.02 MiB`)، `silero_vad.onnx`، `tinypar.tpar` و `tinylid.bin` فقط در `runtime_local/` (ایگنور در گیت) |
| `python shared/scripts/pkg.py run tinyasr --selftest` | ✅ ۷ بررسی آفلاین (`PASS`) |
| `python shared/scripts/asr_transcribe.py --selftest` | ✅ ۷ بررسی آفلاین زنجیرهٔ ۳-سطحی (`TinyASR → Active AI Model → Whisper`) |
| `python shared/scripts/asr_transcribe.py status` | ✅ Tier 1 (`TinyASR`: `fa`, `en-fa`)، Tier 2 (`Active AI Model`)، Tier 3 (`Whisper`: `whisper-cli.exe` + `ggml-large-v3-turbo-q5_0.bin`) همگی `READY` |
| تست واقعی فارسی (`bistoori/assets/harf akhar bistoori siamak shayan.mp3`) | ✅ تشخیص زبان `tinylid`: `fa` (`0.9748`) · ترنسکرایب **۸۵٫۴ ثانیه گفتار فارسی در ۷٫۵۲ ثانیه روی CPU** (`RTF = 0.0881`، ~۱۱٫۴× سریع‌تر از زمان واقعی)، ۱۴۸ کلمه با نقطه‌گذاری و پاراگراف‌بندی دقیق، و `srt_validator.py`: **۰ خطا (`cues=23 | errors=0`)** |
| `python shared/scripts/upstream_check.py --repo tinyasr` / `tinyasr-models` | ✅ هر دو `UP-TO-DATE` (commit `39021c5372` و HF revision `7a22af6ecb`) |

