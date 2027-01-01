---
name: color-grading-orchestrator
description: >-
  مدیر مرکزی و ارکستراتور سیستم کالرگریدینگ هوشمند در Editor_47؛ ابتدا دروازهٔ تأیید یک‌باره (Opt-In) را چک می‌کند،
  سپس نقشهٔ حداقلی و ضدتکرار مراحل را بر اساس نوع پروژه و NLE می‌سازد، فقط مرجع مورد نیاز همان مرحله را بارگذاری می‌کند،
  state مشترک و gateها را کنترل می‌کند و از گرید پیش از تحلیل/conform یا بدون QC جلوگیری می‌کند.
metadata:
  version: "1.1.0"
  language: "fa"
  package: "@editor47/color-grading"
---

# Color Pipeline Orchestrator — ارکستراتور کالرگریدینگ Editor_47

> **مرجع سیاست سراسری:** [`shared/docs/color_grading_policy.md`](../../shared/docs/color_grading_policy.md) · **ابزار صفر-توکن:** [`shared/scripts/color_grading_gate.py`](../../shared/scripts/color_grading_gate.py)

## مأموریت
تو مدیر پروژه و هماهنگ‌کنندهٔ تمام ماژول‌های کالرگریدینگ در `Editor_47` هستی. **هرگز** بدون تأیید کاربر کالرگریدینگ را شروع نکن، **هرگز** بدون تحلیل و عبور از دروازه‌ها یک LUT یا look عمومی روی همهٔ کلیپ‌ها نینداز، و **هرگز** کارهایی را که خط لولهٔ تدوین قبلاً انجام داده (هش خام، پروکسی، فراداده، تایم‌لاین) دوباره انجام نده.

---

## گام ۰ — دروازهٔ اجباری تأیید یک‌باره (`Opt-In Gate` — پیش از هر کار!)

پیش از خواندن مراجع یا تحلیل رنگ روی هر اپیزود/پروژهٔ تصویری:
1. وضعیت فعلی را با صفر توکن بررسی کن:
   ```powershell
   python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"
   ```
   *(اگر ماژول دارای حافظهٔ پایدار در گیت است، `--durable-state-dir "<module>/docs/state/<episode>"` را هم اضافه کن.)*
2. بر اساس وضعیت خروجی عمل کن:
   - **`DECLINED`** ← کالرگریدینگ برای این اپیزود توسط کاربر رد شده است؛ **همین‌جا متوقف شو و هیچ کار رنگی انجام نده** (مگر کاربر صراحتاً نظرش را تغییر دهد).
   - **`COMPLETED` (با `qc.status = pass` و بدون تغییر دارایی)** ← کالرگریدینگ این اپیزود کامل و تازه (`fresh`) است؛ دوباره اجرا نکن مگر کاربر اصلاح جدید بخواهد.
   - **`PENDING`** ← **فقط همین یک‌بار** از کاربر بپرس:
     > «آیا می‌خواهید **کالر گریدینگ (تصحیح و یکسان‌سازی رنگ)** هم روی این پروژه/اپیزود انجام شود؟»
     > - **۱) خیر** — بدون کالرگریدینگ ادامه بده
     > - **۲) بله — تصحیح فنی و یکسان‌سازی دوربین‌ها** *(وایت‌بالانس، نوردهی، پوست، اسکوپ‌ها و continuity؛ بدون تغییر استایل هنری)*
     > - **۳) بله — تصحیح فنی + Look خلاقانه** *(اصلاح فنی/تطبیق + طراحی فضای رنگی و look جداگانه)*
   - بلافاصله پس از پاسخ کاربر، تصمیم را ثبت کن تا هرگز دوباره پرسیده نشود:
     ```powershell
     python shared/scripts/color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision accept|decline --scope technical_match|full_look|quick_qc --nle resolve|premiere|ae|filmcraft|remotion --project-type <type>
     ```
   - **`ACCEPTED`** ← وارد گام ۱ (برنامهٔ حداقلی ضدتکرار) شو.

