# ماتریس تست اجباری (`packages/color-grading/shared/TEST_MATRIX.md`)

| لایه | تست | معیار قبولی | در شکست |
|---|---|---|---|
| **ورودی** | checksum و decode (`raw_guard` + `ffprobe`) | فایل سالم و قابل خواندن (بدون تغییر خام) | توقف و گزارش |
| **metadata** | codec / bit depth / fps / color tags | مقادیر شناخته‌شده یا exception ثبت‌شده | توقف در transform |
| **conform** | duration / frame count / audio sync | اختلاف ناخواسته صفر؛ تغییرات عمدی ثبت | rollback conform |
| **color pipeline** | input / working / output transform | مسیر یکتا و بدون `double transform` + عدم نشت روی اسلات برند | fail |
| **still QC** | Waveform / RGB Parade / Vectorscope / False Color / Histogram | در محدودهٔ مقصد و intent (بدون کلیپ ناخواسته) | اصلاح/بازبینی |
| **skin** | مقایسهٔ subject و مرجع | طبیعی و سازگار با نور صحنه (وکتورسکوپ ابزار تشخیص، نه hue اجباری) | بازبینی انسانی |
| **shot match** | cut-to-cut exposure / WB / contrast | بدون پرش ناخواسته در کات‌های متوالی | اصلاح matching |
| **temporal** | frame sampling + motion review | بدون flicker / pumping / mask drift | rollback |
| **motion** | tracking / occlusion / motion blur | ماسک و correction پایدار *(فقط در دوربین/نور متحرک)* | ساده‌سازی یا دستی |
| **gamut** | gamut excursions / clipping | خارج از محدوده فقط با intent مشخص | اصلاح |
| **render** | frame rate / resolution / audio / color tags | مطابق deliverable (و از منبع اصلی، نه پروکسی) | render مجدد |
| **round-trip** | Resolve/Premiere ↔ AE *(در صورت استفاده از AE)* | transform و appearance سازگار | بررسی pipeline |
| **regression** | مقایسهٔ نسخهٔ قبل/بعد | تغییر فقط در ناحیه/گروه موردنظر (صفر آسیب به اسلات‌های دیگر) | rollback |

---

## نمونه‌برداری زمانی (`Temporal Sampling`)
برای هر shot مورد بررسی (اجرای صفر-توکن با `python shared/scripts/color_grading_gate.py sample-frames`):
- حداقل ۵ فریم: **ابتدا (`2%`)، `25%`، میانه (`50%`)، `75%`، انتها (`98%`)** — تجمیع‌شده در **یک کانتکت‌شیت واحد** (`contact_sheet.py`) برای بازبینی با یک `read_file`.
- به‌علاوه فریم‌های نزدیک تغییر نور، حرکت سریع، occlusion، تغییر exposure و نقاط حساس.
- برای shotهای طولانی یا نور متغیر، نمونه‌برداری تطبیقی متراکم‌تر.
- این نمونه‌برداری جایگزین بررسی حرکتی/پخش واقعی در QC نهایی نیست.

---

## ΔE / ΔE00
`ΔE/ΔE00` فقط وقتی مرجع رنگی معتبر (مثل ColorChecker/chart) و شرایط اندازه‌گیری کنترل‌شده وجود دارد استفاده شود؛ مقایسهٔ pixel-wise بین نماهای با زاویه و نور متفاوت معیار قابل اتکایی برای matching نیست.

---

## قوانین قبولی
- هیچ خطای بحرانی (`CRITICAL`) در decode، transform، sync یا export باقی نماند.
- هیچ خطای عمده (`MAJOR`) در پرش رنگ/نور، flicker، mask drift یا clipping ناخواسته باقی نماند.
- تمام موارد `LOW` confidence یا ابهام هنری به تأیید انسانی ارجاع شوند.
- تمام تغییرات و نتایج تست در `color_state.json` (`changes[]` و `qc`) ثبت شوند.
