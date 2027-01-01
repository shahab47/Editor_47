# نقشهٔ راه مشترک سیستم کالرگریدینگ (`packages/color-grading/shared/ROADMAP.md`)

> **ادغام با Editor_47:** پیش از ورود به فاز ۰، دروازهٔ تأیید یک‌باره (`color_grading_gate.py status/decide`) باید `accepted` باشد و `color_grading_gate.py plan` مراحل بازاستفاده‌شده (`REUSED`) و ردشده (`SKIPPED`) را مشخص کرده باشد تا هیچ مرحله‌ای تکراری انجام نشود.

---

## فاز صفر — آماده‌سازی، بازاستفاده و قرارداد
**هدف:** هیچ عامل پیش از شناخت رسانه و تعریف color pipeline اجازهٔ گرید ندارد.

خروجی:
- `color_state.json` (شامل `media_inventory`، `project_manifest` و `reused_from` در `<episode>/scratch/color_grading/`)
- نسخهٔ نرم‌افزارها (DaVinci Resolve / Premiere Pro / After Effects / FilmCraft / Remotion)، سیستم‌عامل، ابزارها و مسیرها
- تعریف مقصد خروجی: SDR/HDR، Rec.709/Rec.2020/P3، نرخ فریم و codec مقصد

**بازاستفادهٔ هوشمند در Editor_47:**
- اگر `scratch/_raw_manifest.json` از `raw_guard.py` وجود دارد، چک‌سام فایل‌های خام مستقیماً از آن خوانده می‌شود و فایل‌های خام دوباره هش نمی‌شوند.
- اگر `03_project/proxies/` قبلاً ساخته شده، به جای ساخت مجدد به `reused_from` اضافه می‌شود.

**Gate 0:**
- فایل‌های offline، duplicate، خراب و missing مشخص شده باشند.
- اصل فایل‌ها read-only و checksum ثبت شده باشد (`raw_guard.py`).
- تمام رسانه‌ها شناسهٔ یکتا (`asset_id`) داشته باشند.

---

## فاز یک — تحلیل صحنه و نقشهٔ دوربین
**هدف:** فهمیدن اینکه چه اتفاقی در پروژه رخ می‌دهد و هر دوربین چه چیزی می‌بیند.

خروجی:
- scene/shot breakdown
- دوربین‌ها و angle map (به‌همراه گروه‌بندی مکانی `Location A` vs `Location B`)
- speaker/subject map در صورت نیاز (قابل بازاستفاده از `fcproj_twin.py` / `build_report.json`)
- lighting condition و تغییرات آن
- representative frames با timecode و دلیل انتخاب (تجمیع‌شده در یک کانتکت‌شیت توسط `shared/scripts/contact_sheet.py`)
- ابهامات و `confidence`

**Gate 1:**
- هر دوربین به نقش/زاویهٔ مشخص وصل باشد یا با برچسب `unknown` بماند.
- هیچ سمت/موقعیت حدسی به‌عنوان واقعیت ثبت نشود.
- برای مصاحبهٔ چنددوربینه، نمای مرجع و ترتیب دوربین‌ها تأیید شده باشد.

---

## فاز دو — Conform و Color Pipeline
**هدف:** همهٔ ورودی‌ها بدون تغییر مخرب به فضای کاری مشترک و درست تفسیر شوند.

خروجی:
- `source_color_space` / `gamma` / `gamut` برای هر asset (استخراج‌شده با `color_grading_gate.py intake`)
- codec / bit depth / chroma subsampling / frame rate / VFR
- transform path: `input → working → output`
- سیاست جدا برای RAW، Log، Rec.709، HDR، موبایل و فایل ناشناخته
- گزارش `media_exceptions`

**Gate 2:**
- هیچ فایل ناشناخته‌ای با تبدیل خودکار حدسی وارد گرید نشود.
- `double_transform` و LUT تکراری بررسی شود.
- mismatch فریم‌ریت، VFR، interlace، rotation و pixel aspect حل یا مستند شده باشد.

---

## فاز سه — Baseline و Look Design
**هدف:** تعیین baseline فنی و intent هنری پیش از اعمال look.

