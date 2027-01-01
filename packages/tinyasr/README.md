# پکیج عمومی `tinyasr` (`packages/tinyasr/`)

موتور آفلاین، سبک و فوق‌سریع تبدیل گفتار به متن (**TinyASR** تلگرام — [`dkaraush/tinyasr`](https://github.com/dkaraush/tinyasr) + مدل‌های [`TelegramMessenger/TinyASR`](https://huggingface.co/TelegramMessenger/TinyASR)) با مدل‌های کوانتیزهٔ INT4 (~۳۴ مگابایت، مصرف رم ~۴۶ مگابایت، پشتیبانی ۷۵ زبان از جمله **فارسی `fa`** با WER 5.5% روی FLEURS و دوزبانهٔ **`en-fa`**).

> **جایگاه در سیاست سراسری ASR همهٔ پروژه‌های Editor_47:**
> این پکیج **اولویت ۱ (Tier 1)** در زنجیرهٔ سراسری تبدیل گفتار به متن است:
> **`1. TinyASR` ← `2. Active AI Model (مثل Antigravity)` ← `3. Whisper`**
> مرجع سیاست کامل و اجراکنندهٔ زنجیره‌ای: [`shared/docs/asr_policy.md`](../../shared/docs/asr_policy.md) و `shared/scripts/asr_transcribe.py`.

---

## ۱) نصب محلی (فقط در `runtime_local/` ایگنورشده)

پیش‌نیاز بیلد نیتیو: `cargo` / `rustc` (Rust Edition 2024) و `ffmpeg` در سیستم. هیچ باینری یا وزن مدلی وارد گیت نمی‌شود:

```powershell
# نصب کامل (دانلود سورس پین‌شده + کامپایل tinyasr-cli + دانلود مدل‌های fa، en-fa، silero_vad، tinypar، tinylid)
python shared/scripts/pkg.py install tinyasr

# بررسی نسخه و وضعیت
python shared/scripts/pkg.py run tinyasr --version
python shared/scripts/pkg.py run tinyasr status
python shared/scripts/pkg.py run tinyasr --selftest
```

---

## ۲) دستورهای پرکاربرد

```powershell
# ترنسکرایب فایل صوتی یا ویدیویی فارسی به متن + JSON + زیرنویس تک‌خطی SRT
python shared/scripts/pkg.py run tinyasr transcribe "<input.mp3>" --lang fa --out-json "<out.json>" --out-srt "<out.srt>"

# استفاده از Context Biasing برای اسامی خاص و اصطلاحات اپیزود (مثلاً مجری، مهمان، نام پادکست)
python shared/scripts/pkg.py run tinyasr transcribe "<input.mp3>" --lang fa --context-title "پادکست بیستوری، دکتر سیامک شایان" --out-srt "<out.srt>"

# ترنسکرایب با مدل دوزبانه انگلیسی-فارسی (یا تشخیص خودکار زبان با tinylid)
python shared/scripts/pkg.py run tinyasr transcribe "<input.mp3>" --lang fa --model en-fa
python shared/scripts/pkg.py run tinyasr transcribe "<input.mp3>" --lang auto

# تشخیص زبان گفتار (با حذف خودکار موسیقی/سکوت توسط Silero VAD)
python shared/scripts/pkg.py run tinyasr detect-lang "<input.mp3>" --candidates fa,en,ar

# فهرست مدل‌ها و دانلود زبان‌های دیگر از HuggingFace
python shared/scripts/pkg.py run tinyasr models
python shared/scripts/pkg.py run tinyasr download-model ar
```

---

## ۳) مرز فایل‌های ردیابی‌شده و محلی + مجوز

- **داخل گیت:** فقط `package.json`، `README.md`، `NOTICE.md`، `install.py`، `run.py` و `native_cli/main.rs`.
- **ایگنور در گیت (`runtime_local/`):** سورس دانلودشده، باینری کامپایل‌شدهٔ `tinyasr-cli.exe` و مدل‌های `.tzf` / `.onnx` / `.tpar` / `.bin`.
- **مجوز:** `GPL-3.0-or-later` مطابق منبع رسمی [`dkaraush/tinyasr`](https://github.com/dkaraush/tinyasr) و [`TelegramMessenger/TinyASR`](https://huggingface.co/TelegramMessenger/TinyASR)؛ جزئیات کامل در [`NOTICE.md`](NOTICE.md) و بازبینی upstream در [`docs/upstream-libraries/tinyasr.md`](../../docs/upstream-libraries/tinyasr.md).
