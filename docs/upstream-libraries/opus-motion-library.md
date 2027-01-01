# `opus-motion-library` — بازبینی ریپازیتوری بالا‌دستی برای Editor_47

> **آدرس:** https://github.com/GovinduSasanka/opus-motion-library
> **مجوز:** MIT (کتابخانه) — توجه: وابستگی peer آن **Remotion** است و مجوز شرکتی Remotion طبق قواعد خودش اعمال می‌شود.
> **نسخهٔ ثبت‌شده در baseline:** `package.json` = `1.2.0` (نام npm: `opus-motion-library`)
> **وضعیت در Editor_47:** 🟡 بررسی‌شده — هنوز ادغام/نصب نشده
> **تاریخ بازبینی:** 2026-12-16
> **رصد ماشینی:** `python shared/scripts/upstream_check.py --repo opus-motion-library`

---

## ۱) چیست و چه چیزی دارد

بزرگ‌ترین کتابخانهٔ موشن‌گرافیک متن‌باز برای **Remotion 4 + React 19 + TypeScript**:

- **۶۱۷ موشن پارامتری** در `src/motions/<family>/*.tsx` (خانواده‌های `3d`, `camera`, `character`, `data`, `document`, `environment`, `fx`, `game`, `hud`, `image`, `map`, `mascot`, …): تایتل، پس‌زمینه، نمودار داده، HUD، افکت تصویر، کاراکتر، صحنهٔ سه‌بعدی (three.js)، UI mockup، weather و… .
- **۳۳ رسپی آماده** در `recipes/*.json` (مثل `hero-aurora-night`، `product-launch`، `saas-launch-30s`، `social-short-captions` با فرمت 9:16، `app-store-preview`، `data-story-60s`).
- **۱۴۸ استایل** (`styles.json` + `src/styles/`) و **۹۷ ترنزیشن** (`transitions.json` + `src/transitions*`) که روی هر موشن/ترکیب قابل اعمال‌اند: `mgl render --style ...` / `style` در spec.
- **کاتالوگ ماشین‌خوان:** `catalog.json` (حدود ۲ مگابایت) و `props-schema.json` (حدود ۲ مگابایت) با JSON Schema هر موشن و راهنمای `x-opus-widget` (text/color/image/number/toggle/select/list/json) و `x-opus-text` برای ساخت پنل ویژگی.
- **ابزارها:**
  - CLI: `node cli/mgl.mjs` با دستورهای `suggest`، `info`، `recipes`، `add`، `render`، `recipe`، `still`، `compose`، `export`، `schema`، `serve`.
  - React/Web: `MotionPlayer`، `MotionMix` (تایم‌لاین چندلایه با `frame`/`onFrame`/`playerRef`)، `MotionBackground` از مسیر `opus-motion-library/web` پس از `npm run build:lib`.
  - وب‌کامپوننت `<opus-motion>` (`dist/opus-motion.element.js`، حدود ۹ مگابایت / ۳ مگابایت gzip).
  - HTTP API محلی: `mgl serve` (پیش‌فرض `127.0.0.1:4321`) با `/api/motions`، `/api/suggest`، `/api/motions/:id/schema`، `/api/render`، `/api/jobs/:id`.
  - سرور MCP: `mcp/server.mjs` (tools: `search_motions`، `get_motion`، `preview`، `render`، `export`، `add_to_project`).
  - اسکیل ایجنت: `.claude/skills/opus-motion/SKILL.md`.
- **Compose spec:** صحنه‌های پشت‌سرهم + `transition` + `overlays` + `captions` + `audio`؛ یا `layers` برای چند کلیپ روی هم (`from`, `duration`, `offset`, `opacity`, `blend`, `scale`, `x`, `y`).

نیازمندی‌ها: Node.js ≥ 20، Remotion `^4.0.532` (peer)، React `^19`، `three` + `@react-three/fiber` (peer) و `@remotion/*` هم‌خانواده (`paths`, `noise`, `media-utils`, `layout-utils`, `three`, `transitions`, `player`, `google-fonts`).

