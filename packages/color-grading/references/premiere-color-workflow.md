# Premiere Pro Color Workflow (`packages/color-grading/references/premiere-color-workflow.md`)

> **نقش:** فاز ۵ — برای پروژه‌هایی که NLE هدف آن‌ها **Adobe Premiere Pro** است (برگرفته از `premiere-color-workflow`).

## نقش Premiere
مدیریت timeline و گرید اصلی کلیپ‌های تدوین‌شده در پروژه‌های مبتنی بر Adobe معمولاً در Premiere انجام می‌شود. ابتدا sequence و media interpretation را بررسی کن؛ سپس گرید را اعمال کن.

## قبل از اجرا
1. نسخهٔ Premiere و قابلیت‌های UXP موجود را از مستندات همان نسخه بررسی کن ([`shared/REFERENCES.md`](../shared/REFERENCES.md)).
2. از پروژه (`.prproj`) نسخهٔ پشتیبان و checkpoint بساز و در `color_state.json` ثبت کن.
3. sequence settings، frame rate، resolution، working/output color space را بخوان.
4. `source_color_space` هر clip را بررسی کن. در صورت metadata غلط/ناقص، از **Clip Modify / Color** یا ابزار مستند همان نسخه برای override استفاده کن.
5. بررسی کن footage قبلاً تبدیل یا LUT خورده نباشد (`double_transform_check`).

## ترتیب Grading
1. Input interpretation / RAW decode
2. Technical normalization: WB، exposure، tint
3. Primary balance: contrast، pivot، shadows، highlights
4. Camera / shot matching
5. Secondary corrections و skin/background isolation
6. Creative look *(فقط در `scope=full_look` یا look مصوب برند)*
7. Output monitoring و export transform

**اصل تفکیک:** اصلاح فنی (Technical Correction) و Look خلاقانه را در effect / Adjustment Layer / Lumetri جدا نگه دار تا امکان خاموش/روشن، تنظیم و rollback مستقل وجود داشته باشد. اسلات‌های برند/گرافیک از پیش‌مسترشده را از Adjustment Layer دوربین‌ها مستثنی کن.

## Scopes
از **Lumetri Scopes** استفاده کن:
- **Waveform / Luma** برای exposure و tonal range
- **RGB Parade** برای channel balance و color cast
- **Vectorscope** برای hue/saturation
- **Histogram** برای توزیع تونال
Scopeها ابزار تشخیص‌اند؛ محدودهٔ نهایی تابع target و intent هنری است.

## اتوماسیون (صداقت در API)
- API رسمی **UXP Premiere** را در اولویت بررسی قرار بده؛ DOM پروژه، sequence، clips، effects و export فقط در محدودهٔ متدهای مستندشده استفاده شوند.
- **ExtendScript / CEP** را مسیر legacy/compatibility بدان و قبل از استفاده وضعیت نسخه را بررسی کن.
- اگر API نتواند پارامتر دقیق Lumetri یا scope را کنترل کند، این قابلیت را ادعا نکن؛ از `.cube` LUT / preset / interchange پشتیبانی‌شده یا راهنمای دقیق UI با تأیید انسانی استفاده کن.
- هر تغییر روی duplicate project یا checkpoint انجام شود و پارامترهای اعمال‌شده، ترتیب effectها و clip IDs در `color_state.json` ثبت گردند.

## تست (Gate 5)
- مقایسهٔ قبل/بعد در همان شرایط نمایش
- بررسی scope و چند فریم زمانی (`color_grading_gate.py sample-frames`)
- بررسی cutهای مجاور
- export تست کوتاه و مقایسهٔ output color tags با `ffprobe`
- بررسی round-trip با After Effects در صورت وجود Dynamic Link

## ممنوع
- اعمال LUT بدون دانستن فضای ورودی
- `double transform`
- تغییر global sequence settings بدون بررسی تمام assets
- overwrite پروژهٔ اصلی (`.prproj`)
