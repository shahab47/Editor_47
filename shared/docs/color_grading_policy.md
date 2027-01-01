# سیاست سراسری کالرگریدینگ اختیاری (Opt-In) در همهٔ پروژه‌های تصویری Editor_47 (`shared/docs/color_grading_policy.md`)

> **دامنهٔ اجرا (الزامی و همگانی):** تمام پروژه‌های تصویری فعلی و آیندهٔ `Editor_47` — شامل **بیستوری تصویری (`bistoori/video/`)**، **سپنج تصویری (`sepanj/video/` — هم نسخهٔ تک‌دوربینهٔ Resolve و هم نسخهٔ PSD/Remotion)**، **ریلز صوت‌محور (`reels/voice_type_1/`)**، **آتیه آنلاین فاز ۲ (`atiye/reels/` هنگام تدوین/رندر ویدیو)** و **هر پروژهٔ ویدیویی جدید در آینده**.  
> **پکیج اسکیل مرجع:** [`packages/color-grading/SKILL.md`](../../packages/color-grading/SKILL.md) (`@editor47/color-grading`)  
> **مسیر‌یاب کشف خودکار ایجنت‌ها:** [`.agents/skills/color-grading-agent/SKILL.md`](../../.agents/skills/color-grading-agent/SKILL.md)  
> **ابزار صفر-توکن دروازه و برنامه‌ریزی:** [`shared/scripts/color_grading_gate.py`](../scripts/color_grading_gate.py)

---

## ۱. قانون طلایی دروازهٔ تأیید یک‌باره (`Mandatory 1-Time Opt-In Gate`)

در **تمام** پروژه‌های تدوین و تولید ویدیوی `Editor_47`، ایجنت **پیش از اعمال هرگونه اصلاح رنگ/LUT/Look یا پیش از رندر نهایی اپیزود** موظف است دقیقاً به این ترتیب عمل کند:

1. **بررسی صفر-توکن وضعیت اپیزود:**
   ```powershell
   python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"
   ```
   *(اگر ماژول حافظهٔ پایدار در گیت دارد، `--durable-state-dir "<module>/docs/state/<episode>"` نیز داده شود.)*
2. **رفتار قطعی بر اساس خروجی:**
   - **`PENDING`** ← **فقط یک‌بار** از کاربر بپرس:
     > «آیا می‌خواهید **کالر گریدینگ (تصحیح و یکسان‌سازی رنگ)** هم روی این پروژه/اپیزود انجام شود؟»
     > 1. **خیر** — بدون کالرگریدینگ ادامه بده
     > 2. **بله — تصحیح فنی و یکسان‌سازی دوربین‌ها** *(وایت‌بالانس، نوردهی، پوست، اسکوپ‌ها و پیوستگی؛ بدون تغییر استایل هنری)*
     > 3. **بله — تصحیح فنی + Look خلاقانه** *(اصلاح فنی جداگانه + طراحی فضای رنگی و look)*
   - **ثبت دائمی تصمیم بلافاصله پس از پاسخ کاربر (`decide`):**
     - اگر کاربر گفت **خیر**: `color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision decline` ← **خروج تمیز با صفر سربار و صفر پرسش مجدد در چت‌های بعدی.**
     - اگر کاربر گفت **بله**: `color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision accept --scope <technical_match|full_look> --nle <resolve|premiere|ae|filmcraft|remotion> --project-type <type>` ← سپس ورود به ارکستراتور [`packages/color-grading/SKILL.md`](../../packages/color-grading/SKILL.md).
   - **`DECLINED`** ← کاربر قبلاً رد کرده؛ **نه اجرا کن و نه دوباره بپرس** (مگر کاربر صراحتاً خودش درخواست کالرگریدینگ بدهد).
   - **`ACCEPTED`** ← ادامهٔ پایپ‌لاین از مرحلهٔ ثبت‌شده در `color_state.json` (بدون تکرار مراحل انجام‌شده).
   - **`COMPLETED` (`qc.status = pass`)** ← کالرگریدینگ این اپیزود کامل و تاییدشده است؛ دوباره اجرا نکن مگر کاربر تغییر جدید بخواهد.

---

## ۲. ماتریس کاربردپذیری و جلوگیری از کارهای غیرضروری (`Project-Type Applicability Matrix`)

برای آنکه کالرگریدینگ روی **همهٔ پروژه‌های تصویری** کارا باشد و هیچ کار غیرضروری یا تکراری انجام نشود، رفتار فریم‌ورک به نوع پروژه تطبیق داده می‌شود:

