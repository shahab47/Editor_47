# Editor_47 — مجموعهٔ ماژولار و هوش‌مصنوعی‌محور ادیت رسانه

مخزن رسمی: `https://github.com/shahab47/Editor_47.git`

**Editor_47** یک مخزن یکپارچه (Monorepo) شامل اسکیل‌ها، قوانین استاندارد، فایل‌های ثابت سبک (`assets/`)، لاگ تجربیات (`docs/logs/`)، پروفایل‌های قابل تنظیم و اسکریپت‌های خودکار برای ادیت پروژه‌های مختلف صوتی و تصویری توسط **هر هوش مصنوعی** (Antigravity، Claude Code، Codex، Cursor، Gemini CLI و…) روی **هر سیستم جدید** است.

---

## ۱. فلسفهٔ فولدربندی (`<project>/<medium>/`) و جداسازی «دانش» از «فایل‌های خام»

ساختار این ریپازیتوری طوری طراحی شده که هر پروژه و هر مدیوم (صدا، ویدیو، زیرنویس و…) کاملاً مستقل باشد و همزمان میان **فایل‌های ردیابی‌شده در گیت** و **پوشه‌های سنگین محلی** یک مرز کاملاً خودکار و بدون خطا وجود داشته باشد:

```text
Editor_47/
├── README.md                          # [Git ✅] راهنمای کلان معماری، قوانین نام‌گذاری و مدیریت ریپو (همین فایل)
├── AGENTS.md                          # [Git ✅] نقشهٔ ورود خودکار هوش مصنوعی روی هر سیستم
├── .agents/skills/                    # [Git ✅] مسیر‌یاب اسکیل‌ها برای کشف خودکار توسط ایجنت‌ها
├── .gitignore                         # [Git ✅] قفل دوبل عدم آپلود فایل خام + استثنای assets/
│
├── shared/                            # [فعال] بخش عمومی مشترک همه پروژه‌ها (جلوگیری از واگرایی تمپلیت‌ها)
│   ├── README.md                      # [Git ✅] مرز میان ابزارهای عمومی shared/ و assets/ اختصاصی هر تمپلیت
│   ├── assets/                        # [Git ✅] دارایی‌های عمومی قابل استفاده در چند پروژه (< 15 MB)
│   ├── channels/                      # [Git ✅] رجیستری عمومی کانال‌ها/نگاشت پروژه ← کانال (`registry.json`، بدون راز)
│   └── scripts/                       # [Git ✅] ابزارهای مشترک: env_config.py، raw_guard.py، srt_validator.py، asr_transcribe.py، color_grading_gate.py، upstream_check.py، pkg.py، channels.py
│
├── connections/                       # [فعال] اتصالات سرویس‌های بیرونی (جدا از packages/؛ kind=connection)
│   ├── README.md                      # [Git ✅] قانون بخش اتصالات، رازها و سیاست نسخه/رصد
│   ├── youtube/                       # [فعال] اتصال یوتیوب (youtubeuploader 1.26.0، چندکاناله، private_only)
│   │   ├── package.json               # [Git ✅] manifest (kind=connection، runtime=github-release-binary با SHA-256)
│   │   ├── README.md                  # [Git ✅] راه‌اندازی OAuth، کانال‌ها، متادیتای JSON و قوانین آپلود
│   │   ├── run.py                     # [Git ✅] wrapper آپلود چندکاناله/متادیتا + حالت خام + `--selftest`
│   │   └── runtime_local/             # [Git ❌ ایگنور] فقط باینری رسمی (راز/توکن کانال در channels_local/youtube/<channel-id>/)
│   └── telegram/                      # [فعال] اتصال تلگرام با حساب کاربری (Telethon 1.46.0، منبع Codeberg/PyPI)
│       ├── package.json               # [Git ✅] manifest (kind=connection، runtime=python-pip پین‌شده)
│       ├── README.md                  # [Git ✅] setup/login/status/dialogs/send و قوانین امنیتی رازها
│       ├── run.py                     # [Git ✅] CLI امن تلگرام + `--selftest` آفلاین
│       └── runtime_local/             # [Git ❌ ایگنور] بستهٔ Telethon نصب‌شده با pkg.py install telegram
│
├── channels_local/                    # [Git ❌ ایگنور با **/*_local/] رازها/توکن OAuth هر کانال: channels_local/<platform>/<channel-id>/
├── connections_local/                 # [Git ❌ ایگنور با **/*_local/] راز/نشست اتصال‌ها: connections_local/telegram/<profile>/
│
├── packages/                          # [فعال] پکیج‌های عمومی (ابزار/کتابخانه/اسکیل) با manifest و whenToUse
│   ├── README.md                      # [Git ✅] قانون پکیج، فیلدهای package.json و مرز عمومی/خصوصی
│   ├── color-grading/                 # [فعال] اسکیل ماژولار کالرگریدینگ هوشمند (دروازهٔ Opt-In + Resolve/Premiere/AE + QC مستقل)
│   │   ├── package.json               # [Git ✅] manifest (kind=skill، @editor47/color-grading، entrypoint=SKILL.md)
│   │   ├── README.md / SKILL.md       # [Git ✅] راهنما و ارکستراتور مرکزی + بارگذاری تنبل مراجع
│   │   ├── shared/                    # [Git ✅] ROADMAP، DECISION_POLICY، TEST_MATRIX، PROJECT_STATE_SCHEMA v1.1.0
│   │   └── references/                # [Git ✅] ۱۰ مرجع ماژولار (intake، scene، color-science، matching، motion، resolve، premiere، ae، qc، delivery)
│   ├── tinyasr/                       # [فعال] پکیج ASR آفلاین تلگرام (INT4، فارسی fa/en-fa — اولویت ۱ سراسری ASR)
│   │   ├── package.json               # [Git ✅] manifest (kind=tool، GPL-3.0-or-later، runtime=package-installer)
│   │   ├── README.md                  # [Git ✅] نصب، دستورهای transcribe/detect-lang/models و مجوز
│   │   ├── native_cli/main.rs         # [Git ✅] CLI نیتیو Rust بدون وابستگی بیرونی
│   │   ├── install.py / run.py        # [Git ✅] نصاب محلی و wrapper استریمی FFmpeg + JSON/SRT فارسی
│   │   └── runtime_local/             # [Git ❌ ایگنور] باینری کامپایل‌شده و مدل‌های `.tzf`/`.onnx`/`.tpar`/`.bin`
│   └── yt-dlp/                        # [فعال] پکیج دانلود ویدیو/صدا از سایت‌ها
│       ├── package.json               # [Git ✅] manifest (kind=tool، whenToUse، runtime=python-pip)
│       ├── README.md                  # [Git ✅] نصب/اجرا و قانون محل ذخیرهٔ خروجی
│       ├── run.py                     # [Git ✅] اجراکنندهٔ نسخهٔ نصب‌شده
│       └── runtime_local/             # [Git ❌ ایگنور] نصب محلی pip (`pkg.py install yt-dlp`)
│
├── docs/upstream-libraries/           # [Git ✅] قانون ثبت/رصد ریپازیتوری‌های بالا‌دستی + بازبینی هر کتابخانه + baseline (`upstreams.json`)
│
├── atiye/                             # مجموعهٔ پروژه‌های آتیه آنلاین (Atiye Online)
│   ├── README.md                      # [Git ✅] معرفی زیربخش‌های آتیه آنلاین
│   └── reels/                         # [فعال — فاز ۱] زیرنویس استاندارد .srt ریلز اینستاگرام
│       ├── README.md                  # [Git ✅] راه‌اندازی و گردش کار روی هر سیستم
│       ├── SKILL.md                   # [Git ✅] مرجع واحد پرامپت و قوانین ریلز آتیه
│       ├── docs/
│       │   ├── ROADMAP.md             # [Git ✅] نقشهٔ راه فاز ۱ (.srt) ← فاز ۲ (ویدیو آتیه تصویری)
│       │   └── logs/                  # [Git ✅] لاگ تجربیات و اصلاحات
│       ├── assets/                    # [Git ✅] فایل‌های ایستای اختصاصی برند آتیه (< 15 MB؛ آماده برای فاز ۲)
│       ├── scripts/                   # [Git ✅] ابزارهای اتصال ماژول به shared/ (`check_reels_srt.py`)
│       └── episodes/                  # [Git ❌ ایگنور] فایل‌های خام و .srt کاری هر کلیپ
│
├── sepanj/                            # مجموعهٔ برنامهٔ سپنج
│   ├── README.md                      # [Git ✅] معرفی زیربخش‌های سپنج
│   ├── podcast/                       # [فعال] ادیت چندلاینهٔ پادکست سپنج در SoundCraft
│   │   ├── README.md                  # [Git ✅] نصب و اتصال SoundCraft / FFmpeg روی سیستم جدید
│   │   ├── SKILL.md                   # [Git ✅] مرجع واحد قوانین و دستورالعمل فاز ۰ تا ۷
│   │   ├── docs/
│   │   │   ├── ROADMAP_TAXONOMY.md    # [Git ✅] دسته‌بندی کدگذاری‌شده (A..F) و نقشهٔ راه اپلیکیشن
│   │   │   └── logs/                  # [Git ✅] لاگ اجرایی و تجربیات هر اپیزود (مثلاً sepanj_06_log.md)
│   │   ├── assets/                    # [Git ✅] فایل‌های صوتی کوچک و دائمی (< 15 MB)
│   │   ├── scripts/                   # [Git ✅] اسکریپت‌های پورتابل + filler_profiles.json
│   │   └── episodes/                  # [Git ❌ ایگنور] فایل‌های خام هر اپیزود (مثلاً sepanj 7/)
│   └── video/                         # [فعال] ساخت خودکار ویدیوی «سپنج تصویری» با Remotion (1080p 1Mbps)
│       ├── README.md                  # [Git ✅] نصب خودکار ابزارها + پلاگین Remotion روی سیستم جدید
│       ├── SKILL.md                   # [Git ✅] مرجع واحد «سپنج تصویری» + حفاظت فایل خام
│       ├── docs/                      # [Git ✅] معماری بصری + لاگ تجربیات (`docs/logs/`)
│       ├── assets/                    # [Git ✅] دارایی‌های دائمی مشترک تمپلیت + پلاگین Remotion
│       ├── studio/                    # [Git ✅] پروژهٔ واحد Remotion (مشترک برای همهٔ اپیزودها)
│       ├── scripts/                   # [Git ✅] `env_config.py`، `raw_guard.py`، `prepare_sepanj.py`، `render_sepanj.py`
│       └── episodes/                  # [Git ❌ ایگنور] فایل‌های خام PSD/MP3 و خروجی هر اپیزود
│
├── reels/                             # قالب‌های مستقل تولید ریلز اینستاگرام
│   ├── README.md                      # [Git ✅] معرفی قالب‌های ریلز
│   └── voice_type_1/                  # [فعال — Reels for Voices Type 1] ریلز عمودی `1080×1920`
│       ├── README.md                  # [Git ✅] نصب و اجرای خودکار روی سیستم جدید
│       ├── SKILL.md                   # [Git ✅] دستورالعمل و مشخصات قالب تیپ ۱
│       ├── docs/                      # [Git ✅] معماری + لاگ تجربیات (`docs/logs/`)
│       ├── assets/                    # [Git ✅] آواتار پیش‌فرض دائمی
│       ├── studio/                    # [Git ✅] پروژهٔ مستقل Remotion (`VoiceReelType1.tsx`)
│       ├── scripts/                   # [Git ✅] `env_config.py`، `raw_guard.py`، `prepare_reel.py`، `render_reel.py`
│       └── episodes/                  # [Git ❌ ایگنور] فایل‌های پوستر و صدا و ویدیوی خروجی هر کلیپ
│
├── development/                       # [فعال] پچ‌های شخصی‌سازی برنامه‌های متن‌باز + دقیقاً آخرین فایل اجرایی نسخه‌دار هر برنامه
│   ├── README.md                      # [Git ✅] قوانین نگهداری پچ‌ها، قانون یک‌نسخهٔ نهایی (Single-Latest-Binary) و بازآفرینی برای AI
│   ├── _template/                     # [Git ✅] قالب استاندارد (`README.md` + `upstream.json` + `patches/`)
│   └── <app-name>/                    # برای هر برنامه: پچ‌ها در `patches/` + آخرین نسخهٔ بیلدشده (`<Edition> v<ver>.exe`)؛ کلون محلی در `upstream_local/` (ایگنور ❌)
│
└── <future-project>/                  # [توسعهٔ آینده] هر پروژهٔ جدید فقط با حروف کوچک انگلیسی و بدون فاصله
```

