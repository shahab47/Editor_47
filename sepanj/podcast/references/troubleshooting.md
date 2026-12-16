# خطاها و رفتارهای SoundCraft CLI (سپنج)

> **چه زمانی بخوان:** یک دستور `soundcraft-cli` یا ابزار سپنج خطا داد، رفتارش غیرمنتظره بود، یا نمی‌دانی کدام `action` درست است.
> **چه زمانی نخوان:** وقتی همه‌چیز طبق [workflow.md](workflow.md) پیش می‌رود.
> **مرجع کامل و مشترک:** [shared/docs/soundcraft_cli_notes.md](../../../shared/docs/soundcraft_cli_notes.md)

## قاعدهٔ توقف

**دو خطای پیاپی در یک ابزار/دستور ⇒ توقف.** وضعیت را گزارش کن و از کاربر بپرس؛ آزمون‌وخطای طولانی، جست‌وجوی باینری و مهندسی معکوس فایل اجرایی ممنوع. جابه‌جایی یک کلیپ/آهنگ بیش از **۱۰ دقیقه** ⇒ گزارش و تغییر مسیر.

## سه مورد شایع در سپنج

1. **`audio too large: cannot allocate decoded audio`** روی ایمپورت MP3 بزرگ/`48 kHz` → `soundcraft-cli convert --bit-depth 32f --rate 44100 --no-dither` و ایمپورت WAV؛ تزریق JSON فقط آخرین راه. جزئیات: [نکتهٔ ۱](../../../shared/docs/soundcraft_cli_notes.md).
2. **`edit.insert_silence` برای درج ریپل** → محتوا را overwrite می‌کند؛ از `edit.split_clip` + `edit.move_clips` استفاده کن (با `edit.mode slip`).
3. **`verify_episode.py --phase-audit` کامل قابل اجرا نیست** → علت: نبود `init_report.json` یا استم‌های `8kHz` (کش پاک‌شده). اقدام: اجرای `verify_episode.py` بدون `--phase-audit` و اعلام صریح محدودیت به کاربر؛ **هرگز** آن را «تایید کامل» اعلام نکن.

> فید موزیک: `shape="exponential"` ⇔ `Exponential` در SoundCraft؛ `EqualPower`/`Logarithmic` ممنوع.
