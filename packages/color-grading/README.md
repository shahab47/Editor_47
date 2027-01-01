# پکیج عمومی کالرگریدینگ هوشمند Editor_47 (`packages/color-grading/`)

نسخه: `1.1.0` (اقتباس و یکپارچه‌سازی بومی از `color-grading-agent-system v1.0.0` با معماری `Editor_47`)  
نوع پکیج: `skill` (`@editor47/color-grading`)  
سیاست سراسری: [`shared/docs/color_grading_policy.md`](../../shared/docs/color_grading_policy.md)  
ابزار صفر-توکن همراه: [`shared/scripts/color_grading_gate.py`](../../shared/scripts/color_grading_gate.py)

---

## ۱. فلسفهٔ طراحی در Editor_47 (چرا این ساختار؟)

1. **تک‌ورودی سبک (Zero Prompt Bloat):** به‌جای ریختن ۱۰ اسکیل جداگانه در `.agents/skills/` (که روی مکالمات صوتی/متنی هم توکن مصرف می‌کرد)، فقط **یک مسیر‌یاب سبک** در [`.agents/skills/color-grading-agent/SKILL.md`](../../.agents/skills/color-grading-agent/SKILL.md) ثبت شده و کل معماری ماژولار اینجا در `packages/color-grading/` نگهداری می‌شود تا ایجنت در هر مرحله **فقط فایل `references/<stage>.md` مورد نیاز همان مرحله** را بخواند.
2. **دروازهٔ اجباری Opt-In (یک‌بار پرسش، صفر اجرای ناخواسته):** پیش از هرگونه کالرگریدینگ یا رندر نهایی هر پروژهٔ تصویری، ابزار `color_grading_gate.py status` چک می‌شود. اگر وضعیت `pending` باشد، ایجنت **دقیقاً یک‌بار** از کاربر می‌پرسد که آیا می‌خواهد کالرگریدینگ انجام شود یا نه؛ تصمیم (`accept` / `decline` / `defer`) ذخیره می‌شود تا هرگز دوباره پرسیده نشود و هرگز بدون تأیید کاربر اجرا نشود.
3. **ضد دوباره‌کاری (`Zero-Redundancy Bridge`):**
   - هش فایل‌های خام را از `scratch/_raw_manifest.json` (`raw_guard.py`) بازاستفاده می‌کند (صفر هش مجدد روی ده‌ها گیگابایت ویدیو).
   - فرادادهٔ `ffprobe` را به ازای `(path, size, mtime)` در `color_state.json` کش می‌کند.
   - پروکسی‌های ساخته‌شده توسط `build_proxies.py` و نقشهٔ تایم‌لاین `fcproj_twin.py` / `build_report.json` را بازاستفاده می‌کند.
   - برای کانتکت‌شیت و نمونه‌برداری زمانی (`start/25%/50%/75%/end`) از [`shared/scripts/contact_sheet.py`](../../shared/scripts/contact_sheet.py) استفاده می‌کند (~۷۵٪ صرفه‌جویی توکن بصری).
   - دستور `color_grading_gate.py plan` بر اساس نوع پروژه و NLE مراحل غیرضروری را خودکار رد (`SKIPPED`) یا بازاستفاده (`REUSED`) می‌کند (مثلاً در تک‌دوربینهٔ ثابت، `shot-camera-matching`، `motion-aware-grading` و `after-effects-color-workflow` رد می‌شوند!).
4. **پوشش کامل پشتهٔ واقعی Editor_47:** علاوه بر **Premiere Pro** و **After Effects** (از مشخصات اصلی)، جریان کار بومی **DaVinci Resolve Studio (`21.1+`)** — شامل `Color Groups (Group Pre-Clip)`، LUTهای سه‌بعدی `.cube`، ممیزی ۴-اسکوپی، محافظت از اسلات‌های برند، سیاست On-Demand MCP و بکاپ `.drp` — و قواعد پروژه‌های **FilmCraft 47 / Remotion** به‌صورت کامل اضافه شده است.

---

## ۲. نقشهٔ فایل‌های پکیج