### قوانین دائمی ساختار، نام‌گذاری و بخش عمومی (`shared/`)
- **قانون اجباری نام‌گذاری (`lowercase`):** نام تمام پوشه‌های پروژه و مدیوم (`<project>/<medium>/`) در این مخزن باید همیشه با **حروف کوچک انگلیسی و بدون فاصله** (`lowercase` / `snake_case` / `kebab-case`) باشد — مانند `atiye/reels/`، `sepanj/podcast/`، `sepanj/video/` و `shared/`. هرگز از حروف بزرگ (مانند `Atiye/Reels`) یا فاصله برای نام مسیرهای اصلی استفاده نکنید تا روی ویندوز، مک، لینوکس و گیت‌هاب همیشه هماهنگ بماند.
- **بخش عمومی مشترک (`shared/`):** ابزارها، اسکریپت‌ها و دارایی‌های عمومی قابل استفاده در چند پروژه (مانند `env_config.py`، `raw_guard.py`، `srt_validator.py`) باید در `shared/` نگهداری شوند تا تمپلیت‌ها از هم متمایز نشوند و کد تکراری نسازید؛ فایل‌های ایستای اختصاصی **هر برند/تمپلیت** (در صورت نیاز، `< 15 MB`) در `<project>/<medium>/assets/` همان ماژول قرار می‌گیرند.
- **پکیج‌های عمومی (`packages/`):** هر ابزار/کتابخانه/اسکیل **عمومی و چندپروژه‌ای** (مثل دانلود رسانه یا روش عمومی تدوین چندنفره/چنددوربینه) در `packages/<id>/` با `package.json` و فیلد `whenToUse` می‌آید. ایجنت‌ها با `python shared/scripts/pkg.py search "<خواستهٔ کاربر>"` پکیج مناسب را پیدا می‌کنند و `install`/`run` می‌کنند؛ نصب فقط داخل پوشهٔ `*_local/` همان پکیج. دانش عمومی در پکیج می‌ماند و مشخصات اختصاصی هر پروژه (ترتیب، کادانس، مسیر اپیزود) در `<project>/<medium>/`. راهنما: [packages/README.md](packages/README.md)
- **اتصالات سرویس‌های بیرونی (`connections/`):** اتصال به حساب‌ها/سرویس‌های بیرونی (مثل یوتیوب و تلگرام) در بخش مجزای `connections/<id>/` با `kind: "connection"` نگهداری می‌شود تا با `packages/` و دسته‌های upstream قاطی نشود؛ `pkg.py` هر دو بخش را می‌شناسد (`--section connections` برای محدودکردن). راهنما: [connections/README.md](connections/README.md)
- **کانال‌ها و اعتبارنامه‌ها:** نگاشت عمومی کانال‌ها و «پروژه ← کانال» در `shared/channels/registry.json` (گیت‌شده، فقط متادیتای عمومی و بدون راز) نگهداری می‌شود و ابزار `shared/scripts/channels.py` آن را اعتبارسنجی/تشخیص می‌دهد؛ `client_secrets.json` و `request.token` هر کانال فقط در `channels_local/<platform>/<channel-id>/` (ایگنور با `**/*_local/`) ذخیره می‌شود. راز/نشست تلگرام هم فقط در `connections_local/telegram/<profile>/` (ایگنور) است. جزئیات: [connections/youtube/README.md](connections/youtube/README.md) و [connections/telegram/README.md](connections/telegram/README.md)
- **مسیریابی اسکیل و حافظهٔ پروژه (State-First):** پیش از هر کار فقط entrypoint همان دسته در `.agents/skills/` خوانده می‌شود و پیش از هر تحلیل ساختاری، وضعیت پروژه از `docs/state/<episode>/state.json` بررسی می‌شود. پروتکل کامل: [shared/docs/project_state_protocol.md](shared/docs/project_state_protocol.md) · معماری و تصمیم‌ها: [docs/superpowers/specs/2026-12-16-project-memory-and-skill-routing-design.md](docs/superpowers/specs/2026-12-16-project-memory-and-skill-routing-design.md)