| نوع پروژه / ماژول | زمان پرسش دروازهٔ Opt-In | وقتی کاربر تأیید کرد چه مراحلی اجرا می‌شوند؟ | چه مراحلی خودکار **رد (`SKIPPED`)** یا **بازاستفاده (`REUSED`)** می‌شوند؟ |
|---|---|---|---|
| **مصاحبهٔ چنددوربینه (`bistoori/video/`)** | پس از قفل قاب‌بندی و مولتی‌کمرا (پیش از فاز ۴ / `G3`) | `intake` (کش‌شده) ← `scene-camera-analysis` (گروه‌بندی مکانی `LocA`/`LocB`) ← `color-science-policy` ← `shot-camera-matching` ← `davinci-resolve-color-workflow` (`Group Pre-Clip` + محافظت اسلات‌های برند ۱، ۳، ۵، `V2`، `V3`) ← `quality-control` ← `delivery-archive` | **بازاستفاده:** `_raw_manifest.json`، پروکسی ۴۸۰p، `build_report.json`/`fcproj_twin.json`. **رد:** `motion-aware` در دوربین ثابت؛ `premiere` و `after-effects` مگر شات AE/VFX جدا باشد. |
| **ویدیوی تک‌دوربینه (`sepanj/video/` Resolve یا ریلز فوتیج)** | پس از مونتاژ تایم‌لاین و پیش از رندر نهایی | `intake` (کش‌شده) ← `scene-camera-analysis` کوتاه ← `color-science-policy` ← `davinci-resolve-color-workflow` (تک‌گروه دوربین بدون لمس اسلات برند) ← `quality-control` | **رد خودکار:** `shot-camera-matching` (تک‌دوربینه!)، `motion-aware` (دوربین ثابت)، `premiere` و `after-effects`. |
| **ویدیوی گرافیکی/پوستری (`sepanj/video/` PSD-Remotion و `reels/voice_type_1/`)** | پیش از رندر کامل (با یادآوری کوتاه که طرح PSD/پوستر معمولاً از پیش رنگ‌بندی‌شده است) | فقط مسیر سبک `display-referred Rec.709` (بررسی اسکوپ/نوردهی/تُن در صورت درخواست صریح کاربر) + `quality-control` | **رد خودکار:** کل مراحل RAW/Log، `shot-camera-matching`، `motion-aware`، `davinci/premiere/ae`. |
| **فقط زیرنویس `.srt` (`atiye/reels/` فاز ۱) یا پادکست صوتی** | **پرسیده نمی‌شود!** | — | پروژهٔ غیرتصویری / بدون رندر ویدیو است؛ صفر سربار. *(در فاز ۲ آتیه که ویدیو رندر می‌شود، دروازه خودکار فعال می‌گردد.)* |
| **پروژه‌های ویدیویی آینده (مستند، کلیپ، تیزر، Premiere/AE)** | پیش از گرید یا رندر نهایی | `color_grading_gate.py plan` بر اساس `camera_count`، `--has-motion`، `--has-vfx` و `--nle` دقیقاً مراحل لازم را انتخاب می‌کند | تمام مراحل غیرمرتبط به‌طور خودکار `SKIPPED` می‌شوند و فایل‌های مرجعشان خوانده نمی‌شود. |

---

## ۳. پل بازاستفاده و ضد دوباره‌کاری (`Zero-Redundancy Bridge`)

1. **بارگذاری تنبل مراجع:** تنها **یک** مسیر‌یاب در `.agents/skills/color-grading-agent/` قرار دارد. ایجنت فقط فایل `packages/color-grading/references/<stage>.md` مربوط به مراحل `REQUIRED` در خروجی `color_grading_gate.py plan` را می‌خواند.
2. **صفر هش مجدد فایل‌های خام:** `color_grading_gate.py intake` چک‌سام فایل‌های خام را مستقیماً از `scratch/_raw_manifest.json` (`raw_guard.py`) برمی‌دارد.
3. **کش `ffprobe`:** مشخصات کدک/رنگ/فریم‌ریت هر فایل روی `(path, size, mtime)` در `color_state.json` کش می‌شود.
4. **یک تصویر کانتکت‌شیت به‌جای ۵ تصویر جدا:** `color_grading_gate.py sample-frames` نمونه‌برداری زمانی (`2%/25%/50%/75%/98%`) را با `shared/scripts/contact_sheet.py` در **یک JPEG واحد** تجمیع می‌کند (~۷۵٪ صرفه‌جویی توکن بصری).
5. **محافظت از گیت و فایل خام:** وضعیت سنگین کاری فقط در `<episode>/scratch/color_grading/color_state.json` (ایگنور در گیت) می‌ماند؛ و در صورت نیاز به حافظهٔ بین‌سیستمی، فقط فایل بسیار سبک `color_grading_decision.json` (بدون هیچ مسیر مطلق محلی) در `<module>/docs/state/<episode>/` ذخیره می‌شود.

---

## ۴. دستورات استاندارد (`Quick Start`)

```powershell
# ۱) چک وضعیت دروازه (۰ توکن)
python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"

# ۲) ثبت پاسخ کاربر (خیر یا بله با محدوده و NLE)
python shared/scripts/color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision decline
python shared/scripts/color_grading_gate.py decide --episode-dir "<EPISODE_DIR>" --decision accept --scope technical_match --nle resolve --project-type multicam_interview

# ۳) ساخت نقشهٔ حداقلی ضدتکرار و لیست مراجع فعال
python shared/scripts/color_grading_gate.py plan --episode-dir "<EPISODE_DIR>" --camera-count 3

# ۴) فهرست‌برداری و کش فرادادهٔ واقعی رسانه با ffprobe (بازاستفاده از _raw_manifest.json)
python shared/scripts/color_grading_gate.py intake --episode-dir "<EPISODE_DIR>"

# ۵) استخراج ۵ فریم زمانی و ساخت کانتکت‌شیت واحد برای تحلیل/QC
python shared/scripts/color_grading_gate.py sample-frames --episode-dir "<EPISODE_DIR>" --media "<clip.mp4>" --shot-id "cam1_p1"

# ۶) ثبت Checkpoint، تغییرات نسخه‌دار و نتیجهٔ QC (با توقف اجباری پس از ۲ شکست)
python shared/scripts/color_grading_gate.py checkpoint --episode-dir "<EPISODE_DIR>" --stage pre_grade --artifact "<project.drp>"
python shared/scripts/color_grading_gate.py qc-record --episode-dir "<EPISODE_DIR>" --status pass --proof-sheet "<proof.jpg>"

# ۷) تست آفلاین سلامت کل ابزار
python shared/scripts/color_grading_gate.py --selftest
```
