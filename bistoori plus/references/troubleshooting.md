# خطاها و رفتارهای SoundCraft CLI (بیستوری پلاس)

> **چه زمانی بخوان:** یک دستور `soundcraft-cli` یا ابزار بیستوری خطا داد، رفتارش غیرمنتظره بود، یا نمی‌دانی کدام `action` درست است.
> **چه زمانی نخوان:** وقتی همه‌چیز طبق [assembly.md](assembly.md) پیش می‌رود.
> **مرجع کامل و مشترک:** [shared/docs/soundcraft_cli_notes.md](../../shared/docs/soundcraft_cli_notes.md)

## قاعدهٔ توقف

**دو خطای پیاپی در یک ابزار/دستور ⇒ توقف.** وضعیت را گزارش کن و از کاربر بپرس؛ آزمون‌وخطای طولانی، جست‌وجوی باینری و مهندسی معکوس فایل اجرایی ممنوع.

## سه مورد شایع در بیستوری پلاس

1. **`episode.json` وجود ندارد** → اول `build_plan.py --episode "<EP>" --init` (هرگز دستی از صفر نساز)، بعد فایل را کامل کن و دوباره بدون `--init` اجرا کن.
2. **`audio too large: cannot allocate decoded audio`** روی ایمپورت ویس/آهنگ `m4a`/MP3 بزرگ → `soundcraft-cli convert --bit-depth 32f --rate 44100 --no-dither` و ایمپورت WAV؛ فایل خام هرگز تغییر نمی‌کند.
3. **`edit.insert_silence` برای درج ریپل** → محتوا را overwrite می‌کند؛ از `edit.split_clip` + `edit.move_clips` (با `edit.mode slip`) استفاده کن.

> در این ماژول `strip_bleed`/`ep_init`/verify سه‌میکروفونی وجود ندارد؛ اگر خطای آن‌ها را دیدی یعنی پروژهٔ سپنج باز شده است.