---

## ۲. پروتکل مدیریت روزمرهٔ ریپازیتوری (راهنمای دقیق برای کاربر و هر هوش مصنوعی)

هر بار که می‌خواهید روی یک اپیزود یا پروژهٔ جدید در هر کامپیوتری کار کنید، **دقیقاً همین چرخهٔ ۵ مرحله‌ای** اجرا می‌شود:

### گام ۱ — دریافت آخرین نسخه پیش از شروع کار (`Pull`)
پیش از شروع ادیت، همیشه آخرین نسخهٔ قوانین، اسکریپت‌ها و فایل‌های ثابت را از گیت‌هاب بگیرید:
```bash
git pull origin main
```

### گام ۲ — قرار دادن فایل‌های خام فقط در پوشه‌های ایگنور (`episodes/` یا `*_local/`)
- کاربر فایل‌های خام اپیزود جدید را داخل **`<module>/episodes/<name>/`** (مثلاً `sepanj/podcast/episodes/sepanj 7/`) **یا** در پوشه‌ای با پسوند **`_local/`** / **`.local/`** (مثلاً `sepanj 7_local/`) قرار می‌دهد.
- هوش مصنوعی تمام خروجی‌های کاری و سنگین (فایل `.scraft`، `Backups/`، `scratch/`، زیرنویس‌های خام/لایو و فایل‌های موقت `8kHz`) را **فقط در همین پوشهٔ محلی** می‌سازد.
- به لطف قفل دوبل `.gitignore` (`**/episodes/` + `**/*_local/` + `**/*.local/` + پسوندهای رسانه‌ای سنگین)، هیچ فایل خامی هرگز به اشتباه وارد گیت نمی‌شود.