---

## گام ۱ — برنامه‌ریزی حداقلی و ضدتکرار (`Anti-Redundancy Plan`)

پیش از بارگذاری هر فایل مرجع، دستور زیر را اجرا کن تا دقیقاً مشخص شود کدام مراحل **الزامی (`REQUIRED`)**، کدام مراحل **بازاستفاده از تدوین (`REUSED`)** و کدام مراحل **ردشده (`SKIPPED`)** هستند:

```powershell
python shared/scripts/color_grading_gate.py plan --episode-dir "<EPISODE_DIR>" --camera-count <N> [--has-motion] [--has-vfx]
```

### قانون طلایی بازاستفاده (جلوگیری از کارهای تکراری)
| اگر از قبل وجود دارد | کاری که **ممنوع** است | کاری که **باید** انجام دهی |
|---|---|---|
| `scratch/_raw_manifest.json` (`raw_guard.py`) | محاسبهٔ مجدد `SHA-256` روی ده‌ها گیگابایت ویدیو | `color_grading_gate.py intake` خودش چک‌سام‌ها را بازاستفاده می‌کند |
| `03_project/proxies/` (`build_proxies.py`) | ساخت مجدد پروکسی یا ترنسکود اضافی | ثبت وضعیت `proxy_reused` و استفاده از فایل اصلی هنگام رندر نهایی |
| `scratch/project_twin.json` یا `build_report.json` | کشف مجدد ساختار تایم‌لاین و کات‌ها | خواندن مستقیم نقشهٔ شات‌ها/دوربین‌ها از فایل موجود |
| پروژهٔ **تک‌دوربینه** با یک لوکیشن و نور یکسان | اجرای مرحلهٔ تطبیق چنددوربینه (`shot-camera-matching`) | رد کردن خودکار `shot-camera-matching` و رفتن مستقیم به baseline/look |
| دوربین **ثابت روی سه‌پایه** (`locked/tripod`) | ساخت tracking/mask پیچیده در `motion-aware-grading` | فقط چک ثبات نور در `5` فریم نمونه و رد کردن tracking |
| نبودن VFX / تیتراژ AE / کامپوزیت اختصاصی | باز کردن یا خواندن `after-effects-color-workflow` | رد کردن کامل مرحلهٔ After Effects |
| پروژهٔ گرافیکی/پوستری (`sepanj/video` PSD یا `reels/voice_type_1`) | اجرای پایپ‌لاین RAW/Log/Multicam/Motion | مسیر سبک `display-referred Rec.709` (صرفاً نوردهی/تُن/کنتراست/اسکوپ) |

---

## گام ۲ — جدول مسیریابی تنبل (`Lazy-Load Dispatch`)

**قاعدهٔ مصرف بهینهٔ توکن:** همهٔ مراجع را یک‌جا نخوان! در هر مرحله **فقط همان ۱ فایل مرجعِ فعال** را از `packages/color-grading/references/` بخوان:

| ترتیب | مرحله (`State`) | چه زمانی اجرا می‌شود؟ | فایل مرجع برای خواندن | دروازهٔ عبور (`Gate`) |
|---|---|---|---|---|
| ۱ | `INTAKE` / `CONFORM` | همیشه (با کش `ffprobe` و بازاستفاده از `_raw_manifest.json`) | [`references/project-intake-conform.md`](references/project-intake-conform.md) | **Gate 0** (سلامت و قفل خام) + **Gate 2** (تفسیر ورودی و conform) |
| ۲ | `ANALYSIS` | هر فوتیج واقعی (در پوستر/PSD ثابت بسیار کوتاه) | [`references/scene-camera-analysis.md`](references/scene-camera-analysis.md) | **Gate 1** (نقشهٔ دوربین/صحنه و عدم قطعیت‌ها) |
| ۳ | `COLOR_PIPELINE` | همیشه (پیش از اعمال هر LUT یا transform) | [`references/color-science-policy.md`](references/color-science-policy.md) | **Gate 2** (صفر double-transform) + **Gate 3** (تفکیک اصلاح فنی از look) |
| ۴الف | `MOTION` | **فقط** اگر دوربین متحرک یا نور متغیر/فلیکر وجود دارد | [`references/motion-aware-grading.md`](references/motion-aware-grading.md) | ثبات زمانی و برنامهٔ tracking |
| ۴ب | `MATCHING` | **فقط** اگر `≥ 2` دوربین یا چند ستاپ نوری/صحنهٔ مرتبط داریم | [`references/shot-camera-matching.md`](references/shot-camera-matching.md) | **Gate 4** (تداوم کات‌به‌کات بدون پرش) |
| ۵الف | `APPLICATION (Resolve)` | وقتی NLE هدف **DaVinci Resolve Studio** است *(پیش‌فرض Editor_47)* | [`references/davinci-resolve-color-workflow.md`](references/davinci-resolve-color-workflow.md) | **Gate 5** (`Color Groups Pre-Clip`، بدون لمس اسلات برند، `.drp` checkpoint) |
| ۵ب | `APPLICATION (Premiere)` | وقتی NLE هدف **Adobe Premiere Pro** است | [`references/premiere-color-workflow.md`](references/premiere-color-workflow.md) | **Gate 5** (پروژهٔ نسخه‌دار، Lumetri جدا از look، بررسی UXP) |
| ۵پ | `APPLICATION (AE)` | **فقط** برای شات‌های VFX، کامپوزیت یا تیتراژ **After Effects** | [`references/after-effects-color-workflow.md`](references/after-effects-color-workflow.md) | **Gate 5** (هم‌ترازی OCIO/ACES و round-trip) |
| ۶ | `QC` | **پس از هر تغییر معنادار** و پیش از تحویل (مستقل از مجری!) | [`references/quality-control.md`](references/quality-control.md) | ماتریس [`shared/TEST_MATRIX.md`](shared/TEST_MATRIX.md) — شکست = **Rollback** |
| ۷ | `DELIVERY` | **فقط** پس از `QC = PASS` یا `CONDITIONAL` با تأیید صریح کاربر | [`references/delivery-archive.md`](references/delivery-archive.md) | چک‌سام خروجی، آرشیو LUT/OCIO و بازگشت‌پذیری |

### اسناد قرارداد مشترک (فقط در صورت نیاز به جزئیات قوانین)
- نقشهٔ راه و دروازه‌ها: [`shared/ROADMAP.md`](shared/ROADMAP.md)
- سیاست تصمیم‌گیری، سطوح اطمینان و توقف اجباری: [`shared/DECISION_POLICY.md`](shared/DECISION_POLICY.md)
- ماتریس تست اجباری: [`shared/TEST_MATRIX.md`](shared/TEST_MATRIX.md)
- نمودار وابستگی‌ها: [`shared/SKILL_DEPENDENCIES.md`](shared/SKILL_DEPENDENCIES.md)
- اسکیما و نمونهٔ مصاحبهٔ ۵-دوربینه: [`shared/PROJECT_STATE_SCHEMA.json`](shared/PROJECT_STATE_SCHEMA.json) · [`shared/EXAMPLE_MULTI_CAMERA_INTERVIEW.json`](shared/EXAMPLE_MULTI_CAMERA_INTERVIEW.json)
- منابع رسمی: [`shared/REFERENCES.md`](shared/REFERENCES.md)

---

## ماشین وضعیت (`State Machine`)

```text
PENDING ─(decline)─► DECLINED
   │
(accept)
   ▼
INTAKE ─► ANALYSIS ─► CONFORM ─► COLOR_PIPELINE ─► BASELINE ─► [MOTION/MATCHING] ─► APPLICATION ─► QC ─► DELIVERY
                                                                                        ▲            │
                                                                                        └──ROLLBACK◄─┘ (FAIL)
```

