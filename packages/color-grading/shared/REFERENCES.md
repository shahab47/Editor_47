# منابع مرجع فنی (`packages/color-grading/shared/REFERENCES.md`)

این منابع مبنای فنی طراحی هستند. قبل از پیاده‌سازی یا استفاده از API، نسخهٔ نرم‌افزار نصب‌شده را با مستندات همان نسخه تطبیق دهید.

## Agent Skills
- Agent Skills overview/specification: https://agentskills.io/
- GitHub: https://github.com/agentskills/agentskills

## DaVinci Resolve Studio (اولویت ۱ در Editor_47)
- DaVinci Resolve Color Management & Wide Gamut (Reference Manual — Blackmagic Design): https://www.blackmagicdesign.com/support/family/davinci-resolve-and-fusion
- DaVinci Resolve Scripting API README (روی سیستم محلی): `C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting\README.txt`
- سیاست On-Demand MCP در Editor_47 (`davinci-resolve-mcp`): [`bistoori/video/SKILL.md`](../../../bistoori/video/SKILL.md) (قانون ۱۰)

## Adobe Premiere Pro
- Premiere UXP API: https://developer.adobe.com/premiere/uxp/ppro-reference/
- UXP API fundamentals: https://developer.adobe.com/premiere/uxp/resources/fundamentals/apis/
- Premiere Color Management overview: https://helpx.adobe.com/premiere/desktop/correct-color/set-up-color-management/about-color-management.html
- Clip Modify / identify source color space: https://helpx.adobe.com/premiere/desktop/correct-color/set-up-color-management/color-management-using-clip-modify.html
- Lumetri scopes: https://helpx.adobe.com/uk/premiere/desktop/correct-color/add-color-effects/available-lumetri-scopes.html
- Video scopes: https://helpx.adobe.com/premiere/desktop/correct-color/monitor-and-compare-color/working-with-video-scopes.html
- ExtendScript reference (legacy integration; check current status): https://ppro-scripting.docsforadobe.dev/

## Adobe After Effects
- Color management: https://helpx.adobe.com/after-effects/desktop/adjust-colors/color-management/color-management.html
- OCIO and ACES: https://helpx.adobe.com/after-effects/desktop/adjust-colors/opencolorio-and-aces-color-management/opencolorio-aces-color-management.html
- After Effects UXP API: https://developer.adobe.com/after-effects/uxp/after-effects-api/project
- Scripting reference: https://ae-scripting.docsforadobe.dev/

## ACES / OpenColorIO
- ACES overview: https://docs.acescentral.com/background/overview/
- ACES 2 overview: https://docs.acescentral.com/background/about-aces-2/
- ACES Input Transforms: https://docs.acescentral.com/system-components/input-transforms/
- ACES Output Transforms: https://docs.acescentral.com/system-components/output-transforms/
- OpenColorIO configuration authoring: https://opencolorio.readthedocs.io/en/latest/guides/authoring/authoring.html

## اصول استفاده از منابع
- از ACES/OCIO یا DaVinci Wide Gamut به‌عنوان چارچوب مدیریت رنگ استفاده کنید، نه به‌عنوان «look آماده».
- ورودی دوربین باید درست شناسایی شود؛ تبدیل ورودی و خروجی را با creative look قاطی نکنید.
- امکانات API به نسخه وابسته‌اند؛ هیچ متد یا کنترل UI را بدون بررسی مستندات همان نسخه فرض نکنید.