### گام ۳ — ثبت تمام تجربیات، لاگ‌ها و بهبودها فقط در پوشه‌های گیت (`Git-Tracked`)
در طول یا پایان هر پروژه، هر تجربه، گلوگاه، قانون جدید یا اصلاح الگوریتم باید **فقط در مسیرهای زیر که روی گیت‌هاب ذخیره می‌شوند** ثبت شود:

| نوع محتوا | مسیر دقیق ذخیره در گیت |
|---|---|
| لاگ اجرایی، زمان‌بندی‌ها و درس‌آموخته‌های هر اپیزود | `<module>/docs/logs/<episode>_log.md` |
| تغییر قوانین عملیاتی یا مراحل اجرا | `<module>/SKILL.md` |
| افزودن/تغییر زیرکدهای دسته‌بندی یا نقشهٔ راه اپلیکیشن | `<module>/docs/ROADMAP_TAXONOMY.md` |
| اصلاح یا افزودن ابزار و پروفایل‌های JSON | `<module>/scripts/` |
| فوتیج‌ها، لوگوها یا صداهای **ثابت و دائمی** (`< 15 MB`) | `<module>/assets/` |
| پچ‌های شخصی‌سازی برنامه‌های متن‌باز (`*.patch` + `upstream.json` + شرح کامل) | `development/<app-name>/` *(سورس اصلی فقط در `upstream_local/` ایگنور ❌)* |
| ابزارها، اعتبارسنج‌ها و دارایی‌های **عمومی و مشترک** بین چند پروژه | `shared/scripts/` یا `shared/assets/` |
| ابزار/کتابخانه/اسکیل **عمومی چندپروژه‌ای** با manifest و `whenToUse` (مثل دانلود رسانه) | `packages/<id>/` *(نصب runtime فقط در `packages/<id>/*_local/` ❌)* |
| نقشهٔ ورود خودکار و مسیر‌یاب اسکیل‌ها برای هوش مصنوعی | `AGENTS.md` *(ریشه)* و `.agents/skills/` |
| تغییر ساختار کلی مخزن یا نحوهٔ مدیریت ریپو | `README.md` *(ریشه)* |

