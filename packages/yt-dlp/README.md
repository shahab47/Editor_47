# پکیج `yt-dlp` — دانلود ویدیو و صدا از سایت‌ها

اولین پکیج عمومی Editor_47؛ ابزار خط فرمان `yt-dlp` برای دانلود ویدیو/صدا از هزاران سایت و استخراج صدا.

## نصب و اجرا

```powershell
# نصب نسخهٔ پین‌شده فقط داخل packages/yt-dlp/runtime_local (ایگنور، وارد گیت نمی‌شود)
python shared/scripts/pkg.py install yt-dlp

# بررسی نسخه (باید 2026.12.12 چاپ شود)
python shared/scripts/pkg.py run yt-dlp --version

# اجرای مستقیم هر دستور yt-dlp
python shared/scripts/pkg.py run yt-dlp --help
```

اگر `runtime_local` نصب نباشد، `run` پیام راهنمای نصب می‌دهد و خطا می‌دهد (بدون Traceback).

## قوانین استفاده

- **فقط با درخواست و لینک صریح کاربر** استفاده شود؛ حق نشر و قوانین سایت باید رعایت شود.
- **مسیر خروجی هرگز داخل `assets/` یا مسیر گیت‌ردیابی‌شده نباشد.** خروجی باید در مسیر خام همان اپیزود/پروژه برود:
  - پادکست/ویدیوی پروژه‌ای: `<module>/episodes/<episode>/...` یا `scratch/`
  - کارهای موقت/عمومی: پوشه‌ای با پسوند `*_local/`
- مسیر خروجی پیش‌فرض عمداً تعیین نشده؛ ایجنت قبل از اجرا از روی قوانین همان پروژه مسیر را تعیین و با `-P` بدهد.
- برای استخراج صدا از FFmpeg موجود سیستم استفاده می‌شود (`shared/scripts/env_config.py` می‌تواند مسیر آن را پیدا کند). فرمت خروجی را طبق نیاز پروژه بدهید (مثلاً `wav` یا `m4a`).

## نمونه‌ها

```powershell
# دانلود ویدیو به مسیر خام یک اپیزود
python shared/scripts/pkg.py run yt-dlp -P "sepanj/podcast/episodes/<ep>/raw_local" "<URL>"

# استخراج صدا به صورت WAV (نیازمند FFmpeg)
python shared/scripts/pkg.py run yt-dlp -x --audio-format wav -P "sepanj/podcast/episodes/<ep>/raw_local" "<URL>"

# دانلود فقط بهترین کیفیت تا سقف 720p
python shared/scripts/pkg.py run yt-dlp -f "bv*[height<=720]+ba/b[height<=720]" -P "some/local_folder_local" "<URL>"
```

> پیش از استفاده از FFmpeg، مسیر واقعی آن را با `python shared/scripts/env_config.py --require ffmpeg` بسنجید یا `--ffmpeg-location <path>` بدهید.

## مشخصات

- **نسخه:** `2026.12.12` (Release بالادست در `docs/upstream-libraries/upstreams.json`)
- **منبع بالادست:** `yt-dlp/yt-dlp` — https://github.com/yt-dlp/yt-dlp
- **مجوز:** Unlicense
- **نصب:** `python -m pip install --target packages/yt-dlp/runtime_local yt-dlp==2026.12.12`
- **manifest:** [`package.json`](package.json)