ترتیب اجباری:
1. exposure و white balance پایه
2. contrast و tonal distribution
3. highlight/shadow recovery در حد دادهٔ واقعی
4. saturation و hue balance
5. skin tone با توجه به نور و رنگ طبیعی سوژه
6. creative look در لایه/نود کاملاً جدا *(فقط در حالت `scope=full_look` یا طبق مشخصات برند مثل تیزر)*
7. output transform

**Gate 3:**
- look با کارگردان/کاربر یا مرجع بصری سازگار باشد.
- اصلاح فنی و look خلاقانه قابل تفکیک و خاموش/روشن کردن باشد.

---

## فاز چهار — Matching چنددوربینه و Temporal
*(در پروژه‌های تک‌دوربینهٔ ثابت با نور یکنواخت، بخش multi-cam و tracking به‌طور خودکار توسط `plan` رد می‌شود.)*

**هدف:** continuity در cutها و درون هر shot.
- ابتدا دوربین/زاویهٔ مرجع انتخاب شود (با تفکیک دوربین‌های هم‌مکان و لوکیشن مجزا).
- shotهای هم‌زمان و subject مشترک جفت شوند.
- نوردهی، white balance، contrast، skin، saturation و background به‌صورت ادراکی مقایسه شوند.
- حرکت دوربین، occlusion و تغییر نور واقعی از خطای رنگی تفکیک شود.
- برای هر شات، فریم‌های ابتدا/25%/میانه/75%/انتها و نقاط تغییر تحلیل شوند.

**Gate 4:**
- cutهای متوالی بدون پرش ناخواستهٔ exposure/white balance/skin دیده شوند.
- هیچ correction متحرکی باعث flicker، mask drift یا temporal pumping نشده باشد.

---

## فاز پنج — اجرا در نرم‌افزار (بر اساس NLE واقعی پروژه)
- **DaVinci Resolve Studio *(اولویت اول Editor_47)*:** Color Management / `Color Groups (Group Pre-Clip)` برای کالیبراسیون دوربین، `Clip Node` جدا برای creative look، محافظت کامل از اسلات‌های برند و ترک‌های گرافیکی، سیاست On-Demand MCP و بکاپ `.drp`.
- **Premiere Pro:** timeline، clip/sequence color management، Lumetri، scopes، پروژهٔ نسخه‌دار.
- **After Effects *(فقط در صورت وجود VFX/تیتراژ/کامپوزیت)*:** compositing/VFX، linear/scene-referred operations، OCIO/ACES و render interchange.
- **FilmCraft 47 / Remotion *(پروژه‌های سبک/پوستری)*:** تنظیمات display-referred Rec.709 بدون LUT دوبل.
- یک منبع حقیقت برای transforms تعیین شود؛ تبدیل تکراری در دو نرم‌افزار ممنوع است.

**Gate 5:**
- color pipeline در round-trip (مثل Resolve/Premiere ↔ AE) حفظ شود.
- تست رندر/استیل واقعی و مقایسه با source/sequence انجام شود.

---

## فاز شش — QC چندلایه (مستقل)
1. file integrity
2. technical color (Waveform / RGB Parade / Vectorscope / False Color / Histogram)
3. shot continuity
4. temporal stability
5. visual/creative review (با کانتکت‌شیت یکپارچه)
6. round-trip و export validation

هر تغییر معنادار باید regression test داشته باشد. شکست در معیار سخت = **rollback**.

---

## فاز هفت — تحویل و آرشیو
- master و deliverables طبق مقصد (همیشه از منبع اصلی، نه پروکسی)
- project files نسخه‌دار (`.drp` / `.prproj` / `.aep` / `.fcproj`) و dependencies
- LUT / CDL / OCIO config و transform IDs
- گزارش QC و exceptions
- manifest، checksum، نسخه‌ها و rollback reference

---

## چرخهٔ بازگشت (`Rollback Loop`)
`Edit → Test → Pass?`
- **Pass:** ثبت checkpoint و ادامه.
- **Fail:** rollback به آخرین checkpoint، ثبت علت، اصلاح کوچک‌تر و اجرای مجدد تست (حداکثر ۲ تلاش اصلاحی ← در شکست دوم توقف و گزارش به کاربر).
- **Uncertain:** توقف و درخواست تصمیم انسانی؛ حدس زدن ممنوع.