**تطابق با پشتهٔ ما:** استودیوهای `sepanj/video/studio` و `reels/voice_type_1/studio` هر دو **Remotion 4.0.538 + React 19.2.3** هستند (و Node فعلی سیستم `v24.15.0`) — یعنی از نظر نسخهٔ Remotion/React **سازگارترین گزینه بین سه ریپوی معرفی‌شده** است. اختلاف پچ (`.538` مقابل `.532`) در محدودهٔ semver سازگار است ولی باید با `remotion bundle` تست شود.

---

## ۲) چه چیزی برای Editor_47 ارزش دارد

| قابلیت | کاربرد در پلتفرم ما |
|---|---|
| کامپوننت‌های موشن Remotion (۶۱۷ مورد) | import مستقیم در استودیوهای Remotion ما برای تایتل، لایهٔ روی ویدیو، داده‌نما، افکت تصویر |
| ۳۳ رسپی آماده | شروع سریع اینترو/تیزر/ریلز 9:16؛ `social-short-captions` برای ریلز صوتی |
| `mgl add` | کپی انتخابی فقط چند موشن به `src` استودیوی ما (بدون وابستگی به کل کتابخانه) |
| `mgl export` | خروجی ProRes alpha / WebM alpha / MP4 برای ترکیب با FFmpeg در پایپ‌لاین پایتونی — بدون دست‌زدن به استودیو |
| `catalog.json` + `props-schema.json` + `x-opus-*` | الگوی عالی برای پنل انتخاب/تنظیم افکت در یک «پلتفرم» وب یا اپ دسکتاپ |
| `MotionMix` / `<opus-motion>` / HTTP API | زیرساخت آماده برای تایم‌لاین وب، پیش‌نمایش زنده و سرویس رندر در آینده |

---

## ۳) بهترین راه‌های ادغام (به ترتیب اولویت)

### مسیر A — خروجی‌گیری مستقل و ترکیب در پایپ‌لاین پایتون (کم‌ریسک‌ترین، پیشنهادی برای اولین تست)
کلون محلی فقط در پوشهٔ ایگنورشده (مثلاً `docs/upstream-libraries/opus_motion_local/`):

```powershell
npm install
node cli/mgl.mjs suggest "title card for a fintech product launch"
node cli/mgl.mjs still hero-aurora-night --at 10,60,120 --out out/sheet.jpg   # اول استیل/شیت را ببین
node cli/mgl.mjs export social-short-captions --as prores-alpha --format portrait --out out/clip.mov
node cli/mgl.mjs render <motion-id> --props '{"title":"..."}' --out out/clip.mp4
```

- خروجی را در `episodes/<episode>/scratch/` همان ماژول (ایگنور) بسازید و در FFmpeg پایپ‌لاین فعلی با `overlay` روی ویدیوی نهایی ترکیب کنید؛ `package.json` استودیوهای ما دست‌نخورده می‌ماند.
- `public/` کتابخانه شامل دارایی‌های نمونه/آیکون/فونت است؛ برای assetهای خودمان مسیر/URL بدهیم (`src` مطلق یا `assetBase`).

### مسیر B — کپی انتخابی چند موشن داخل استودیوی Remotion ما (ادغام واقعی، اولویت بعدی)
```powershell
node <lib>/cli/mgl.mjs add <motion-id> <recipe-id> --to ..\..\sepanj\video\studio\src
# سپس خط `npm install ...` چاپ‌شده توسط ابزار را در همان استودیو اجرا کنید
```
- این کار فقط سورس موشن‌های انتخابی + رجیستری محلی را کپی می‌کند؛ سپس در کد Remotion ما به‌صورت `<Composition component={...} />` استفاده می‌شود.
- پیش‌نیاز: نصب peer depsهایی که آن موشن استفاده می‌کند (`@remotion/paths`، `@remotion/noise`، `@remotion/media-utils`، `@remotion/three`، `three` و…). چون `package.json`/`package-lock.json` استودیوها در گیت‌اند، این تغییر باید در یک برنچ/ورک‌تری جدا و با تست کامل `remotion bundle` + رندر نمونهٔ سپنج/ریلز انجام شود.
- مراقب باشیم که موشن‌های سه‌بعدی (`three`) حجم و مصرف GPU را بالا می‌برند؛ برای موشن‌های سبک شروع کنیم.