```text
packages/color-grading/
├── package.json                                  # Manifest پکیج (kind=skill، whenToUse، tasks)
├── README.md                                     # همین فایل
├── SKILL.md                                      # ارکستراتور و مسیریاب مرکزی (تنها نقطهٔ ورود!)
├── shared/
│   ├── ROADMAP.md                                # نقشهٔ راه فاز ۰ تا ۷ + دروازه‌های Gate 0..5
│   ├── DECISION_POLICY.md                        # سطوح اطمینان HIGH/MEDIUM/LOW و قواعد توقف اجباری
│   ├── TEST_MATRIX.md                            # ماتریس تست ۱۳-لایه، نمونه‌برداری زمانی و ΔE
│   ├── SKILL_DEPENDENCIES.md                     # نمودار وابستگی و چرخهٔ Rollback
│   ├── PROJECT_STATE_SCHEMA.json                 # اسکیما v1.1.0 وضعیت پروژهٔ کالرگریدینگ
│   ├── EXAMPLE_MULTI_CAMERA_INTERVIEW.json       # نمونهٔ نقشهٔ مصاحبهٔ ۵-دوربینه
│   └── REFERENCES.md                             # مراجع فنی رسمی (Resolve, Premiere, AE, ACES/OCIO)
└── references/                                   # مراجع ماژولار (فقط هنگام نیاز هر مرحله خوانده شوند!)
    ├── project-intake-conform.md                 # فاز ۰ و ۲: inventory، ffprobe، VFR/HDR/Log و conform
    ├── scene-camera-analysis.md                  # فاز ۱: تحلیل صحنه، نور، camera map و contact sheet
    ├── color-science-policy.md                   # فاز ۲ و ۳: pipeline، input/working/output و look policy
    ├── shot-camera-matching.md                   # فاز ۴: تطبیق چنددوربینه، گروه‌بندی مکانی و continuity
    ├── motion-aware-grading.md                   # فاز ۴: سیاست دوربین ثابت vs متحرک و پایداری زمانی
    ├── davinci-resolve-color-workflow.md         # فاز ۵ (اولویت ۱ Editor_47): Resolve Studio Color Groups و اسکوپ‌ها
    ├── premiere-color-workflow.md                # فاز ۵: Premiere Pro UXP/Lumetri/Clip Modify/Scopes
    ├── after-effects-color-workflow.md           # فاز ۵ (فقط VFX/تیتراژ/کامپوزیت): AE OCIO/ACES و round-trip
    ├── quality-control.md                        # فاز ۶ (مستقل): QC شش‌بخشی، شدت خطا و الزام Rollback
    └── delivery-archive.md                       # فاز ۷: تحویل، مانفیست، چک‌سام و بازگشت‌پذیری
```

---

## ۳. شروع سریع (`Quick Start`)

```powershell
# ۱) بررسی وضعیت تصمیم کاربر برای این اپیزود (جلوگیری از پرسش یا کار تکراری)
python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"

# ۲) ثبت تصمیم کاربر پس از پرسش یک‌باره
#    اگر کاربر رد کرد:
python shared/scripts/color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision decline
#    اگر کاربر تأیید کرد (مثلاً تطبیق فنی در داوینچی):
python shared/scripts/color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision accept --scope technical_match --nle resolve --project-type multicam_interview

# ۳) دریافت نقشهٔ حداقلی و ضدتکرار مراحل + فهرست دقیق مراجع لازم
python shared/scripts/color_grading_gate.py plan --episode-dir "<EPISODE_DIR>" --camera-count 3

# ۴) استخراج/کش فرادادهٔ واقعی رسانه با ffprobe (با بازاستفاده از _raw_manifest.json)
python shared/scripts/color_grading_gate.py intake --episode-dir "<EPISODE_DIR>" --media-dir "<EPISODE_DIR>/01_raw"

# ۵) نمونه‌برداری زمانی ۵-فریمی (start/25%/50%/75%/end) + یک کانتکت‌شیت واحد برای QA
python shared/scripts/color_grading_gate.py sample-frames --episode-dir "<EPISODE_DIR>" --media "<clip.mp4>" --shot-id "shot_01"

# ۶) تست آفلاین سلامت کل ابزار و اسکیما
python shared/scripts/color_grading_gate.py --selftest
```

---

## ۴. اصل ایمنی و محدودیت‌های شفاف
- هیچ عملیات مخرب یا بازنویسی فایل خام (`overwrite`) مجاز نیست؛ فایل‌های خام توسط [`shared/scripts/raw_guard.py`](../../shared/scripts/raw_guard.py) قفل می‌مانند و هر تغییر روی checkpoint نسخه‌دار انجام می‌شود.
- این پکیج ادعای API جادویی برای کنترل تمام پارامترهای Premiere/After Effects/Resolve ندارد؛ ایجنت باید قابلیت واقعی نسخهٔ نصب‌شده را بررسی کند، از API مستند استفاده نماید و در نبود API روش امن جایگزین (LUT/CDL/interchange/preset یا راهنمایی تعاملی با تأیید کاربر) ارائه دهد.
- هیچ ادعای «صفر خطا» نکنید؛ عدم قطعیت را با `confidence` گزارش دهید و موارد `LOW` را قبل از transform یا گرید از کاربر بپرسید.
