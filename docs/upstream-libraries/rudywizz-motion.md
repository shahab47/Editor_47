# `rudywizz-motion` — بازبینی ریپازیتوری بالا‌دستی برای Editor_47

> **آدرس:** https://github.com/Rudywizz/rudywizz-motion
> **مجوز:** MIT
> **نسخهٔ ثبت‌شده در baseline:** `package.json` = `2.3.0` (نسخهٔ npm: `rudywizz-motion`)
> **وضعیت در Editor_47:** 🟡 بررسی‌شده — هنوز ادغام/نصب نشده
> **تاریخ بازبینی:** 2026-12-16
> **رصد ماشینی:** `python shared/scripts/upstream_check.py --repo rudywizz-motion`

---

## ۱) چیست و چه چیزی دارد

کتابخانه/پلاگین «موشن‌گرافیک سینمایی از روی کد» شامل **CLI + مجموعهٔ اسکیل‌های Claude Code** (`.claude-plugin/` + ۴۵ پوشهٔ `skills/<name>/SKILL.md`):

- **موتور اختصاصی** در `skills/rudywizz-motion/engine/` (فایل ورودی `cli.mjs`): رندر قطعی (deterministic) با **Playwright + کروم headless + WebGL2/Canvas → FFmpeg**؛ همان ورودی همیشه همان ویدیو را می‌دهد.
- **۴۲ استایل** در `skills/rudywizz-motion/styles/<name>/style.js`: تایپوگرافی کینتیک، تایتل‌های سه‌بعدی، `lower-third`، `captions`، `chat-story`، `countdown`، `bar-chart`، `map-route` (نقشه/مسیر با داده‌های کشورها)، `history`/`parchment`، `neon-sign`، `story-3d`، `room`، `presenter`، `reel` و… .
- **۲۱ قالب آماده** در `skills/rudywizz-motion/templates/*.json` (مثلاً `podcast-clip`، `launch`، `showreel`، `youtube-intro`، `one-take`، `travel-reel`).
- **۳۲ حرکت دوربین** (از `drift` و `push-in` تا `orbit`، `crane-up`، `dive`، `bullet-time`، `rack-focus` و زنجیرهٔ چند حرکتی)، **۲۳ ترنزیشن** (`whip`، `burn`، `travel`، `glitch`، …)، **۷ look** روی تصویر (`engrave`، `sketch`، `duotone`، …)، **۱۰ گرید رنگی**، **۱۵ افکت صوتی کدمحور** و موسیقی سنتزی (`upbeat` / `chill` / `retro` / `cinematic`).
- **خروجی با آلفا** برای لایه‌گذاری: `--alpha --out file.mov` (ProRes 4444) یا `.webm` (VP9).
- **Spec متنی JSON برای کل ویدیو:** `{ "format": "9:16", "scenes": [ { "style": "...", "text": "...", "camera": "...", "transition": {...} } ] }`.

نیازمندی‌ها: Node.js ≥ 18 (توصیهٔ خود پروژه) + `ffmpeg` + Chromium/WebGL2؛ تنها وابستگی npm آن `playwright` است (مرورگر با `npx playwright install chromium` یا `RM_CHROME` به کروم سیستم وصل می‌شود).

---

## ۲) چه چیزی برای Editor_47 ارزش دارد

| قابلیت | کاربرد در پلتفرم ما |
|---|---|
| `--alpha` overlay (lower-third / captions / CTA / title) | لایهٔ موشن‌گرافیک روی خروجی Remotion سپنج-تصویری یا ریلزهای صوتی؛ ترکیب با FFmpeg در پایپ‌لاین پایتون |
| تایتل‌های کینتیک / اینترو / ترنزیشن | تیزر و اینتروی شبکه‌های اجتماعی، ویدیوی معرفی محصول |
| `map-route` و انیمیشن نقشه | ویدیوهای مستند/جغرافیایی (مثلاً مسیر سفر در ریلز) |
| `captions` / `lower-third` / `chat-story` | استایل‌های آمادهٔ زیرنویس و کارت مهمان (با شرط تست فارسی در بخش ۴) |
| Spec JSON ترکیب صحنه‌ها | الگوی خوب برای نگهداری توضیحی صحنه‌ها در گیت کنار `state.json` |
| `.claude-plugin/marketplace.json` و ۴۵ اسکیل | قابل نصب در Claude Code به‌صورت پلاگین سراسری؛ برای ایجنت‌های ما فقط به‌عنوان مرجع/آداپتور |