### گام ۴ — همگام‌سازی قوانین و اسکیل محلی (در صورت نیاز)
- هر زمان `SKILL.md` تغییر کرد، همزمان بررسی شود که با `docs/` (مثل `ROADMAP.md` یا `ROADMAP_TAXONOMY.md`) و `README.md` همان بخش تعارضی (Conflict) نداشته باشد.
- اسکیل‌های `.agents/skills/` همیشه به‌صورت مسیر‌یاب به `SKILL.md` اصلی همان ماژول ارجاع دهند تا نسخهٔ تکراری و متعارض ساخته نشود؛ اگر روی سیستمِ فعلی، اسکیل در مسیر سراسری ایجنت نصب شده (مثلاً `~/.gemini/config/skills/sepanj-podcast-editor`)، پوشهٔ `<module>/` با آن همگام بماند.

### گام ۵ — چک ایمنی پیش از کامیت و انتشار روی گیت‌هاب (`Verify -> Commit -> Push`)
پیش از هر کامیت، هوش مصنوعی **موظف است** خروجی `git status --short` را بررسی کند:
```bash
git status --short
```
- **شرط اجباری پیش از کامیت:** در خروجی `git status` نباید **هیچ** پوشهٔ `episodes/`، `*_local/` یا فایل سنگین رسانه‌ای خارج از `assets/` دیده شود و تک‌تک فایل‌های داخل `assets/` باید زیر `15 MB` باشند.
- پس از تایید، کامیت شفاف و پوش روی `main`:
```bash
git add .
git commit -m "<module>: concise summary of changes/lessons"
git push origin main
```

