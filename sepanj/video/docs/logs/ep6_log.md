# لاگ اجرا و کنترل کیفیت اپیزود ۶ («سپنج ۶ — بیستوری ۱۴۰ / پلاس ۴۳»)

- **تاریخ اجرا:** `2026-12-19`
- **پوشهٔ کاری محلی:** `D:\Editor_47-main\sepanj\video\Episode 6\`
- **فایل‌های ورودی خام (محافظت‌شده با `raw_guard.py`):**
  - فایل فتوشاپ: `پلاس43-سپنج6-یوتیوب..psd` (`2560 × 1440`، `13` لایه، حجم `28,770,347` بایت)
  - فایل صوتی مستر: `sepanj 6 youtube Bounce.mp3` (مدت `7835.40s` معادل `02:10:35`، بیت‌ریت ورودی `320 kbps`، حجم `313,416,097` بایت، قفل Read-Only فعال)

---

## ۱. نتیجهٔ آماده‌سازی هوشمند (`prepare_sepanj.py`)

- **دسته‌بندی خودکار لایه‌ها (`classify_psd_layers`):**
  - بیضی خط‌چین (`ellipse_idx`): لایه `1`
  - لوگوی دایره قرمز بالا-راست (`red_logo_idx`): لایه `12` (قرارگرفته **روی** لایه خط‌چین چرخان)
  - بنرهای متن بالایی چپ (`top_left`): `[3, 8]` («بیستوری ۱۴۰ - پلاس ۴۳»)
  - بنرهای متن پایینی راست (`upper` / `lower` / `sepanj_badge`): `[6, 7]` («پرونده دندان‌پزشکی در ادبیات کلاسیک»)، `[5, 11]` («با حضور محمود وطن‌پور، افشین قناد و سیامک شایان»)، `[9, 10]` («سپنج ۶»)
  - استودیو و افراد پس‌زمینه (`bg`): `[0, 1, 2, 4]` (کاملاً ثابت)
- **دقت بازسازی فتوشاپ:** `Mean RGB reconstruction diff = 0.1484` (از `255`).
- **استخراج FFT اکولایزر (۲۰ باند):** فایل `scratch/visualizer_data.json` برای `235,063` فریم (`30fps`) با حجم `16.58 MB` (`17,389,257` بایت) در `41.0` ثانیه.

---

## ۲. مشخصات رندر چانکی و خروجی نهایی (`render_sepanj.py` + `ffprobe`)

- **فایل نهایی:** `D:\Editor_47-main\sepanj\video\Episode 6\podcast_ep6_full_1080p_1mbps.mp4`
- **معماری رندر:** `10` چانک متوالی `25,000` فریمی (`chunk_00.mp4` تا `chunk_09.mp4`) بدون کرش حافظه در مدت کل `230.2` دقیقه و پاک‌سازی خودکار `scratch/chunks/` پس از اتمام ادغام.
- **مشخصات ثبت‌شده با `ffprobe`:**
  - **استریم تصویر (`h264`):** `1920 × 1080`، نرخ فریم `30/1` (`30 fps`)، بیت‌ریت `1,003,351 bps` (`~1.00 Mbps`)، تعداد فریم `235,060`
  - **استریم صدا (`aac`):** `44100 Hz`، استریو (`2` کانال)، بیت‌ریت `127,567 bps` (`~128 kbps`)
  - **مدت و حجم کل:** `7835.401995s` (`02:10:35.40`)، حجم `1,116,016,489` بایت (`1,064.32 MB` / `1.04 GB`)، بیت‌ریت کل `1,139,460 bps` (`~1.14 Mbps`)

---

## ۳. کنترل کیفیت بصری و سلامت فایل خام

- فریم‌های کنترل کیفیت (`frame_test_150.png`، `verify_5s_banner.jpg`، `verify_5m15s_banner.jpg`، `verify_mid.jpg`، `verify_near_end.jpg`) با چشم بازبینی و تایید شدند:
  - زمان‌سنج `HH:MM:SS / 02:10:35` بالا-چپ، اکولایزر ۲۰ بانده روی میز (`left: 310, top: 718`)، نوار پیشرفت ۱۰ پیکسلی پایین صفحه و ورود/خروج ۵ دقیقه‌ای بنرها (به‌وضوح در `verify_mid.jpg` ظاهر و در `verify_near_end.jpg` در زمان `02:05:35` خارج‌شده) کاملاً دقیق هستند.
  - لوگوی قرمز بیستوری به‌درستی روی خط‌چین زرد چرخان قرار دارد و پس‌زمینه ۱۰۰٪ ثابت است.
- بررسی سلامت فایل خام (`raw_guard.py`): `RAW INTEGRITY: OK | checked=2 | errors=[]`.
- حافظهٔ پایدار پروژه در `sepanj/video/docs/state/Episode 6/state.json` و `STATE.md` ثبت شد.

---

## ۴. آپلود یوتیوب (کانال `bistoori`)

- **کانال/سیاست:** کانال `bistoori` (`bistoori podcast`، `youtubeChannelId: UCKIk_UQPNQRREkhPaLzfRCQ`) با `privacyPolicy: private_only` در `shared/channels/registry.json`؛ رازها/توکن OAuth در مسیر ایگنور `channels_local/youtube/bistoori/`.
- **متادیتا:** `scratch/podcast_ep6_full_1080p_1mbps.upload.json` با عنوان «سپنج ۶ | پرونده دندان‌پزشکی در ادبیات کلاسیک»، `privacyStatus: private` (بدون `publishAt`)، `categoryId: 22`، `language: fa`، `madeForKids: false` و `containsSyntheticMedia: false`.
- **دستور (اجرای اول از مسیر قدیمی):** `python shared/scripts/pkg.py run youtube-upload upload "<video>" --meta "scratch\podcast_ep6_full_1080p_1mbps.upload.json" --meta-out "scratch\podcast_ep6_full_1080p_1mbps.youtube.json" -- -notify=false`
- **نتیجهٔ اجرای اول (2026-12-19 19:15:34):** ❌ **ناموفق در ۸۹٫۰٪** — پس از `1h 16m` و رسیدن به `969,520k / 1,089,859k`، اتصال شبکه توسط میزبان قطع شد: `write tcp ...->172.217.116.4:443: wsasend: An existing connection was forcibly closed by the remote host` (exit code `1`). هیچ فایل خروجی `scratch/podcast_ep6_full_1080p_1mbps.youtube.json` ساخته نشد و ویدیویی در یوتیوب ایجاد نشد؛ نیازمند اجرای مجدد از ابتدا است (youtubeuploader گزینهٔ resume ندارد).
- **پاک‌سازی/مهاجرت:** توکن تازه‌شده در `channels_local/youtube/bistoori/request.token` همگام شد (SHA-256 برابر با نسخهٔ قدیمی پیش از حذف) و پوشهٔ قدیمی `packages/youtube-upload/` حذف شد؛ اجرای بعدی باید از اتصال منتقل‌شده با دستور `python shared/scripts/pkg.py run youtube upload ... -- -notify=false` انجام شود (رجیستری کانال/راز فقط در `channels_local/youtube/bistoori/`).
- **کاور از PSD (قاعدهٔ دائمی):** با `python sepanj/video/scripts/make_cover.py --dir "sepanj/video/Episode 6" --meta "sepanj/video/Episode 6/scratch/podcast_ep6_full_1080p_1mbps.upload.json"` کامپوزیت `پلاس43-سپنج6-یوتیوب..psd` به `scratch/podcast_ep6_full_1080p_1mbps.thumbnail.jpg` (`1280×720`، `230,441` بایت، JPEG کیفیت ۹۳) تبدیل و فیلد `thumbnail` به همان فایل تنظیم شد؛ سایر فیلدهای کپشن/متادیتا بدون تغییر ماندند.
- **اجرای دوم (2026-12-19 19:25:14 تا 20:26:49):** آپلود مجدد از ابتدا با دستور `python shared/scripts/pkg.py run youtube upload "sepanj/video/Episode 6/podcast_ep6_full_1080p_1mbps.mp4" --meta "sepanj/video/Episode 6/scratch/podcast_ep6_full_1080p_1mbps.upload.json" --meta-out "sepanj/video/Episode 6/scratch/podcast_ep6_full_1080p_1mbps.youtube.json" -- -notify=false` و با کاور PSD آغاز شد؛ لاگ پیشرفت در `scratch/podcast_ep6_upload_attempt2.log` ذخیره شد.
- **نتیجهٔ اجرای دوم:** ❌ **ناموفق در ۶٫۳٪** — پس از `1h 1m 31s` و رسیدن به `68,336k / 1,089,859k` با سرعت افت‌کردهٔ `152 Kbit/s` (`19 KiB/s`)، همان خطای شبکه‌ای رخ داد: `write tcp 192.168.3.27:10556->172.217.113.4:443: wsasend: An existing connection was forcibly closed by the remote host` (exit code `1`). هیچ فایل خروجی `scratch/podcast_ep6_full_1080p_1mbps.youtube.json` ساخته نشد و ویدیویی در یوتیوب ایجاد نشد؛ خطای لایهٔ انتقال/شبکه است نه احراز هویت یا سهمیهٔ API.