**جایگاه در پشتهٔ ما:** یک **رندرر مستقل و مکمل** است، نه کتابخانهٔ React/Remotion. نباید انتظار داشت کامپوننت‌هایش داخل `sepanj/video/studio` یا `reels/voice_type_1/studio` import شوند؛ `style.js`ها به موتور خودشان (Canvas/WebGL و shaderها) گره خورده‌اند.

---

## ۳) بهترین راه‌های ادغام (به ترتیب اولویت)

### مسیر A — مولد لایهٔ آلفادار با CLI (کم‌ریسک‌ترین، پیشنهادی)
کلون محلی **فقط** در پوشهٔ ایگنورشدهٔ `*_local/` (مثلاً `docs/upstream-libraries/rudywizz_local/` — طبق `.gitignore` کامیت نمی‌شود؛ هرگز داخل `assets/` یا `studio/` کپی نشود):

```powershell
npm install --no-audit --no-fund
node skills/rudywizz-motion/engine/cli.mjs doctor          # Node / ffmpeg / browser / WebGL2
node skills/rudywizz-motion/engine/cli.mjs list            # فهرست زندهٔ استایل‌ها و قالب‌ها
node skills/rudywizz-motion/engine/cli.mjs still lower-third --text "..." --at 4 --size 540 --out check.png
node skills/rudywizz-motion/engine/cli.mjs render lower-third --text "..." --alpha --out lower.mov
```

- خروجی را در `episodes/<episode>/scratch/` (ایگنور) بسازید؛ سپس در اسکریپت رندر ما (مثل `sepanj/video/scripts/render_sepanj.py` یا `reels/voice_type_1/scripts/render_reel.py`) با فیلتر `overlay` در FFmpeg روی ویدیوی نهایی بیندازید.
- برای هر افکت، JSON کوچک `*.spec.json` را کنار فایل‌های موقت اپیزود نگه دارید تا قابل بازتولید باشد.
- مستقل از Node/Remotion استودیوهای ماست؛ هیچ تغییری در `package.json` استودیوها لازم نیست.

### مسیر B — ویدیوی کامل با Spec JSON (برای اینترو/تیزر/ریلز مستقل)
```powershell
node skills/rudywizz-motion/engine/cli.mjs still comp.json --at 2.5 --size 540 --out check.png
node skills/rudywizz-motion/engine/cli.mjs render comp.json --out out.mp4
```
برای ویدیوی مستقل (نه لایه روی ویدیوی موجود) مناسب است؛ خروجی در پوشهٔ اپیزود/پروژهٔ ایگنور تحویل شود.

### مسیر C — اسکیل/پلاگین برای ایجنت‌ها (اختیاری)
- نصب سراسری پلاگین در Claude Code از `.claude-plugin/marketplace.json` ممکن است، ولی **کپی ۴۵ اسکیل upstream در `.agents/skills/` ممنوع** است (قانون مسیریابی و تک‌مرجعی اسکیل‌های مخزن).
- اگر تصمیم به استفادهٔ رایج گرفتیم، **یک** اسکیل آداپتور در `.agents/skills/` بنویسیم که فقط دستورهای CLI بالا را با مسیر `*_local/` و قواعد خروجی اپیزود صدا بزند (و مسیر bash/Linux اسکیل‌های اصلی را به PowerShell/مسیرهای ما ترجمه کند).

### مسیر D — پورت کردن استایل‌ها به Remotion
توصیه نمی‌شود: کد استایل‌ها به موتور WebGL/Canvas و `host.js`/`timeline.js` وابسته است؛ پورت آن‌ها کپی‌کاری سنگین و از دست دادن آپدیت‌های upstream است.

---

## ۴) محدودیت‌ها و ریسک‌ها

