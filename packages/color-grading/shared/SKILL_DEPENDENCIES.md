# وابستگی مراحل و مسیر اجرا (`packages/color-grading/shared/SKILL_DEPENDENCIES.md`)

```mermaid
flowchart TD
  G["Opt-In Gate (پرسش یک‌باره از کاربر)"] -->|Decline| X["SKIP (خروج تمیز، صفر سربار)"]
  G -->|Accept| O["Orchestrator + Anti-Redundancy Plan"]
  O --> I["Intake & Conform (بازاستفاده از raw_guard / ffprobe cache)"]
  I --> A["Scene & Camera Analysis (Contact Sheet)"]
  A --> C["Color Science Policy"]
  C -->|"فقط دوربین/نور متحرک"| M["Motion-Aware Grading"]
  C -->|"فقط چنددوربینه / چند ستاپ"| S["Shot & Camera Matching"]
  M --> S
  C -->|"تک‌دوربینه ثابت"| NLE["انتخاب NLE هدف"]
  S --> NLE
  NLE --> DR["DaVinci Resolve Workflow (اولویت ۱ Editor_47)"]
  NLE --> PR["Premiere Color Workflow"]
  NLE -->|"فقط VFX / تیتراژ AE"| AE["After Effects Color Workflow"]
  NLE -->|"پوستر / Remotion سبک"| RM["Display-Referred Light Pass"]
  DR --> Q["Quality Control (مستقل)"]
  PR --> Q
  AE --> Q
  RM --> Q
  Q -->|PASS / CONDITIONAL| D["Delivery & Archive"]
  Q -->|FAIL| R["Rollback به Checkpoint"]
  R --> M
  R --> S
  R --> NLE
```

- **After Effects** فقط زمانی فعال می‌شود که شات VFX، کامپوزیت یا تیتراژ AE درگیر باشد.
- **Shot & Camera Matching** و **Motion-Aware Grading** توسط `color_grading_gate.py plan` در پروژه‌های تک‌دوربینهٔ ثابت به‌طور خودکار رد می‌شوند تا هیچ کار غیرضروری انجام نشود.
- **QC** پس از هر تغییر معنادار اجرا می‌شود، نه فقط در انتها.
