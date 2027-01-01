# پکیج‌های عمومی Editor_47 و `yt-dlp` — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** اضافه‌کردن ساختار پکیج‌های عمومی (`packages/*/package.json` با `whenToUse`) و نصب/پیاده‌سازی `yt-dlp` به‌عنوان اولین پکیج، همراه با مسیریابی جست‌وجو و اجرا با `shared/scripts/pkg.py`.

**Architecture:** هر پکیج یک پوشهٔ مستقل با `package.json` است؛ `pkg.py` پکیج‌ها را اسکن، جست‌وجو (فارسی/انگلیسی)، نصب در `runtime_local` ایگنور و اجرا می‌کند. دانش عمومی در پکیج و مشخصات خصوصی در پوشهٔ پروژه می‌ماند.

**Tech Stack:** Python 3.13 (stdlib only، `pip --target` برای runtime)، PowerShell/CLI ویندوز، Markdown.

**Spec:** [docs/superpowers/specs/2026-12-16-general-packages-and-yt-dlp-design.md](../specs/2026-12-16-general-packages-and-yt-dlp-design.md)

## Global Constraints

- زبان سند فارسی؛ نام فایل/CLI/کلید JSON انگلیسی.
- هیچ نصب/کپی سنگین در مسیر گیت‌ردیابی‌شده نباشد؛ runtime فقط در `*_local/`.
- هیچ فایل نامرتبط قبلی تغییر/کامیت/ریست نشود؛ طبق درخواست کاربر کامیت/پوش انجام نمی‌شود.
- پکیج `yt-dlp` نسخهٔ پین‌شدهٔ `2026.12.12` (هم‌راستا با آخرین Release در `upstreams.json`).
- خروجی دانلود طبق قوانین raw در `episodes/` یا `scratch/` یا `*_local/`، هرگز `assets/`.

## Review Focus

- جست‌وجوی فارسی با نیم‌فاصله (مثل «سه‌نفره») و معادل انگلیسی باید تطبیق دهید.
- `pkg.py run yt-dlp` قبل از نصب باید خطای راهنمادار بدهد، نه Traceback.
- `install` نباید پوشه‌ای خارج از package یا بدون پسوند `_local` بسازد.
- نصب روی ویندوز نباید وابسته به `shell=True` یا مسیر ثابت باشد.
- `runtime_local` نباید در `git status` دیده شود.

---

### Task 1: زیرساخت `pkg.py` با selftest

**Files:**
- Create: `shared/scripts/pkg.py`

**Interfaces:**
- Consumes: فایل‌های `packages/*/package.json` (فیلدهای `name`, `version`, `description`, `kind`, `whenToUse`, `tasks`, `entrypoint`, `runtime`, `upstreamId`, `doc`)
- Produces: توابع `iter_packages(root)`, `find_package(root, key)`, `search_packages(root, query)`, `run_package(root, pkg, args)`, `install_package(root, pkg)`, `selftest()` و CLI ساب‌کامندهای `list | search | show | install | run | --selftest`

- [x] **Step 1: Write failing selftest**
  در `shared/scripts/pkg.py` اسکلت با argparse و selftest بنویس که fixture موقت شامل یک پکیج `yt-dlp`مانند و یک پکیج `skill-audio-panel-3` بسازد و این assertها را اجرا کند: نرمال‌سازی نیم‌فاصله و تطبیق query فارسی/انگلیسی، رتبهٔ اول search، reject کردن `install` با target غیر `_local`، اجرای fixture tool با `run_package`، و خروج خطای بدون Traceback برای entrypoint بدون runtime.
  Run: `python -X utf8 shared/scripts/pkg.py --selftest`
  Expected: FAIL (توابع تعریف نشده‌اند).
- [x] **Step 2: Implement minimal functions**
  - نرمال‌سازی با جایگزینی نیم‌فاصله/نویسه‌های جهتی و casefold، توکن‌بندی فارسی/انگلیسی.
  - `iter_packages` فقط پوشه‌های دارای `package.json` را بخواند و `id` = نام پوشه.
  - `search_packages`: امتیازدهی exact phrase در `whenToUse` + tokenهای name/description/tasks/whenToUse؛ مرتب‌سازی نزولی و برگرداندن `(pkg, score)`.
  - `find_package`: تطبیق id، `name`، یا `name` بدون scope `@.../`.
  - `run_package`: اجرای `entrypoint` با `sys.executable` برای `.py`، چک وجود فایل و اجرای `subprocess.run(..., cwd=package_dir)`؛ در صورت نبود runtime پیام واضح چاپ و exit 1 برگرداند.
  - `install_package`: خواندن `runtime.type == "python-pip"` و `runtime.packages`؛ تأیید `runtime.target` از نوع `*_local` و داخل package_dir؛ اجرای `sys.executable -m pip install --disable-pip-version-check --no-input --target <target> <packages>`.
  - CLI: `list`، `search <query...>`، `show <id>`، `install <id>`، `run <id> [args...]`، `--selftest`؛ پشتیبانی `--json` برای list/search/show.
  Run: `python -X utf8 shared/scripts/pkg.py --selftest`
  Expected: PASS با پیام `PKG SELFTEST: OK (...)`.
- [x] **Step 3: Manual CLI checks on temp fixture?** (selftest کافی؛ خروجی باید clean باشد.)

### Task 2: ساخت پکیج `yt-dlp` و نصب واقعی

**Files:**
- Create: `packages/README.md`
- Create: `packages/yt-dlp/package.json`
- Create: `packages/yt-dlp/run.py`
- Create: `packages/yt-dlp/README.md`

