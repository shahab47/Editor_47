# HTML-MEDIA-1.0 — استاندارد رسمی ورود فایل‌های HTML به تایم‌لاین (FilmCraft 47 & EffectCraft 47)

نسخه: `1.0.0`  
وضعیت: **استاندارد عملیاتی پیاده‌سازی‌شده در FilmCraft 47 و EffectCraft 47**

این سند، قرارداد فنی استفاده از فایل‌های `.html` و `.htm` به‌عنوان **دارایی رسانه‌ای مستقیم (Media / Footage Asset)** در تایم‌لاین و کامپوزیشن‌های نرم‌افزارهای **FilmCraft 47** و **EffectCraft 47** را تعریف می‌کند.

---

## ۱. طبقه‌بندی خودکار: ویدیو (زمان‌دار) در برابر تصویر ثابت (بدون زمان)

هر فایل HTML هنگام ایمپورت به یکی از دو نوع زیر تبدیل می‌شود:

| نوع دارایی در NLE/Compositor | شرط تشخیص | رفتار روی تایم‌لاین |
|---|---|---|
| **ویدیو / فیلم (`Movie` / `Video`)** | دارای `craft:kind="video"` یا `craft:duration > 0` یا انیمیشن/زمان‌بندی خودکار (`@keyframes`, `animation:`, `transition:`, `<animate`, `<video`, `<audio`, `requestAnimationFrame`, `element.animate(`, `document.getAnimations`, `window.__CRAFT_SEEK__`, `craft:seek`, `setInterval`, `<canvas>`, `craft:audio`) | فریم‌به‌فریم بر اساس زمان `t` رندر می‌شود؛ طول پیش‌فرض `craft:duration` (یا `10.0s` اگر اعلام نشده باشد)؛ قابل برش، Trim، سرعت، افکت و خروجی MP4/ProRes. |
| **عکس / پوستر ثابت (`Still` / `Image`)** | دارای `craft:kind="still"` یا فاقد هرگونه انیمیشن، متادیتای مدت‌زمان مثبت یا منبع صوتی | یک‌بار رندر با کانال شفافیت RGBA و نگهداری به‌عنوان فریم ایستا؛ بدون محدودیت طول روی تایم‌لاین و با کارایی حافظه بالا. |

> **اولویت قانون:** اگر نویسندهٔ فایل تگ `<meta name="craft:kind" ...>` را صریح مشخص کرده باشد (`still`/`image` یا `video`/`movie`)، مقدار صریح همیشه بر تشخیص خودکار اولویت دارد.

---

## ۲. متادیتا و قرارداد `<head>` (تگ‌های رسمی `craft:*`)

فایل‌های HTML استاندارد می‌توانند تنظیمات دقیق خود را در تگ `<head>` اعلان کنند:

```html
<!DOCTYPE html>
<html lang="fa">
<head>
  <meta charset="utf-8" />
  <!-- نوع دارایی: auto | video | still -->
  <meta name="craft:kind" content="video" />
  <!-- مدت‌زمان به ثانیه (یا فرمت HH:MM:SS.mmm)؛ فقط برای نوع ویدیو/auto -->
  <meta name="craft:duration" content="12.5" />
  <!-- نرخ فریم رندر (پیش‌فرض: 30) -->
  <meta name="craft:fps" content="30" />
  <!-- ابعاد کانواس به پیکسل (پیش‌فرض: 1920x1080) -->
  <meta name="craft:width" content="1920" />
  <meta name="craft:height" content="1080" />
  <!-- کانال آلفا: transparent (پیش‌فرض) | opaque -->
  <meta name="craft:alpha" content="transparent" />
  <!-- منبع صوتی: none | auto (پیش‌فرض) | مسیر فایل نسبی/URL -->
  <meta name="craft:audio" content="auto" />
</head>
```

### مقادیر پیش‌فرض و حدود مجاز
- **`craft:width` × `craft:height`**: پیش‌فرض `1920 × 1080` (محدوده مجاز: `16..7680` × `16..4320`). اگر متای `craft:width`/`craft:height` نباشد، ویوپورت از استایل صریح `body`/`html` (در واحد `px`) یا مقدار پیش‌فرض `1920×1080` استنتاج می‌شود.
- **`craft:fps`**: پیش‌فرض `30.0` (محدوده `1.0..120.0`).
- **`craft:duration`**: برای فایل‌های زمان‌دار بدون متای مدت‌زمان، مقدار پیش‌فرض `10.0` ثانیه است (حداقل `0.1s`، حداکثر `86400s`). اگر `<video>` یا `<audio>` همراه فایل دارای مدت‌زمان قابل خواندن باشد و `craft:duration` صریح نداده باشد، موتور می‌تواند طول صدا را نیز در نظر بگیرد.
- **`craft:alpha`**: پیش‌فرض `transparent`؛ خروجی رندر همیشه `RGBA 8-bit/channel (Straight Alpha)` است. صفحات با پس‌زمینهٔ شفاف به‌طور طبیعی روی لایه‌های زیرین تایم‌لاین کامپوزیت می‌شوند.

