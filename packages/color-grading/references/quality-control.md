# Color Grading Quality Control (`packages/color-grading/references/quality-control.md`)

> **نقش:** فاز ۶ — کنترل کیفیت مستقل بعد از هر تغییر معنادار و پیش از تحویل (برگرفته از `quality-control` + ماتریس [`shared/TEST_MATRIX.md`](../shared/TEST_MATRIX.md))  
> **ابزار صفر-توکن:** `color_grading_gate.py sample-frames` + `color_grading_gate.py qc-record` + `shared/scripts/contact_sheet.py`

## اصل استقلال
QC مستقل از مرحلهٔ اجراکننده است. مرحله‌ای که تغییر را انجام داده نباید تنها داور موفقیت خودش باشد. هر شکست در معیار سخت، الزاماً به **Rollback به آخرین Checkpoint** منجر می‌شود.

## مراحل ۶-گانهٔ QC

### A. Integrity (سلامت فایل و خام)
- decode errors، missing frames، duration، frame count، audio sync، timecode.
- checksum و تأیید صفر تغییر روی فایل‌های خام (`raw_guard.py`).

### B. Color Pipeline (سلامت زنجیرهٔ رنگ)
- `input_transform` صحیح برای هر دوربین؟
- `working_space` و `output_transform` صحیح؟
- **صفر `double transform` یا LUT دوبل؟**
- output color tags (`primaries`, `transfer`, `matrix`, `range`) درست در `ffprobe`؟
- تفسیر RAW / Log معتبر و تأییدشده؟
- **گیت Editor_47:** اسلات‌های برند (اینترو/تیتراژ/اوترو) و ترک‌های گرافیکی (`V2`/`V3`/زیرنویس) دست‌نخورده و خارج از Color Group دوربین‌ها؟

### C. Image Quality (کیفیت تصویر و اسکوپ‌ها)
- Waveform، RGB Parade، Vectorscope، False Color، Histogram.
- بررسی black crush، highlight clipping، banding، noise amplification.
- gamut excursion و oversaturation.
- skin rendering و neutral objects در صورت وجود مرجع (با احترام به تن طبیعی پوست و نور صحنه).
- حفظ نورهای رنگی عمدی و mood پروژه.

### D. Shot Continuity (پیوستگی کات‌ها)
- بررسی cut قبل و بعد (هم در تغییر گوینده و هم در تغییر زاویهٔ یک اتاق).
- مقایسهٔ دوربین‌های هم‌زمان در یک کانتکت‌شیت واحد.
- کنترل اختلاف exposure / WB / contrast / saturation.
- بررسی wardrobe / background / skin consistency.

### E. Temporal Stability (پایداری زمانی)
- نمونه‌برداری حداقل ۵ فریم (`2%`, `25%`, `50%`, `75%`, `98%`) با `color_grading_gate.py sample-frames`.
- بررسی نقاط تغییر نور، حرکت سریع و occlusion.
- جست‌وجوی flicker، pumping، mask drift، hue shift و temporal noise.
- برای شات‌های حساس، بررسی حرکتی/پخش واقعی (صرفاً تک‌فریم کافی نیست).

### F. Round-Trip & Export Validation
- هم‌خوانی Resolve/Premiere ↔ After Effects (در صورت استفاده از AE).
- تطابق resolution، frame rate، codec، bit depth، audio و output color tags با `deliverable`.
- اطمینان از رندر نهایی روی منبع اصلی (نه پروکسی!).
- تست پخش واقعی روی خروجی تست کوتاه.

---

## سطوح شدت خطا (`Issue Severity`)
- **`CRITICAL`**: فایل خراب، transform اشتباه / double transform، sync خراب، نشت LUT روی اسلات برند، رندر از پروکسی یا output اشتباه ← **تحویل اکیداً ممنوع**.
- **`MAJOR`**: پرش واضح رنگ/نور بین کات‌ها، flicker، mask drift، clipping ناخواسته یا رنگ پوست غیرطبیعی ← **Rollback یا اصلاح اجباری**.
- **`MINOR`**: اختلاف جزئی یا مورد سلیقه‌ای ← ثبت و ارجاع به تصمیم انسانی.
- **`INFO`**: پیشنهاد بهبود، بدون مانع تحویل.

## تصمیم QC (ثبت با `color_grading_gate.py qc-record`)
- **`PASS`**: معیارها پاس و هیچ issue بحرانی (`CRITICAL`) یا اصلی (`MAJOR`) باقی نمانده است.
- **`CONDITIONAL`**: فقط issueهای `MINOR` باقی مانده و کاربر صریحاً پذیرفته است.
- **`FAIL`**: هر `CRITICAL` یا `MAJOR` حل‌نشده ← **Rollback فوری به آخرین checkpoint** (اگر پس از **۲ تلاش اصلاحی** دوباره `FAIL` شد، توقف کامل و گزارش به کاربر!).
- **`NEEDS_REVIEW`**: قصد هنری یا شواهد نامشخص؛ منتظر تصمیم کاربر.

## خروجی
- گزارش QC ثبت‌شده در `color_state.json` (با shot/timecode و severity)
- شیت شواهد بصری و اسکوپ (`before_after_scopes_proof.jpg` / `contact_sheet.jpg`)
- فهرست تست‌های پاس/فیل، توصیهٔ Rollback و موارد نیازمند تأیید کاربر