---

## ۳. خط قرمزهای الزامی برای هوش مصنوعی (AI Governance Checklist)

### 🛑 خط قرمز شماره ۱ — حفاظت ۴-دروازه‌ای از فایل‌های خام (ممنوعیت مطلق حذف/بازنویسی!)
**هیچ هوش مصنوعی و هیچ اسکریپتی تحت هیچ شرایطی حق حذف، جابه‌جایی، تغییر نام یا بازنویسی فایل‌های خام هیچ پروژه‌ای** (فایل‌های گویندگان، ویس مهمان‌ها، آهنگ‌ها، فوتیج ویدیویی، پوشه‌های `assets/`، `ahang/`، `Mihman/` و ریشهٔ هر اپیزود) را ندارد. این قانون با **۴ دروازهٔ مستقل** تضمین شده است:
1. **دروازهٔ ۱ (قفل کرنل سیستم‌عامل — `raw_guard.py lock`):** به‌محض شروع کار (`ep_init.py`) تمام فایل‌های خام پروژه به‌صورت خودکار **Read-Only** (`attrib +R` / `chmod a-w`) قفل و شناسنامهٔ دقیق آن‌ها (حجم + هش `SHA-256`) در `scratch/_raw_manifest.json` ثبت می‌شود.
2. **دروازهٔ ۲ (گارد کدی مسیر واقعی — `safe_remove` و `assert_not_raw_output`):** هیچ اسکریپتی حق استفادهٔ مستقیم از `os.remove`/`rmtree` ندارد؛ تنها تابع مجاز `raw_guard.safe_remove` است که مسیر واقعی (`normcase(realpath)`) را چک کرده و فقط حذف فایل‌های موقتِ کاملاً داخل `scratch/` را مجاز می‌داند (مقاوم به `../`، Symlink و حروف بزرگ/کوچک ویندوز).
3. **دروازهٔ ۳ (تایید سلامت خودکار — `verify_episode.py`):** در هر بار راستی‌آزمایی، وجود، حجم، اثرانگشت `SHA-256` و فعال بودن قفل Read-Only تمام فایل‌های خام کنترل می‌شود (`RAW INTEGRITY: OK`).
4. **دروازهٔ ۴ (قانون شِل برای هوش مصنوعی):** اجرای `Remove-Item -Force`، `rm -f`، `del /F` یا `attrib -R` روی **هر مسیری خارج از `<episode>/scratch/`** مطلقاً ممنوع است (پاکسازی موقت فقط داخل `scratch/` مجاز است).

