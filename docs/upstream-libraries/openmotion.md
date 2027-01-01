# `openmotion` — بازبینی ریپازیتوری بالا‌دستی برای Editor_47

> **آدرس:** https://github.com/nexu-io/openmotion
> **مجوز:** Apache-2.0 (توجه: پوشهٔ `library/design/` فایل مجوز جداگانه `LICENSE-open-design` و `NOTICE.md` دارد؛ قبل از کپی باید جدا بررسی شود.)
> **نسخهٔ ثبت‌شده در baseline:** `package.json` = `0.0.1` (نسخهٔ پایدار منتشرشده در Releases: `v0.2.1`) — این ریپو یک **برنامهٔ کامل** است، نه کتابخانهٔ npm.
> **وضعیت در Editor_47:** 🟡 بررسی‌شده — هنوز ادغام/نصب نشده (پیشنهاد: فعلاً فقط مرجع/دانش، نه وابستگی اجرایی)
> **تاریخ بازبینی:** 2026-12-16
> **رصد ماشینی:** `python shared/scripts/upstream_check.py --repo openmotion`

---

## ۱) چیست و چه چیزی دارد

**OpenMotion** یک «استودیوی ویدیوی عاملیتی (agentic) تمام‌پشته» و جایگزین متن‌باز Claude Motion / CapCut است (حدود ۲۰ هزار ستاره در زمان بررسی): کاربر ویدیوی مرجع را می‌دهد، ایجنت آن را تجزیه و با برند/متن خودش بازسازی می‌کند؛ خروجی MP4 برای یوتیوب/شورتس/ریلز/تیک‌تاک.

ساختار ریپو بسیار بزرگ است (حدود **۱ گیگابایت** و بیش از **۱۸٬۸۰۰** آیتم در درخت گیت؛ ۱۵٬۶۴۷ فایل):

| بخش | محتوا |
|---|---|
| `studio/`، `web/`، `desktop/` | استودیوی وب (React/Vite)، دسکتاپ (Electron/OpenDesign)، پلیر و UI |
| `src/`، `deploy/`، `gateway/`، `workers/` | بک‌اند Hono/TypeScript + Drizzle/PostgreSQL + Redis/BullMQ + S3، مستندات استقرار |
| `library/skills/` (۱۰۴ اسکیل) | مهارت‌های قابل‌استفادهٔ کتابخانه (`openmotion-design-styles`, `openmotion-growth-teardown`, `openmotion-sale-promo`, `openmotion-presenter-story`, …) هر کدام `SKILL.md` + منابع |
| `skills/` (۹ اسکیل هسته) | `openmotion`، `openmotion-director`، `openmotion-recreate`، `openmotion-template-to-video`، `openmotion-video-to-template`، `openmotion-production`، `openmotion-media`، `openmotion-design`، `openmotion-game` |
| `library/templates/catalog/` (۲۸۷ قالب) | قالب‌های کامل با `TEMPLATE.md` + سورس HTML/JS + دارایی‌های مرجع (عکس webp) |
| `templates/` | نمونه‌های HTML (`compositions/`)، بازی‌ها و کیت‌های بازی (۳D/۲D) |
| `library/design/` | مجموعهٔ بزرگ دانش طراحی (۱۵۷ اسکیل + ۱۵۴ قالب طراحی + سیستم‌های طراحی) — ظاهراً واردشده از OpenDesign با مجوز/نوتیس جدا |
| `packages/` | `motion-package` (استاندارد بستهٔ موشن پرتابل)، `design-system`، `edit-core`، `open-design-ui`، `observability`، `signed-config` |
| `docs/motion-md.md` | **Motion.md**: قالب Markdown برای «ترتیب صحنه‌ها، زمان‌بندی و ترنزیشن‌ها» که بین ایجنت و استودیو مشترک است |
| رندر | مبتنی بر **HyperFrames** (`@hyperframes/*` 0.9.7، `gsap`، `puppeteer-core`) — رندر HTML با مرورگر headless، نه Remotion |
| ایجنت/MCP | اتصال ۲۲ ایجنت، MCP ابری با OAuth 2.1 و سرور محلی؛ `npx skills add nexu-io/openmotion --skill openmotion` |