---

## ۳. پروتکل زمان‌سنجی قطعی (Deterministic Frame Seeking)

برای اینکه اسکراب کردن تایم‌لاین (Scrubbing)، پرش به عقب/جلو و رندر آفلاین (Export) فریم دقیقاً متناظر با زمان `t` (ثانیه) را تولید کند — نه سرعت بلادرنگ ساعت سیستم — رندرر هنگام تغییر زمان `t` مراحل زیر را به‌صورت هم‌زمان روی صفحه اعمال می‌کند:

1. **ساعت مجازی و متغیرهای سراسری:**
   - `window.__CRAFT_TIME__ = t` (ثانیه، اعشاری)
   - `window.__CRAFT_FPS__ = fps`
   - `window.__CRAFT_DURATION__ = duration`
   - `window.__CRAFT_FRAME__ = Math.round(t * fps)`
2. **همگام‌سازی انیمیشن‌های بومی مرورگر (Web Animations API / CSS / SMIL / Media):**
   - تمام انیمیشن‌های `document.getAnimations()` موقتاً متوقف (`pause()`) شده و مقدار `anim.currentTime = t * 1000` روی آن‌ها ست می‌شود.
   - تمام عناصر `<svg>` با متد `svg.pauseAnimations()` و `svg.setCurrentTime(t)` روی زمان دقیق قرار می‌گیرند.
   - تمام عناصر `<video>` و `<audio>` با `pause()` روی `el.currentTime = t` تنظیم می‌شوند.
3. **هوک برنامه‌نویسی اختیاری (برای صفحات مبتنی بر JS / Canvas / GSAP / Lottie / Three.js):**
   - اگر `typeof window.__CRAFT_SEEK__ === "function"` تعریف شده باشد، تابع `await window.__CRAFT_SEEK__(t, { time: t, frame, fps, duration })` اجرا می‌شود.
   - همچنین رویداد `window.dispatchEvent(new CustomEvent("craft:seek", { detail: { time: t, frame, fps, duration } }))` ارسال می‌گردد.
4. **ثبت فریم شفاف:**
   - پس از پایان یک چرخهٔ `requestAnimationFrame`، تصویر RGBA با شفافیت کامل (`omitBackground: true` برای حالت `transparent`) ثبت شده و در کش فریم‌های موتور نگهداری می‌شود.

---

## ۴. استاندارد صدای همراه HTML (`craft:audio`)

یک فایل HTML می‌تواند صدا داشته باشد یا بدون صدا باشد:

1. **بدون صدا (`has_audio = false`)**:
   - وقتی هیچ `<meta name="craft:audio" content="...">` معتبر، `<audio>` یا `<video>` با مسیر صوتی وجود ندارد (یا `craft:audio="none"` است).
   - روی تایم‌لاین فقط کلیپ/لایهٔ تصویری درج می‌شود (بدون ترک صدای خالی مزاحم).
2. **همراه با صدا (`has_audio = true`)**:
   - کشف منابع صوتی به‌ترتیب اولویت:
     1. `<meta name="craft:audio" content="relative/or/file/path.wav">` (پشتیبانی از مسیر نسبی، `file:///` و `data:audio/...;base64,...`).
     2. تمام تگ‌های `<audio src="...">`، `<video src="...">` و `<source src="...">` داخل سند (به‌همراه ساپورت صفت‌های `start` / `data-start` یا `loop` در صورت وجود).
   - تمام منابع صوتی استخراج‌شده با نرخ استاندارد موتور (`48000 Hz`، استریو `2ch`، `f32 PCM`) دیکود و میکس شده و به‌صورت همگام با زمان `t` روی تایم‌لاین (شامل Waveform و Mix) پخش و اکسپورت می‌شوند.

---

## ۵. موتور رندر بدون نیاز به نصب ابزار اضافی

- در ویندوز، موتور از **Microsoft Edge** داخلی ویندوز (`msedge.exe`) یا **Google Chrome** از طریق پروتکل بومی **Chrome DevTools Protocol (CDP)** روی `127.0.0.1` بدون نیاز به دانلود باینری جدید یا افزونهٔ خارجی استفاده می‌کند.
- امکان تعیین مسیر مرورگر سفارشی از طریق متغیر محیطی `CRAFT_HTML_BROWSER` وجود دارد.
- در صورت نبود مرورگر headless (مثلاً در محیط تست ایزوله)، موتور رندر نرم‌افزاری پشتیبان (`Fallback Card`) ابعادی مطابق متادیتا تولید می‌کند تا پروژه هرگز کرش نکند.