### سایر خط قرمزهای مدیریت مخزن
- ✅ **همیشه قبل از ادیت** فایل `README.md` و `SKILL.md` همان زیرپروژه را کامل بخوان و `python <module>/scripts/env_config.py` را تست کن.
- ✅ **همیشه مستندات و لاگ‌های اپیزود** (`*_log.md`) را در `docs/logs/` (داخل گیت) بنویس تا دانش و تجربیات روی کامپیوترهای بعدی ۱۰۰٪ حفظ شوند.
- ✅ **همیشه فقط در محدودهٔ ماژول خواسته‌شده کار کن** (مثلاً هنگام کار روی `sepanj/podcast/` به `sepanj/video/` یا سایر پروژه‌ها دست نزن).
- ✅ **همیشه ابزارها و فایل‌های مشترک چندپروژه‌ای را در `shared/` قرار بده** تا تمپلیت‌ها با هم واگرایی و تکرار پیدا نکنند (`assets/` هر ماژول فقط برای فایل‌های ایستای `< 15 MB` اختصاصی همان برند است).
- ✅ **همیشه نام تمام پروژه‌ها و مدیوم‌ها را با حروف کوچک انگلیسی و بدون فاصله (`lowercase`) بنویس** (مثل `atiye/reels/` و `sepanj/podcast/`).
- ❌ **هرگز** فایل راهنما، `RULES.md`، `SKILL.md`، اسکریپت یا `PROCESS_LOG.md` را داخل `episodes/` یا `*_local/` نگذار (در گیت ذخیره نمی‌شود و گم می‌شود!).
- ❌ **هرگز** فایل خام اپیزود، ویس مهمان تک‌اپیزودی یا آهنگ‌های اختصاصی یک اپیزود را داخل `assets/` نریز (`assets/` فقط برای فایل‌های کوچکِ دائمی و مشترکِ همهٔ اپیزودهاست).
- ❌ **هرگز** مسیرهای ثابت مختص یک کامپیوتر (مثل `C:\Users\...`) را در اسکریپت‌ها هاردکد نکن؛ همیشه از `env_config.py` استفاده کن.
- ❌ **هرگز** کل سورس برنامه‌های متن‌باز یا پوشه‌های `*_local/` و `dist/` را در `development/` کامیت نکن؛ فقط پچ‌ها (`*.patch`)، ماژول‌های سبک `overlay/`، مستندات و **دقیقاً یک فایل اجرایی (فقط آخرین نسخه با نام دقیق `<Edition Name> v<version>.exe`، مثلاً `SoundCraft 47 v0.21.0-47.8.exe`)** داخل `development/<app>/` نگه داشته می‌شود. هنگام ساخت نسخهٔ جدیدتر، فایل نسخهٔ قبلی حتماً حذف و جایگزین می‌شود و هرگز نام‌های موقت مثل `-new.exe` مجاز نیستند (حفظ خودکار توسط `.githooks/` و `Sync-LatestBinary.ps1` + انتشار همزمان روی [GitHub Releases](https://github.com/shahab47/Editor_47/releases)).

---

## ۴. وضعیت فعلی ماژول‌ها و استاندارد اضافه کردن پروژهٔ جدید

| مسیر | وضعیت | توضیح |
|---|---|---|
| [`shared/`](shared/) | ✅ **فعال** | بخش عمومی مشترک همهٔ پروژه‌ها (`env_config.py`، `raw_guard.py`، `srt_validator.py`) + `AGENTS.md` |
| [`atiye/reels/`](atiye/reels/) | ✅ **فعال (فاز ۱)** | زیرنویس فارسی استاندارد `.srt` ریلز اینستاگرام آتیه آنلاین (تک‌خطی، تقطیع معنایی، کنترل خودکار؛ آمادهٔ توسعه به رندر ویدیو در فاز ۲) |
| [`bistoori/`](bistoori/) و [`bistoori/video/`](bistoori/video/) | ✅ **فعال (`Video-First`)** | بیستوری تصویری در **FilmCraft 47** (مولتی‌کمرای زنده، ۵ اسلات، حذف نشتی، `-16 LUFS`، زیرنویس فارسی مقاوم به کات با `fcproj_twin.py`) ← استخراج و تکمیل نسخهٔ صوتی در **SoundCraft** (با ۳ موسیقی میانی) |
| [`sepanj/podcast/`](sepanj/podcast/) | ✅ **فعال و کامل (`v3.0`)** | ادیت فوق‌سریع، غیرمخرب و ۰-دریفتِ پادکست چندلاینهٔ سپنج با **SoundCraft** |
| [`sepanj/video/`](sepanj/video/) | ✅ **فعال و کامل (`v1.0`)** | ساخت خودکار ویدیوی «سپنج تصویری» (`1080p @ 30fps, 1 Mbps`) از `.psd` + صدا با **Remotion** |
| [`reels/voice_type_1/`](reels/voice_type_1/) | ✅ **فعال و کامل (`v1.0`)** | قالب مستقل **Reels for Voices Type 1** (`1080×1920`، زوم ۱۰٪، نورپردازی و پلیر اینستاگرام) |
| [`development/`](development/) | ✅ **فعال (`SoundCraft 47 v0.21.0-47.8`)** | نگهداری پچ‌های مستقل (`.patch` + ماژول‌های `overlay/`)، آخرین نسخهٔ اجرایی (`SoundCraft 47 v0.21.0-47.8.exe`) و سیستم بیلد قابل تکرار — شامل [`development/soundcraft/`](development/soundcraft/) با ۱۸ پچ و آیکون اختصاصی `47` (کلون سورس اصلی فقط در `upstream_local/` ایگنورشده) |
| پروژه‌های آینده (مثل زیرنویس اینستاگرام) | ⏳ رزرو برای آینده | هر پروژه به‌صورت پوشهٔ مستقل در ریشه اضافه خواهد شد |

**قالب استاندارد هر ماژول جدید در آینده:**
هر ماژول جدیدی که به `Editor_47` اضافه می‌شود دقیقاً همین ۵ بخش را دارد:
`README.md` + `SKILL.md` + `docs/` (شامل `docs/logs/`) + `assets/` + `scripts/` (و پوشهٔ کاری ایگنورشدهٔ `episodes/`).

---

## ۵. راه‌اندازی سریع روی کامپیوتر جدید (Clone + اولین Push)

```powershell
# ۱. کلون کردن مخزن روی سیستم جدید:
git clone https://github.com/shahab47/Editor_47.git
cd Editor_47

# ۲. تست سلامت ابزارهای سیستم برای پادکست سپنج:
python sepanj/podcast/scripts/env_config.py
```
- *(نکتهٔ بار اول روی ویندوز)*: اگر برای اولین بار روی یک سیستم جدید `git push` می‌زنید، دستور را یک‌بار در ترمینال تعاملی ویندوز اجرا کنید تا پنجرهٔ مرورگر **Git Credential Manager** باز شده و لاگین گیت‌هاب شما را ذخیره کند؛ از آن به بعد تمام پوش‌ها خودکار انجام می‌شوند.

```powershell
# ۳. تست سلامت ابزارهای عمومی و زیرنویس ریلز آتیه آنلاین:
python shared/scripts/env_config.py --require ffmpeg,ffprobe
python shared/scripts/raw_guard.py selftest
python shared/scripts/upstream_check.py --selftest
python shared/scripts/pkg.py --selftest
python shared/scripts/color_grading_gate.py --selftest
python atiye/reels/scripts/check_reels_srt.py --selftest

# ۳٫۱. نصب پکیج عمومی TinyASR (اولویت ۱ سراسری ASR) و تست زنجیرهٔ ۳-سطحی (TinyASR -> Active AI -> Whisper):
python shared/scripts/pkg.py install tinyasr
python shared/scripts/pkg.py run tinyasr --version
python shared/scripts/pkg.py run tinyasr --selftest
python shared/scripts/asr_transcribe.py --selftest
python shared/scripts/asr_transcribe.py status

# ۳٫۲. نصب پکیج عمومی yt-dlp (دانلود ویدیو/صدا) فقط در پوشهٔ ایگنور runtime_local:
python shared/scripts/pkg.py install yt-dlp
python shared/scripts/pkg.py run yt-dlp --version

# ۳٫۳. نصب اتصال یوتیوب (آپلود یوتیوب) فقط باینری در runtime_local:
python shared/scripts/pkg.py install youtube
python shared/scripts/pkg.py run youtube -version
python shared/scripts/channels.py --selftest
python shared/scripts/pkg.py run youtube --selftest
# راه‌اندازی OAuth، کانال‌ها/رجیستری و متادیتای JSON: connections/youtube/README.md

# ۳٫۴. نصب اتصال تلگرام (حساب کاربری، Telethon 1.46.0) در runtime_local و تست آفلاین:
python shared/scripts/pkg.py install telegram
python shared/scripts/pkg.py run telegram --version
python shared/scripts/pkg.py run telegram --selftest
# setup/login تعاملی و api_id/api_hash: connections/telegram/README.md (رازها فقط در connections_local/telegram/)

# ۴. تست و نصب خودکار ابزارهای «سپنج تصویری» (Remotion، FFmpeg، پایتون و پلاگین):
python sepanj/video/scripts/env_config.py --bootstrap
python sepanj/video/scripts/raw_guard.py selftest

# ۵. تست و نصب خودکار ابزارهای ریلز صوت‌محور تیپ ۱:
python reels/voice_type_1/scripts/env_config.py --bootstrap
python reels/voice_type_1/scripts/raw_guard.py selftest

# ۶. فعال‌سازی هوک‌های خودکار همگام‌سازی آخرین نسخهٔ اجرایی (یک‌بار پس از کلون):
git config core.hooksPath .githooks

# ۷. ساخت نسخهٔ شخصی‌سازی‌شدهٔ SoundCraft 47 (v0.21.0-47.8) روی هر سیستم ویندوز:
cd development\soundcraft
.\check-patches.cmd
.\build.cmd
```
