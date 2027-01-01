# Scene & Camera Analysis (`packages/color-grading/references/scene-camera-analysis.md`)

> **نقش:** فاز ۱ (برگرفته از `scene-camera-analysis` + بهینه‌سازی کانتکت‌شیت Editor_47)  
> **ابزار صفر-توکن:** `python shared/scripts/color_grading_gate.py sample-frames --episode-dir "<EPISODE_DIR>" --media "<clip>" --shot-id "<id>"`

## مأموریت
قبل از گرید، پروژه را مانند یک دستیار تدوین و DIT تحلیل کن. باید بفهمی در هر صحنه چه اتفاقی می‌افتد، چه کسی/چه چیزی دیده می‌شود و هر دوربین از کدام زاویه و در کدام لوکیشن تصویربرداری کرده است.

## استخراج فریم (صرفه‌جویی ~۷۵٪ توکن بصری)
برای هر asset/دوربین کلیدی:
- فریم‌های نماینده (**ابتدا `2%`، `25%`، میانه `50%`، `75%`، انتها `98%`**) را با `color_grading_gate.py sample-frames` استخراج و در **یک کانتکت‌شیت واحد برچسب‌دار** (`shared/scripts/contact_sheet.py`) تجمیع کن تا با **یک `read_file`** بازبینی شوند.
- cut، تغییر صحنه، تغییر نور، تغییر قاب، حرکت دوربین و occlusion را با نمونه‌برداری تطبیقی شناسایی کن.
- از فریم‌های تار، flash، transition و فریم‌های نامعتبر به‌عنوان مرجع اصلی اجتناب کن.
- انتخاب دستی فریم مرجع توسط کاربر را پشتیبانی کن.
- **بازاستفاده در Editor_47:** اگر `scratch/build_report.json`، `scratch/project_twin.json` (`fcproj_twin.py`) یا کانتکت‌شیت تایید قاب‌بندی از فاز ۲ وجود دارد، لیست شات‌ها/دوربین‌ها و تایم‌کدها را از همان بازاستفاده کن.

## Scene / Shot Understanding
برای هر صحنه ثبت کن:
- مکان، روز/شب، داخل/خارج، پس‌زمینه و منابع نور (نور طبیعی، LED، تنگستن، عملی/practical lights)
- سوژه‌ها، لباس، رنگ‌های غالب و اشیای مشترک (مثلاً پیراهن سفید، چوب میز، دیوار سرمه‌ای برای وایت‌بالانس مرجع)
- mood/genre و قصد هنری قابل استنتاج — **موارد استنباطی را قطعی ننویس**
- تغییرات نور در طول زمان (مثلاً تغییر نور پنجره بین پارت ۱ تا ۶ یا Auto-WB موبایل) و تفکیک تغییر واقعی نور از خطا
- ارتباط صحنه با پلان‌های قبل و بعد

## Camera Map
برای هر دوربین این فیلدها را مستقل در `color_state.json` ثبت کن (نمونه: [`shared/EXAMPLE_MULTI_CAMERA_INTERVIEW.json`](../shared/EXAMPLE_MULTI_CAMERA_INTERVIEW.json)):
1. `camera_id`: شناسهٔ پایدار، نه صرفاً شمارهٔ حدسی.
2. `location_group`: گروه مکانی (`LocA_GuestRoom` vs `LocB_HostStudio`) برای تفکیک دوربین‌های هم‌مکان از لوکیشن مجزا.
3. `physical_position`: محل فیزیکی در اتاق/لوکیشن (در صورت قابل تشخیص بودن؛ در غیر این صورت `null`).
4. `position_label`: مرکز، چپ، راست، پشت، بالا، نمای باز و غیره.
5. `position_reference_frame`: چپ/راست از دید بیننده (`audience_view`)، سوژه (`subject_view`)، `stage_view` یا `room_map`.
6. `aim_direction`: جهت محور لنز نسبت به سوژه.
7. `shot_role`: `wide`, `medium`, `closeup`, `over_shoulder`, `insert`, `two_shot`, `unknown`.
8. `lens/framing`: focal length / field of view اگر metadata دارد؛ در غیر این صورت تخمینی و با `confidence`.
9. `camera_motion`: `locked`, `pan`, `tilt`, `handheld`, `gimbal`, `dolly`, `drone`, `zoom`, `mixed`.
10. `evidence`: فریم‌های شاهد، metadata، timecode و استدلال.
11. `confidence`: از `0.0` تا `1.0`.

## مصاحبهٔ چنددوربینه
- ابتدا یک فریم هم‌زمان یا نزدیک به هم‌زمان از تمام دوربین‌ها انتخاب کن.
- دوربین‌ها را با subject position، eye-line، پس‌زمینه، زاویهٔ شانه/صورت، سایه‌ها و field of view تطبیق بده.
- دوربین مرجع (`Hero Camera`) را بر اساس تصویر تمیزتر، سنسور/کدک بهتر (مثلاً سونی 4K)، نور مناسب‌تر، زاویهٔ اصلی و تأیید کاربر پیشنهاد بده.
- دوربین‌های دیگر را به‌عنوان wide/medium/close-up/OTS و با `location_group` مشخص map کن.
- حتماً مشخص کن چپ/راست از کدام دید تعریف شده است.
- اگر موقعیت فیزیکی از تصویر معلوم نیست، `unknown` بماند و از کاربر نقشه یا توضیح بخواه.

## تشخیص تغییرات (`Continuity Groups`)
یک صحنه ممکن است چند setup نور یا چند پارت ضبط (مثلاً پارت ۱ تا ۶ یک مصاحبهٔ دو ساعته با تغییر نور روز) داشته باشد. تنها به مکان یکسان اکتفا نکن؛ `continuity_group` را بر اساس **نور، wardrobe، background، سوژه و زمان** بساز.

## معیار پایان (Gate 1)
هیچ دوربینی با موقعیت/جهت ساختگی برچسب نخورد. همهٔ ارتباط‌های کم‌اطمینان (`LOW`) برای تأیید انسانی علامت‌گذاری شوند.
