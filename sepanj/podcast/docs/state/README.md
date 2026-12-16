# حافظهٔ پروژهٔ سپنج (`docs/state/`)

> این پوشه **حافظهٔ پایدار** هر اپیزود است و در گیت ذخیره می‌شود تا در هر چت جدید و هر سیستم دیگری در دسترس باشد.
> پروتکل کامل: [shared/docs/project_state_protocol.md](../../../../shared/docs/project_state_protocol.md) · موتور: [shared/scripts/project_state.py](../../../../shared/scripts/project_state.py)

## ساختار

```
docs/state/<episode>/
  state.json      # ماشین‌خوان: هش .scraft + خلاصهٔ لاین‌ها/قطعات موسیقی + آخرین تغییر ماشین/انسان
  STATE.md        # نمای انسانی state.json (هرگز دستی ویرایش نشود)
  analysis/       # کش JSON تحلیل‌های سنگین (مثلاً music_analyzer؛ کلید = هش فایل صوتی)
```

## قواعد

1. **گیت‌ردیابی‌شده و فقط متادیتا:** هیچ فایل صوتی/ویدیویی اینجا نمی‌آید؛ فایل‌های خام در `episodes/` (ایگنور) و فایل‌های موقت در `scratch/` می‌مانند.
2. **منبع حقیقت `state.json` است؛** `STATE.md` فقط با `python shared/scripts/project_state.py --markdown --module "sepanj/podcast" --episode "<episode>"` بازتولید می‌شود و هرگز دستی ویرایش نمی‌شود.
3. **state کهنه هرگز مبنای تصمیم نیست:** اگر `--check` نتیجهٔ `changed` داد، اول `project_diff.py diff` بزن و تغییر انسان را ثبت کن، بعد ادامه بده.
4. **`analysis/` قابل حذف است** (فقط زمان تحلیل را ذخیره می‌کند) ولی خودِ `state.json` و `STATE.md` باید بمانند.
5. اگر `state.json` خراب یا `schema_version` نامطابق بود، `load_state` مقدار `None` می‌دهد ⇒ وضعیت `missing` و **یک‌بار** snapshot کامل مجاز است.