نیازمندی‌ها برای اجرای محلی (طبق README): Node.js ≥ 22.18 (`package.json` می‌گوید `>=22.18.0`؛ README اجرای محلی را با Node 26.11.1 توصیه می‌کند)، PostgreSQL/Redis/سرویس‌های جانبی برای بخش full-stack، FFmpeg/مرورگر برای رندر HTML. نسخهٔ میزبانی‌شدهٔ ابری در `apps.open-design.ai` هم دارد.

**تطابق با پشتهٔ ما:** این ریپو **کتابخانهٔ کامپوننت Remotion نیست** و یک برنامهٔ کامل با پشتهٔ متفاوت (HTML/HyperFrames + بک‌اند Node/Postgres/Redis) است. در نتیجه «ایمپورت کردن» آن به‌معنای جایگزینی بخشی از استودیوهای Remotion ما نیست؛ ارزش اصلی‌اش در **روش‌ها، اسکیل‌ها، قالب Motion.md و قالب‌های مرجع** است.

---

## ۲) چه چیزی برای Editor_47 ارزش دارد

| قابلیت | ارزش / ریسک برای ما |
|---|---|
| **Motion.md** (`docs/motion-md.md`) | قالب استاندارد برای توصیف صحنه‌به‌صحنهٔ ویدیو به‌صورت Markdown؛ الهام/هم‌راستایی با `SHOT LIST`/spec ایجنت‌محور ما. کپی مستقیم متن نیازمند رعایت Apache-2.0 (LICENSE + NOTICE + ذکر تغییرات) است. |
| **اسکیل‌های کتابخانه** (۱۰۴ مورد) | دانش فرآیندی (مثلاً `presenter-story`، `sale-countdown`، `social-short-captions` ریلز ۹:۱۶، `growth-teardown`). می‌توان یک یا چند اسکیل را با ذکر منبع به `.agents/skills/` خودمان اقتباس کرد — نه کپی خام. |
| **قالب‌های کاتالوگ** (۲۸۷ مورد) | مرجع بصری/سناریو برای بازسازی؛ ولی سورس آن‌ها HTML/HyperFrames است و به Remotion/PSD ما منتقل نمی‌شود. |
| **`packages/motion-package` و `docs/motion-package-spec.md`** | نمونهٔ یک قرارداد «بستهٔ موشن پرتابل» (سند موشن + سند طراحی + دارایی + وابستگی + دستور ایجنت) — الگوی مفید برای طراحی قالب‌های آیندهٔ ما. |
| **`library/design/skills` + `design/templates`** | بانک دانش طراحی/UI؛ فقط مرجع مطالعاتی (و دارای مجوز/نوتیس جدا). |
| **HTML-MEDIA-1.0** | قالب‌های HTML OpenMotion با قرارداد قطعی `craft:seek`/`window.__CRAFT_SEEK__` استاندارد ما (`development/HTML_MEDIA_STANDARD.md`) سازگار نیستند؛ اتصال زنده به FilmCraft/EffectCraft نیاز به آداپتور دارد. |

---

## ۳) بهترین راه‌های ادغام (به ترتیب اولویت)

### مسیر A — مرجع دانشی و اقتباس گزینشی اسکیل‌ها (کم‌ریسک‌ترین، پیشنهادی فعلی)
- کلون فقط در پوشهٔ ایگنورشده (مثلاً `docs/upstream-libraries/openmotion_local/` — با `.gitignore` چه به‌صورت `*_local/`؛ **هرگز داخل `assets/` یا استودیوها**). به‌دلیل حجم ۱GB و LFS، clone عمیق/سطحی طبق README خودش:
  ```powershell
  git -c filter.lfs.process= -c filter.lfs.smudge= -c filter.lfs.required=false clone --depth 1 --single-branch --branch main https://github.com/nexu-io/openmotion.git openmotion_local
  ```
- مطالعهٔ `docs/motion-md.md`، اسکیل‌های منتخب `library/skills/*/SKILL.md` و `docs/motion-package-spec.md`.
- اگر اسکیل/متنی از آن اقتباس شد:
  - فایل `THIRD_PARTY_NOTICES` یا بخش مجوز در سند مرتبط اضافه شود (Apache-2.0، ذکر تغییرات)؛
  - در `.agents/skills/` فقط **یک** اسکیل آداپتور/خلاصهٔ بومی ما نوشته شود که به سند اصلی ارجاع دهد (نه کپی پوشه‌های سنگین).

