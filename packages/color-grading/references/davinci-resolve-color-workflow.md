# DaVinci Resolve Studio Color Workflow (`packages/color-grading/references/davinci-resolve-color-workflow.md`)

> **نقش:** فاز ۵ — **NLE اولویت اول در Editor_47** (تکمیل بومی سیستم کالرگریدینگ برای DaVinci Resolve Studio `21.1+`)  
> **اسکریپت مرجع در مخزن:** [`bistoori/video/scripts/match_multicam_color.py`](../../../bistoori/video/scripts/match_multicam_color.py)

## ۱. پیش‌نیاز و اتصال ایمن (سیاست On-Demand MCP)
1. بازبودن **DaVinci Resolve Studio (`21.1+`)** با `Preferences ▸ General ▸ External scripting using = Local`.
2. **مسیر کتابخانهٔ اسکریپت روی سیستم Editor_47:**
   - `RESOLVE_SCRIPT_API = C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting`
   - `RESOLVE_SCRIPT_LIB = D:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll` *(درایو `D:` نه `C:`)*
3. در صورت نیاز به MCP: تست `doctor.py` ← `agy mcp enable "davinci-resolve"` ← و بلافاصله پس از پایان کار `agy mcp disable "davinci-resolve"` (طبق سیاست صرفه‌جویی در رم در قوانین سراسری).
4. **بکاپ Checkpoint پیش از هر تغییر رنگی:** پیش از دست‌زدن به گرید، یک بکاپ `.drp` نسخه‌دار در `03_project/davinci/` ذخیره و در `color_state.json` (`checkpoints[]`) ثبت کن!

## ۲. معماری لایه‌بندی غیرمخرب در Resolve (تفکیک فنی، مچینگ و Look)
برای اینکه تمام کلیپ‌های یک دوربین/پارت نوری با ۱ کلیک یکدست شوند و در عین حال گرید خلاقانه (مثل تیزر) روی آن خراب نشود، از ساختار ۴-لایهٔ Resolve استفاده کن:

1. **لایهٔ ۱ — `Group Pre-Clip` (`Color Groups`):**
   - به‌ازای هر دوربین و پارت نوری یک Color Group نام‌دار بساز (مثلاً `LocA_Cam1_P1`, `LocA_Cam2_P1`, `LocB_Cam3_Host_Sony4K` یا در تک‌دوربینه `Sepanj_MainCam_Broadcast`).
   - Input Transform (یا CST ورودی) + کالیبراسیون فنی/تطبیق دوربین (وایت‌بالانس، کف سیاهی، نوردهی پوست، LUT فنی ۳۳×۳۳×۳۳ `.cube` یا CDL) دقیقاً در `Group Pre-Clip` قرار می‌گیرد.
   - پیش از `SetLUT`، همیشه `proj.RefreshLUTList()` اجرا کن و فایل `.cube` را هم در پوشهٔ LUT رسمی Resolve (`C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\LUT\<ProjectSubdir>\`) و هم در بکاپ پورتابل کنار پروژه (`03_project/davinci/luts/`) کپی کن.
2. **لایهٔ ۲ — `Clip` Node Graph:**
   - فقط برای اصلاحات موضعیِ یک شات خاص (shot-level fine tune) یا **Creative Look ویژهٔ یک بخش** (مانند `Bistoori_Teaser_Mafia_Noir.cube` روی کلیپ‌های تیزر اسلات ۲).
   - بدین ترتیب اصلاح فنی دوربین و Look خلاقانه ۱۰۰٪ از هم جدا و قابل خاموش/روشن کردن هستند!
3. **لایهٔ ۳ — `Group Post-Clip` / `Timeline` Node Graph:**
   - فقط برای Look سراسری (در صورت انتخاب `scope=full_look` روی کل فیلم) یا Output CST — **هرگز روی کل Timeline نینداز اگر اسلات‌های برند (اینترو/تیتراژ/اوترو) در همان تایم‌لاین هستند!** در آن حالت از `Group Post-Clip` روی گروه‌های دوربین استفاده کن.
4. **🛑 خط قرمز محافظت از اسلات‌های برند و گرافیک (`protected_slots_or_tracks`):**
   - اسلات‌های از پیش‌مسترشده (**اینترو، تیتراژ، اوترو**) و ترک‌های گرافیکی (**واترمارک `V2`، تایتل گلیچ `V3`، زیرنویس**) **هرگز** نباید به Color Group دوربین‌ها assign شوند! هنگام پیمایش کلیپ‌های `V1`، حتماً نام/سورس کلیپ را فیلتر کن و لیست `skipped_brand` را در گزارش و `color_state.json` ثبت کن.

## ۳. استاندارد ۴-اسکوپی پخش در Resolve (`Rec.709` Broadcast Targets)
*(توجه: اعداد اسکوپ ابزار تشخیص‌اند و اولویت نهایی با قصد هنری کاربر و شرایط نور صحنه است — `DECISION_POLICY.md`)*
- **`RGB Parade`:** هم‌ترازی کانال‌های R/G/B روی نقاط خنثی واقعی صحنه (پیراهن سفید/دیوار خاکستری) و حذف قالب سبز/نارنجی ناخواسته.
- **`Luma Waveform (IRE)`:** کف سیاهی `2–6 IRE` (بدون لهیدگی زیر `0`)، پوست صورت معمولاً `50–62 IRE` (بسته به تن پوست و نور صحنه، هم‌تراز بین دوربین‌ها با تلورانس `±3 IRE`)، هایلایت‌های غیربراق `85–95 IRE` و سقف قانونی `≤ 100 IRE`.
- **`Vectorscope`:** بررسی توزیع اشباع و خط راهنمای پوست (`123° I-Line` در Rec.709 به‌عنوان مرجع تشخیصی؛ بدون تحمیل رنگ غیرطبیعی به پوست‌های متفاوت یا نور رنگی عمدی).
- **`False Color`:** بررسی سریع توزیع نوردهی و صفر کلیپینگ قرمز ناخواسته (`> 98 IRE`).

## ۴. تله‌های تأییدشدهٔ API Resolve 21.1 (ضد کرش و ضد دوباره‌کاری)
- **توقف کوتاه هنگام خروجی استیل:** پس از `resolve.OpenPage("color")` حدود `0.8s` و پس از هر `tl.SetCurrentTimecode(tc)` حدود `0.45s` مکث کن تا پایپ‌لاین GPU روی فریم هدف بنشیند و سپس `proj.ExportCurrentFrameAsStill(path)` بزن.
- **بازنویسی فایل قفل‌شده در Media Pool ممنوع:** برای LUTها یا گرافیک‌های جدید همیشه نام نسخه‌دار بساز و از `proj.RefreshLUTList()` استفاده کن.
- **کار روی Multicam Live:** در تایم‌لاین‌های مولتی‌کمرا، Color Group را بر اساس دوربین/زاویهٔ واقعی هر کلیپ (یا Angle) assign کن و هرگز تایم‌لاین مولتی‌کمرا را Flatten نکن!
- **تایید خروجی از منبع خام، نه پروکسی:** پیش از رندر نهایی Deliver، مطمئن شو پروکسی‌ها برای خروجی نهایی خاموش یا `Use Proxy Media` در تنظیمات رندر تیک نخورده است.
- **تایید حلقهٔ بسته (Closed-Loop Proof):** پس از اعمال گرید، استیل‌های واقعی `AFTER` را از Resolve بگیر و شیت مقایسه‌ای `before_after_scopes_proof.jpg` (قبل + بعد + False Color + RGB Parade + Vectorscope) بساز و با یک `read_file` بررسی کن.

## ۵. ذخیره و Checkpoint پایانی
پس از عبور از QC: بازگشت به صفحهٔ `edit` ← `pm.SaveProject()` ← `pm.ExportProject(proj.GetName(), drp_path, False)` ← ثبت تغییر و checkpoint در `color_state.json` ← غیرفعال‌سازی `davinci-resolve` MCP.