### مسیر C — پلیر/تایم‌لاین وب برای «پلتفرم» (اگر منظور یک وب‌اپ/پنل است)
- `npm run build:lib` در کتابخانه (چون `dist/` در گیت نیست) و سپس:
  - React/Vite/Next: `import {MotionPlayer, MotionMix, MotionBackground} from 'opus-motion-library/web'`
  - هر صفحهٔ ساده: `<script src=".../opus-motion.element.js" defer></script>` + `<opus-motion motion="..." props='{"title":"..."}'></opus-motion>`
- برای ادیتور تایم‌لاین: `layers` یا Compose spec روی `MotionMix`/`<opus-motion>`، پنل ویژگی از روی `props-schema.json` (`GET /api/motions/:id/schema`)، خروجی با `POST /api/render` روی `mgl serve`.
- در پلتفرم ما فعلاً خروجی نهایی از Remotion/FFmpeg می‌آید؛ این مسیر فقط در صورت ساخت پنل وب/ادیتور آنلاین فعال می‌شود.

### مسیر D — سرویس رندر محلی یا MCP (اختیاری)
- `node cli/mgl.mjs serve` یک HTTP API محلی برای رندر می‌دهد؛ برای خط لولهٔ ما CLI ساده‌تر است.
- سرور MCP فقط با درخواست صریح کاربر و طبق سیاست MCP-on-demand فعال شود؛ پیش‌فرض CLI است.

---

## ۴) محدودیت‌ها و ریسک‌ها

1. **فارسی/RTL تست نشده:** موشن‌ها متن را از `props` می‌گیرند؛ فونت‌ها در `@remotion/google-fonts` از Google Fonts زمان اجرا بارگذاری می‌شوند و **فونت فارسی در پیش‌فرض‌ها نیست**. برای متن فارسی باید فونت محلی (مثل Vazirmatn) تزریق و چسبان‌شدن/جهت/شکستن خط با رندر واقعی تست شود؛ متن‌های پیش‌فرض نمونه (English) را هم باید در همهٔ props جایگزین کرد.
2. **`dist/` در گیت نیست و انتشار npm نامطمئن است:** مستندات `INTEGRATION.md` گفته‌اند برای مسیرهای وب/پکیج باید `npm run build:lib` اجرا شود و npm/jsDelivr ممکن است 404 باشد (`needs npm publish`). پس هر مسیر وب به build محلی وابسته است؛ CLI رندری از سورس کار می‌کند.
3. **وابستگی‌های سنگین peer:** افزودن `three`، `@react-three/fiber` و چند پکیج `@remotion/*` به استودیوهای ما حجم `node_modules` و bundle را زیاد می‌کند. استفادهٔ مستقیم از `package.json` خودش به‌عنوان وابستگی عملی نیست (چون کل ۹MB پلیر و صدها موشن را می‌آورد) — مسیر `mgl add` برای کپی انتخابی بهتر است.
4. **مجوز Remotion:** خود کتابخانه MIT است؛ اما استفاده در ما همچنان تابع مجوز Remotion است (برای شرکت‌های بالای سطح رایگان، لایسنس شرکتی Remotion). `acknowledgeRemotionLicense` فقط هشدار کنسول را ساکت می‌کند.
5. **دارایی‌های صوتی همراه نیست:** به دلیل مجوز، `public/music` و `public/sfx` در بسته نیستند؛ `node cli/fetch-audio.mjs` لازم است.
6. **کیفیت/بلوغ متغیر و تغییر سریع:** CHANGELOG از افزودن «۳۰۰+ موشن جدید» در Unreleased خبر می‌دهد (کاتالوگ بین ۴۱۲ تا ۶۱۷ در نوسان است)؛ قبل از انتخاب هر موشن، `mgl still`/`preview` بگیرید و خروجی را ببینید. حجم کاتالوگ‌ها (~۲MB برای catalog و ~۲MB برای props-schema) را مستقیم در پرامپت ایجنت نریزید؛ از `mgl suggest` و `mgl info` استفاده کنید.
7. **فونت/شبکه:** بارگذاری فونت از Google Fonts به اینترنت نیاز دارد؛ در سیستم آفلاین fallback به فونت سیستم می‌شود (خارج از کنترل ما).
8. **اسکیل upstream:** `.claude/skills/opus-motion/SKILL.md` برای سرویس‌های صوتی ابری/محلی خاص و `direct.mjs` نوشته شده؛ مستقیم در `.agents/skills/` ما کپی نشود؛ فقط به‌عنوان مرجع دستورها استفاده شود.