### مسیر B — هم‌راستایی Motion.md با جریان ایجنت ما (متوسط، آیندهٔ نزدیک)
- اگر خواستیم برای پادکست/ریلز/سپنج «توصیف صحنه‌ای» استاندارد داشته باشیم، Motion.md می‌تواند الگو باشد: ما نسخهٔ بومی خودمان (فارسی، RTL، سازگار با `state.json` و `SKILL.md` ما) را در `shared/docs/` بنویسیم و در اسکیل‌ها/اسکریپت‌های رندر به آن ارجاع دهیم؛ بدون وابستگی اجرایی به OpenMotion.
- در صورت اقتباس مستقیم از ساختار Motion.md، متن مجوز Apache-2.0 و منبع در ابتدای سند ذکر شود.

### مسیر C — اجرای Studio به‌صورت مستقل (فقط اگر به گردش‌کار recreate ویدیو نیاز شد)
- طبق README: `npm ci` → `npm run build:studio` → `npm start` (توسعه با Node 22.18+؛ README محلی Node 26.11.1 را توصیه می‌کند) یا استفاده از نسخهٔ ابری/دسکتاپ. این کار یک **سرویس/ابزار جدا** است، نه ادغام با کد Editor_47؛ نیازمند دیتابیس/Redis/آبجکت‌استوریج و منابع زیاد است. توصیه: فعلاً انجام نشود تا نیاز واقعی مشخص شود.
- امکانات ایجنت آن (`npx skills add nexu-io/openmotion --skill openmotion` یا MCP ابری) در حافظهٔ ایجنت نصب می‌شود و خارج از مخزن است؛ طبق سیاست MCP ما، فعال‌سازی MCP فقط با درخواست صریح کاربر.

### مسیر D — وارد کردن به `development/` (Rust/egui یا HTML-MEDIA)
- توصیه نمی‌شود. نه کامپوننت قابل‌import دارد و نه قرارداد seek ما را پیاده می‌کند؛ در صورت نیاز به قالب HTML، در آینده یک آداپتور جدا برای خواندن قالب‌های OpenMotion به HTML-MEDIA-1.0 (`craft:seek` deterministic) باید نوشته شود.

---

## ۴) محدودیت‌ها و ریسک‌ها

1. **حجم و پیچیدگی استقرار:** ریپوی ~۱ گیگابایتی با ~۱۵٬۶۴۷ فایل (از جمله مدیاهای webp/glb/m4a)؛ `npm ci` سنگین؛ کلون داخل مخزن ما ممنوع (پوشه‌های `*_local/` ایگنور). بک‌اند آن به PostgreSQL/Redis/S3 و worker ها وابسته است.
2. **نسخهٔ Node:** `engines` آن Node `>=22.18.0` و README از Node 26.11.1 اجرای محلی را توصیه می‌کند؛ موتور استودیوهای Remotion ما `^20.19 || ^22.13 || >=24` است و این سیستم Node 24.15.0 دارد — یعنی روی Node 20 با OpenMotion نمی‌شود و روی Node 22.18 باید بالای 22.18 باشد. این تفاوت نسخه‌ها باعث دو runtime جدا می‌شود.
3. **پیشهٔ متفاوت رندر:** HyperFrames + Puppeteer (HTML) در برابر Remotion ما؛ هیچ کامپوننت Remotion/React قابل استفادهٔ مستقیم ندارد. کیفیت و رفتار رندر HTML نیز با Chromium/Puppeteer است (سنگین‌تر از موتور Volito یا Playwright ساده).
4. **تغییرات سریع و نسخهٔ پیش‌آزاد:** `package.json` روی `0.0.1` است و README می‌گوید npm منتشرشده ممکن است از checkout عقب باشد؛ Releases تا `v0.2.1` است (آخرین push در روز بررسی)؛ ۲۰ هزار ستاره و ادغام روزانهٔ تغییرات. هر تصمیم ادغام باید به commit مبنا در `upstreams.json` قفل شود.
5. **مجوز Apache-2.0 و اجزای واردشده:** فایل `LICENSE` اصلی Apache-2.0 است، اما `library/design/` شامل `LICENSE-open-design` و `NOTICE.md` جداگانه است (و نیز دارایی‌های مرجع/تصاویر). قبل از هر کپی، NOISE/THIRD_PARTY/NOTICE بررسی و در صورت توزیع رعایت شود (ذکر تغییرات، حفظ اعلان‌ها).
6. **فارسی/RTL تأیید نشده:** اسکیل‌ها/قالب‌ها عمدتاً انگلیسی/چینی هستند؛ هیچ ادعای پشتیبانی فارسی یا RTL مستند نشده است. هر متن فارسی باید جدا تست شود.
7. **۱۳ اسکیل/۹ اسکیل و ۱۰۴ اسکیل/۲۸۷ قالب** اعداد متحرکی هستند؛ عمق واقعی فایل‌ها و انطباق‌شان با نیاز ما باید در صورت استفاده بازبینی شود؛ اسکریپت‌های `npx skills`/MCP ابری برای اکوسیستم ایجنت‌های خاص (Claude/Codex/…) است و با `AGENTS.md` ما هماهنگ نیست.
8. **دارایی‌های سنگین و LFS:** README خودش برای کلون سبک دستور `-c filter.lfs...` می‌دهد؛ هرگز نباید مدیای این ریپو وارد گیت Editor_47 شود (قانون خط قرمز ۲).