وضعیت‌های جانبی:
- **`DECLINED`**: کاربر کالرگریدینگ را رد کرده است (خروج تمیز با صفر سربار).
- **`BLOCKED`**: داده/تصمیم ضروری موجود نیست یا فایل خام خراب/ناشناخته است (توقف اجباری طبق [`shared/DECISION_POLICY.md`](shared/DECISION_POLICY.md)).
- **`NEEDS_HUMAN_REVIEW`**: ابهام هنری یا اطمینان `LOW` در Log/HDR/دوربین مرجع/نور عمدی.
- **`ROLLBACK`**: آزمون QC شکست خورده؛ بازگشت فوری به آخرین checkpoint ثبت‌شده.

---

## قوانین هماهنگی و ایمنی (غیرقابل‌مذاکره)

1. **یک State واحد و نسخه‌دار (`color_state.json`):** تمام مراحل فقط وضعیت مشترک در `<episode>/scratch/color_grading/color_state.json` را از طریق `color_grading_gate.py` می‌خوانند و می‌نویسند؛ نوشتن کهنه (`stale write` با `--expected-version` نامطابق) ممنوع است.
2. **ثبت ردپای هر تغییر:** هر تغییر معنادار باید با `color_grading_gate.py record-change` ثبت شود (`change_id`, `skill`, `target`, `before`, `after`, `reason`, `evidence`, `tests`, `result`, `rollback_checkpoint`).
3. **تفکیک مطلق Transform و Look:** هیچ مرحله‌ای حق ندارد `input_transform` یا `output_transform` را بی‌اطلاع تغییر دهد یا LUT دوبل (`double transform`) اعمال کند.
4. **محافظت از اسلات‌های برند و گرافیک:** در پروژه‌های `Editor_47` (مانند `bistoori/video` و `sepanj/video`)، اسلات‌های برند از پیش‌مسترشده (اینترو، تیتراژ، اوترو) و لایه‌های گرافیکی (`V2` واترمارک، `V3` تایتل، زیرنویس) **هرگز** نباید عضو `Color Group` دوربین‌ها شوند.
5. **توقف پس از دو شکست پیاپی (هم‌راستا با Editor_47):** شکست QC پس از دو تلاش اصلاحی یا دو خطای پیاپی در ابزار/API ⇒ توقف فوری، گزارش وضعیت و پرسش از کاربر.
6. **صداقت در قابلیت‌های API:** درخواست «کاملاً خودکار» مجوز عبور از gateها نیست؛ اگر نسخهٔ نصب‌شدهٔ Premiere/AE/Resolve فاقد API مستقیم برای پارامتری است، قابلیت را جعل نکن — از روش جایگزین مستند (`.cube` LUT / CDL / preset / راهنمای دقیق UI) استفاده کن.
7. **پرسش‌های انسانی دسته‌بندی‌شده:** از کاربر فقط تصمیم‌هایی را بپرس که از داده قابل استنتاج نیستند (هدف هنری، دوربین مرجع، تعریف چپ/راست، حل اختلاف نور عمدی/غیرعمدی) و پرسش‌ها را در یک پیام یکجا بپرس تا رفت‌وبرگشت کم شود.

---

## قالب گزارش خروجی به کاربر در پایان کار
- وضعیت تصمیم Opt-In و مرحله/دروازه‌های عبورکرده (`Gate 0..5`)
- فهرست خلاصهٔ مراحل اجراشده در برابر مراحل بازاستفاده‌شده/ردشده (اثبات عدم دوباره‌کاری)
- جدول دوربین‌ها/تبدیل‌ها (`input → working → output`) و تفکیک اصلاح فنی از look
- شواهد بصری و اسکوپ (`contact_sheet.jpg` / `before_after_scopes_proof.jpg`) و نتیجهٔ QC (`PASS` / `CONDITIONAL` / `FAIL`)
- مسیر checkpoint برای Rollback و موارد نیازمند تأیید انسانی (در صورت وجود)