---

## ۵) رصد به‌روزرسانی (چه چیزی و چطور)

در `upstreams.json` رصد می‌شود:

| کالکشن / فایل | الگو | تعداد baseline (2026-12-16) |
|---|---|---|
| `motions` | `src/motions/**/*.tsx` (نام فایل) | 617 |
| `recipes` | `recipes/*.json` (نام فایل) | 33 |
| `skills` | `.claude/skills/*/SKILL.md` (نام پوشه) | 1 |

فایل‌های حساس رصدشده: `package.json`، `CHANGELOG.md`، `LICENSE`، `catalog.json`، `styles.json`، `transitions.json`، `props-schema.json`، `.claude/skills/opus-motion/SKILL.md`، `docs/INTEGRATION.md`، `docs/STYLES.md`، `docs/CHOOSING.md`.

```powershell
python shared/scripts/upstream_check.py --repo opus-motion-library
```

- موشن/رسپی/استایل جدید یا تغییر نسخه ⇒ خروجی `UPDATED` با فهرست `+`/`-`؛ مقایسهٔ کامل:
  `https://github.com/GovinduSasanka/opus-motion-library/compare/<commit-قدیم>...<commit-جدید>`
- سپس این سند (جدول‌های بخش ۱/۲) به‌روز و baseline پذیرفته شود:
  ```powershell
  python shared/scripts/upstream_check.py --update-baseline --repo opus-motion-library
  ```
- **هشدار:** حجم‌های کاتالوگ (`catalog.json`، `styles.json`) با هر افزودن موشن عوض می‌شوند؛ طبیعی است و فقط یعنی باید `CHANGELOG`/فهرست `+` را ببینید.

---

## ۶) وقتی تصمیم به ادغام گرفته شد (چک‌لیست)

- [ ] در یک برنچ/ورک‌تری جدا، کلون محلی `opus_motion_local/` (ایگنور) + `npm install`.
- [ ] یک پایلوت ۹:۱۶: یک رسپی/موشن با متن و رنگ فارسی + فونت Vazirmatn؛ بررسی خروجی `still` و ویدیوی ۵ ثانیه‌ای.
- [ ] تست `export --as prores-alpha` و ترکیب با FFmpeg روی یک اپیزود نمونهٔ ریلز/سپنج (بدون تغییر در استودیوها).
- [ ] در صورت انتخاب مسیر B: `mgl add` فقط برای ۲–۳ موشن منتخب، نصب peer deps در استودیو، تست `remotion bundle` + مقایسهٔ خروجی قبل/بعد.
- [ ] ثبت فهرست موشن‌های انتخاب‌شده و نسخهٔ مبنا در همین سند.
- [ ] در صورت استفاده از `web`/HTTP/MCP: تصمیم جدا و مستندسازی جدا (به‌خصوص فعال‌سازی MCP فقط با درخواست کاربر).
- [ ] به‌روزرسانی `integration_status` در `upstreams.json` و README ماژول مصرف‌کننده.