---

## ۵) رصد به‌روزرسانی (چه چیزی و چطور)

در `upstreams.json` رصد می‌شود (اعداد baseline در 2026-12-16):

| کالکشن | الگو | تعداد |
|---|---|---|
| `core_skills` | `skills/*/SKILL.md` | 9 |
| `library_skills` | `library/skills/*/SKILL.md` | 104 |
| `design_skills` | `library/design/skills/*/SKILL.md` | 157 |
| `design_templates` | `library/design/templates/*/SKILL.md` | 154 |
| `catalog_templates` | `library/templates/catalog/*/TEMPLATE.md` | 287 |

فایل‌های حساس رصدشده: `package.json`، `CHANGELOG.md`، `LICENSE`، `skills/openmotion/SKILL.md`، `library/README.md`، `docs/motion-md.md`، `library/templates/catalog/catalog.json`؛ همچنین نسخهٔ `package.json` و آخرین GitHub Release.

```powershell
python shared/scripts/upstream_check.py --repo openmotion
```

- **نکته:** درخت این ریپو بزرگ است؛ چک تغییر commit فقط ۱ درخواست API می‌زند، اما در صورت تغییر، دریافت درخت کامل ممکن است چند ده ثانیه طول بکشد (`--timeout 120`). اگر API به سقف نرخ خورد، `$env:GITHUB_TOKEN` یا `$env:GH_TOKEN` را تنظیم کنید.
- اسکیل/قالب جدید ⇒ خروجی `UPDATED` با فهرست `+`/`-`؛ تغییرات را در
  `https://github.com/nexu-io/openmotion/compare/<commit-قدیم>...<commit-جدید>`
  ببینید، سند/اقتباس‌ها را به‌روز کنید و baseline را بپذیرید:
  ```powershell
  python shared/scripts/upstream_check.py --update-baseline --repo openmotion
  ```

---

## ۶) وقتی تصمیم به ادغام/استفاده گرفته شد (چک‌لیست)

- [ ] مشخص کردن هدف دقیق: اقتباس دانش (اسکیل/Motion.md) یا راه‌اندازی ابزار جدا (Studio).
- [ ] در حالت اول: انتخاب حداکثر ۱–۲ سند/اسکیل مرتبط با نیاز واقعی، نوشتن آداپتور بومی در `.agents/skills/` + رعایت Apache-2.0/NOTICE + ثبت منبع/نسخه.
- [ ] در حالت دوم: بررسی سخت‌افزار/سرویس‌های لازم (DB/Redis/S3/Node 22.18+) و استقرار در محیط جدا و ایگنور؛ مستندسازی در `docs/upstream-libraries/openmotion.md`.
- [ ] هیچ‌گاه کلون/مدیای این ریپو در مسیرهای گیت‌ردیابی‌شده قرار نگیرد.
- [ ] در صورت تغییر وضعیت، `integration_status` در `upstreams.json` به‌روز شود. (فعلاً: `evaluated-not-integrated`.)
