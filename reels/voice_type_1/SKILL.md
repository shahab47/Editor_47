---
name: voice-reels-type-1
description: >-
  Production workflow for "Reels for Voices Type 1" (`Editor_47/reels/voice_type_1`): vertical 1080x1920 9:16 Instagram Story/Reel poster-audio videos featuring adaptive blurred backdrop, smooth 10% Ken Burns push-in zoom (0.91 -> 1.00), ethereal stardust & ambient lighting with face-exclusion zone, stationary Instagram player UI with live scrubber knob & M:SS/M:SS timer, and NO audio visualizer.
---

# اسکیل تولید ریلز صوت‌محور تیپ ۱ (`Editor_47/reels/voice_type_1`)

> **استقلال ماژول و تمپلیت واحد:**
> تمام اسکریپت‌ها، پروژهٔ Remotion (`studio/`) و دارایی‌های ثابت (`assets/`) این قالب به‌صورت مستقل داخل `reels/voice_type_1/` نگهداری می‌شوند تا در تمام کامپیوترها دقیقاً با همین ظاهر حرفه‌ای رندر شوند.

---

## مشخصات قطعی قالب تیپ ۱ (`VoiceReelType1`)

1. **ابعاد و خروجی:** `1080 × 1920` (عمودی `9:16`)، `30 fps`، کدک `H.264` (~`4M` بیت‌ریت) + صدای استریو `AAC`.
2. **بدون اکولایزر صدا:** اکیداً هیچ اکولایزر / Audio Visualizer روی تصویر قرار نگیرد.
3. **زوم پوش‌این نرم ۱۰ درصدی:** پوستر اصلی از مقیاس `0.91` شروع شده و در طول کل فایل صوتی با حرکتی یکنواخت به مقیاس `1.00` (قاب کامل و بدون بریدگی نوشته‌ها) می‌رسد؛ در لایه زیرین، تصویر مات (Blur) تطبیقی مانع دیده‌شدن حاشیه مشکی می‌شود.
4. **افکت‌های نوری با منطقه محافظت چهره:**
   - ذرات معلق نوری طلایی و فیروزه‌ای، درخشش ملایم مهتاب و موج آب، و عبور نرم نور مورب هر ۸ ثانیه.
   - برای پوسترهای دارای چهره، باکس محافظت (`faceExclusionBox: x 180..460, y 130..460`) فعال است تا هیچ ذره‌ای روی صورت گوینده نیفتد (در صورت نداشتن چهره می‌توان `--no-face-box` یا `--no-effects` داد).
5. **رابط کاربری ثابت اینستاگرام:**
   - کارت شیشه‌ای گرد (`996 × 1614px`)، نوار استوری بالا، آواتار حلقه‌طلایی + نام کاربری (`parsi_art` پیش‌فرض یا قابل تنظیم با `--username`)، دکمهٔ پلی دایره‌ای شیشه‌ای، نوار پیشرفت همراه با نقطه سفید متحرک (Scrubber) و شمارنده دیجیتال لحظه‌ای `M:SS / M:SS` منطبق با طول دقیق فایل صوتی، به علاوه نوار کامنت پایین صفحه.

---

## ابزارهای مستقل `scripts/`

| ابزار | وظیفه |
|---|---|
| `env_config.py` | بررسی و نصب خودکار نیازمندی‌ها (`--bootstrap`) از جمله `pillow`، `ffmpeg`، `npm install`، Chromium و پلاگین Remotion |
| `raw_guard.py` | حفاظت ۴-دروازه‌ای فایل‌های خام صوتی و تصویری (`_raw_manifest.json` داخل `scratch/`) |
| `prepare_reel.py` | کشف خودکار پوستر و صدا، اندازه‌گیری طول دقیق صوت با `ffprobe`، قفل فایل خام و ساخت `reel_config.json` |
| `render_reel.py` | رندر پیش‌نمایش (`--preview-only`) یا رندر کامل MP4، تایید تعداد فریم و استخراج `verify_reel_5s/mid/end.jpg` |

---

## دستورالعمل اجرا (فاز ۰ تا ۳)

```powershell
# فاز ۰: تست و آماده‌سازی سیستم جدید
python reels/voice_type_1/scripts/env_config.py --bootstrap

# فاز ۱: آماده‌سازی پوستر و فایل صوتی (یا با پرچم‌های --username / --no-face-box / --no-effects)
python reels/voice_type_1/scripts/prepare_reel.py --dir "<CLIP_DIR>"

# فاز ۲: پیش‌نمایش سریع ۳ نقطه‌ای (ابتدا، وسط، انتها) و بررسی بصری با read_file روی تک‌تصویر preview_reel_contact_sheet.jpg
python reels/voice_type_1/scripts/render_reel.py --preview-only

# فاز ۲.۵: دروازهٔ یک‌بارهٔ کالرگریدینگ (Opt-In — پیش از رندر نهایی، مطابق shared/docs/color_grading_policy.md)
# پوسترهای آماده معمولاً از پیش رنگ‌بندی شده‌اند؛ فقط یک‌بار از کاربر بپرس و تصمیم را ثبت کن (در صورت رد: صفر سربار).
python shared/scripts/color_grading_gate.py status --episode-dir "<CLIP_DIR>"

# فاز ۳: رندر نهایی ویدیو و بررسی تک‌تصویر verify_reel_contact_sheet.jpg
python reels/voice_type_1/scripts/render_reel.py
```

- **نکته ویندوز / Node 24:** در پایان رندر ممکن است پیام `Assertion failed: !(handle->flags & UV_HANDLE_CLOSING)` چاپ شود؛ `render_reel.py` به‌طور خودکار خروجی نهایی را با `ffprobe` و استخراج ۳ فریم تایید (`5s`، `mid`، `end`) راستی‌آزمایی می‌کند.
