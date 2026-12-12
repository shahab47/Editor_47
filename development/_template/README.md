# پچ‌های شخصی‌سازی `<App Name> 47`

> این فایل قالب استاندارد برای هر نرم‌افزار متن‌باز داخل `Editor_47/development/<app-name>/` است. هنگام افزودن یک برنامهٔ جدید، پوشهٔ `_template/` را با نام برنامه کپی کنید و تمام بخش‌های زیر را کامل پر کنید.

## ۰. دانلود مستقیم نسخهٔ آماده (بدون نیاز به بیلد)
- **صفحهٔ رسمی دانلود (GitHub Releases):** [`https://github.com/shahab47/Editor_47/releases`](https://github.com/shahab47/Editor_47/releases)
- **قانون دائمی:** فایل‌های اجرایی بیلدشده (`.exe` / `.zip`) هرگز داخل گیت کامیت نمی‌شوند؛ همیشه همراه با `SHA256SUMS.txt` روی **GitHub Releases** با تگ `<app-name>-v<upstream>-47.<rev>` منتشر می‌شوند.

## ۱. مشخصات ریپازیتوری اصلی (Upstream) و نسخه‌گذاری
- **نام نرم‌افزار پایه:** `<App Name>`
- **آدرس رسمی ریپازیتوری (Upstream):** `https://github.com/<owner>/<repo>.git`
- **نسخه / تگ / کامیت پایهٔ تست‌شده:** `<vX.Y.Z / commit-hash>`
- **نسخهٔ فعلی 47:** `<X.Y.Z>-47.1` (قالب تگ: `<app-name>-v<X.Y.Z>-47.<rev>`)
- **پوشه‌های محلی (ایگنور در گیت):** `upstream_local/`، `build_local/`، `dist/`

## ۲. فهرست پچ‌ها و طرز کار دقیق آن‌ها

### `patches/001_<name>.patch`
- **هدف و مسئله:** دقیقاً چه نیازی از گردش‌کار ما را حل می‌کند؟
- **منطق فنی تغییر:** کدام فایل‌ها/توابع تغییر می‌کنند و رفتار جدید دقیقاً چیست؟ (طوری بنویسید که اگر در نسخهٔ آیندهٔ برنامهٔ اصلی `git apply` تعارض داد، هوش مصنوعی دقیقاً بداند این تغییر را چطور روی نسخهٔ جدید بازآفرینی کند.)
- **نحوهٔ تست و تایید پس از اعمال:** چه دستوری یا چه خروجی‌ای اثبات می‌کند پچ درست کار می‌کند؟

## ۳. دستورالعمل بیلد از سورس روی سیستم جدید
```bash
git clone <upstream_repo> upstream_local
cd upstream_local
git checkout <tested_base_tag_or_commit>
git apply --check ../patches/001_<name>.patch
git apply ../patches/001_<name>.patch
# دستورات بیلد و تست برنامه:
# ...
```

## ۴. انتشار نسخهٔ جدید روی GitHub Releases
1. نسخه را در `config.json`، `upstream.json` و `CHANGELOG.md` به‌روز کنید.
2. با `git status --short` از نبود پوشه‌های `*_local/` و `dist/` مطمئن شوید.
3. تگ نسخه را بزنید و پوش کنید تا ورک‌فلو `.github/workflows/release-<app-name>-47.yml` نسخهٔ بیلدشده را خودکار روی **GitHub Releases** منتشر کند:
```powershell
git tag -a "<app-name>-v<X.Y.Z>-47.<rev>" -m "<App Name> 47 v<X.Y.Z>-47.<rev>"
git push origin main --tags
```

## ۵. تاریخچهٔ به‌روزرسانی پچ‌ها
- `YYYY-MM-DD` (`<X.Y.Z>-47.1`): ایجاد پچ `001` روی نسخهٔ `<vX.Y.Z>`.