**Interfaces:**
- Consumes: `pkg.py` از Task 1
- Produces: پکیج قابل `search/show/install/run` با `runtime_target = runtime_local`

- [x] **Step 1: Write manifest و runner**
  `package.json`: `name: "@editor47/yt-dlp"`، `version: "2026.12.12"`، `kind: "tool"`، `whenToUse` شامل دانلود ویدیو/صدا از URL، استخراج صدا، "download video/audio from a site" و "extract audio from URL"؛ `tasks` شامل `media.download.video`, `media.download.audio`, `media.extract.audio`؛ `entrypoint: "run.py"`؛ `runtime`: `{ "type": "python-pip", "packages": ["yt-dlp==2026.12.12"], "target": "runtime_local", "verify_args": ["--version"] }`؛ `upstreamId: "yt-dlp"`؛ `license: "Unlicense"`؛ `doc: "README.md"`.
  `run.py`: مسیر `runtime_local` را به `sys.path` اضافه کند؛ اگر `yt_dlp` import نشد پیام `yt-dlp not installed. Run: python shared/scripts/pkg.py install yt-dlp` چاپ و exit 1 کند؛ سپس `from yt_dlp import main; sys.exit(main())`.
- [x] **Step 2: Write READMEها**
  `packages/README.md`: ساختار، schema، دستورهای `pkg.py`، جداسازی عمومی/خصوصی، قوانین نصب در `*_local/` و افزودن پکیج جدید.
  `packages/yt-dlp/README.md`: نصب/اجرا، نمونه‌های ویدیو/صدا با `-P` به مسیر خام اپیزود، نیاز به FFmpeg، قانون کپی‌رایت و ممنوعیت ذخیره در `assets/`.
- [x] **Step 3: CLI behavior tests**
  Run: `python -X utf8 shared/scripts/pkg.py search "دانلود ویدیو"` و `python -X utf8 shared/scripts/pkg.py search "download video from url"`
  Expected: `yt-dlp` در نتایج اول.
  Run: `python -X utf8 shared/scripts/pkg.py show yt-dlp`
  Expected: manifest/مسیرها چاپ شود.
  Run: `python -X utf8 shared/scripts/pkg.py run yt-dlp --version`
  Expected قبل از نصب: خطای راهنمادار `yt-dlp not installed...` با exit 1.
- [x] **Step 4: Install and verify**
  Run: `python -X utf8 shared/scripts/pkg.py install yt-dlp`
  Expected: نصب موفق در `packages/yt-dlp/runtime_local`.
  Run: `python -X utf8 shared/scripts/pkg.py run yt-dlp --version`
  Expected: `2026.12.12`.
  Run: `git check-ignore -v packages/yt-dlp/runtime_local` و `git status --short`
  Expected: `runtime_local` ایگنور و در git status نباشد.

### Task 3: اتصال به قوانین، رجیستری و مستندات

**Files:**
- Modify: `AGENTS.md` (بخش جدید پکیج‌های عمومی + به‌روزرسانی وضعیت upstream)
- Modify: `README.md` (درخت پوشه + بخش shared/پکیج‌ها + دستورهای تست سلامت)
- Modify: `shared/README.md` (ابزار #۶ `pkg.py`)
- Modify: `docs/upstream-libraries/README.md` (وضعیت `yt-dlp` به‌عنوان اولین پکیج integrated)
- Modify: `docs/upstream-libraries/catalog.md` (ردیف `yt-dlp`)
- Modify: `docs/upstream-libraries/upstreams.json` (برای `yt-dlp`: `integration_status: "integrated"` + `package_dir: "packages/yt-dlp"`)

**Interfaces:**
- Consumes: Task 1/2
- Produces: قوانین مسیریابی یک‌مرجعی و ثبت وضعیت

- [x] **Step 1: Update AGENTS.md**
  بخش `## ۶. پکیج‌های عمومی و مسیریابی وظیفه‌محور (packages/)` با قوانین: manifest + whenToUse، `pkg.py search/list/show/install/run`، دانش عمومی در packages و خصوصی در پروژه، نصب فقط در `*_local/`، `yt-dlp` برای دانلود و خروجی در مسیر خام اپیزود، ثبت `upstreamId`/وضعیت integrated.
  در بخش ۵ وضعیت ۴۹ ورودی را به‌روز کن (yt-dlp به‌عنوان پکیج نصب‌شده در `packages/yt-dlp/`).
- [x] **Step 2: Update READMEs**
  `README.md`: افزودن `packages/` به درخت و جدول/قوانین، افزودن `python shared/scripts/pkg.py --selftest` به دستورهای سلامت.
  `shared/README.md`: افزودن `pkg.py` به فهرست ابزارها.
  `docs/upstream-libraries/README.md` و `catalog.md`: به‌روزرسانی وضعیت `yt-dlp`.
- [x] **Step 3: Update upstreams.json**
  فقط رکورد `yt-dlp`: `integration_status` به `integrated` تغییر کند و `package_dir: "packages/yt-dlp"` اضافه شود؛ baseline دست‌نخورده بماند.
- [x] **Step 4: Verification**
  Run: `python -X utf8 shared/scripts/pkg.py --selftest`
  Expected: PASS.
  Run: `python -X utf8 shared/scripts/upstream_check.py --selftest`
  Expected: PASS.
  Run (با توکن موقت از git credential): `python -X utf8 shared/scripts/upstream_check.py --repo yt-dlp`
  Expected: `UP-TO-DATE`.
  Run: `git status --short` و `git diff --stat`
  Expected: فایل‌های این کار + فایل‌های نامرتبط قبلی دست‌نخورده؛ `runtime_local` نباشد.