1. **فارسی/RTL تأیید نشده (دروازهٔ اصلی):** فونت‌های همراه فقط لاتین/Latin-ext هستند؛ زبان‌های پشتیبانی‌شدهٔ تبلیغ‌شده لاتین، ترکی (حتی casing ترکی خودکار)، ویتنامی، سیریلیک، یونانی و دواناگری است. **فارسی/عربی در فهرست نیست.** برای متن فارسی باید چسبان‌شدن حروف، نیم‌فاصله، ترتیب راست‌به‌چپ و فونت فارسی (مثل Vazirmatn) با رندر آزمایشی واقعی تست شود؛ تا آن زمان فقط روی افکت‌های غیرمتنی یا پوشش روی عناصر گرافیکی حساب کنید.
2. **وب‌رندرر دوم:** Playwright + Chromium جدا (چند صد مگابایت) و WebGL2 لازم دارد؛ هم‌زمان/موازی با Chromium ریموشن ما یک وابستگی سنگین اضافه است. روی سیستم بدون GPU رندر کند است (خود پروژه برای نقشه/ویدیوی طولانی `--jobs` و GPU را پیشنهاد می‌کند).
3. **ویندوز:** اسکیل‌های upstream و دستورهای نمونه bash-محور و `${CLAUDE_SKILL_DIR}` دارند؛ CLI `cli.mjs` کراس‌پلتفرم است اما همهٔ دستورها باید در PowerShell با نقل‌قول درست فارسی تست شوند.
4. **خروجی آلفا سنگین است:** ProRes 4444 حجم زیادی می‌گیرد؛ برای لایهٔ کوتاه قابل قبول است، WebM VP9 گزینهٔ سبک‌تر است.
5. **ویرایش صدا نیست:** میکس ساده/موسیقی سنتزی و SFX دارد ولی EQ، دینویز، لودنس و مدیریت میکس چندلاینه ندارد؛ SoundCraft و پایپ‌لاین صوتی ما سر جای خودشان می‌مانند.
6. **زیرنویس SRT خروجی ندارد:** `captions` روی زمان‌بندی متن کار می‌کند؛ از SRT فعلی باید به spec تبدیل شود.
7. **مجوز:** خود ریپو MIT است؛ `THIRD_PARTY_NOTICES.md` و فونت‌ها (`engine/fonts/LICENSE-FONTS.txt`) را در توزیع/ادغام لحاظ کنید و دارایی‌های دمو (`assets/demo`, CC0) را جدا مدیریت کنید.
8. **اندازه و سرعت تغییر:** حدود ۶۴ مگابایت ریپو؛ نسخهٔ ۲.۳.۰ فعال و در حال رشد (نسخه‌های ۲.۲/۲.۳ در همین ماه) — پس رصد آپدیت لازم است.

---

## ۵) رصد به‌روزرسانی (چه چیزی و چطور)

در `upstreams.json` این کالکشن‌ها بر اساس درخت فایل‌های گیت‌هاب رصد می‌شوند:

| کالکشن | الگوی فایل | استخراج | تعداد baseline (2026-12-16) |
|---|---|---|---|
| `skills` | `skills/*/SKILL.md` | نام پوشه | 45 |
| `styles` | `skills/rudywizz-motion/styles/*/style.js` | نام پوشه | 42 |
| `templates` | `skills/rudywizz-motion/templates/*.json` | نام فایل | 21 |

فایل‌های حساس رصدشده: `package.json`، `CHANGELOG.md`، `LICENSE`، `.claude-plugin/plugin.json`، `skills/rudywizz-motion/SKILL.md`، `skills/rudywizz-motion/DIRECTOR.md`.

```powershell
python shared/scripts/upstream_check.py --repo rudywizz-motion
```

- اگر `UPDATED` دید: استایل/اسکیل/قالب جدید یا فایل حساس تغییر کرده؛ تغییرات را در GitHub ببینید (`https://github.com/Rudywizz/rudywizz-motion/compare/<commit-قدیم>...<commit-جدید>`)، این سند را به‌روز کنید و سپس baseline را بپذیرید:
  ```powershell
  python shared/scripts/upstream_check.py --update-baseline --repo rudywizz-motion
  ```
- اگر `UP-TO-DATE` بود، کاری لازم نیست (فقط ۱ درخواست API برای چک commit).

---

## ۶) وقتی تصمیم به ادغام گرفته شد (چک‌لیست)

- [ ] در یک شاخه/ورک‌تری جدا، کلون محلی در `docs/upstream-libraries/rudywizz_local/` (ایگنور) و `npm install` + `doctor`.
- [ ] تست فارسی: `render lower-third --text "نام فارسی / نقش" --alpha` و یک تایتل کینتیک فارسی با فونت فارسی؛ بررسی چسبان‌شدن و جهت.
- [ ] اندازه‌گیری زمان رندر روی این سیستم ویندوزی بدون/با GPU.
- [ ] نوشتن اسکریپت wrapper پایتونی (مثلاً در `shared/scripts/` یا اسکریپت رندر همان ماژول) با ورودی‌های spec و خروجی در `scratch/`.
- [ ] مستندسازی در README/SKILL ماژول مصرف‌کننده و تغییر `integration_status` این ریپو در `upstreams.json` به `integrated`.
- [ ] بررسی مجوز/noticeها در صورت توزیع خروجی یا کپی کد.
