# Licensing & Attribution Notice (`packages/tinyasr`)

This package builds and invokes a local CLI wrapper around **TinyASR** in the gitignored `runtime_local/` directory. No upstream TinyASR source code or model weights are committed to this repository; they are fetched and built locally on demand via `python shared/scripts/pkg.py install tinyasr`.

## Upstream Sources & Licenses

1. **TinyASR Library (`dkaraush/tinyasr`)**
   - Repository: https://github.com/dkaraush/tinyasr
   - License: **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**
   - Full license text: https://github.com/dkaraush/tinyasr/blob/main/LICENSE

2. **TinyASR Pretrained INT4 Models (`TelegramMessenger/TinyASR`)**
   - Repository: https://huggingface.co/TelegramMessenger/TinyASR
   - License: **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**
   - Includes `fa.tzf.gz`, `en-fa.tzf.gz`, `tinylid.bin.gz`, `tinypar.tpar.gz`, and other language packs.

3. **Training Data & Auxiliary Components (per upstream attribution)**
   - Models were trained primarily on **YODAS v3** (ESPnet, `https://huggingface.co/datasets/espnet/yodas3`, **CC BY 3.0**).
   - Voice Activity Detection uses **Silero VAD** (`https://github.com/snakers4/silero-vad`, **MIT License**).

## Compliance Note for Editor_47

- The local wrapper (`packages/tinyasr/native_cli/main.rs`) compiles against `dkaraush/tinyasr` and is therefore also licensed under **GPL-3.0-or-later**.
- Other Editor_47 scripts interact with `packages/tinyasr` strictly as an isolated CLI subprocess (`pkg.py run tinyasr ...`) exchanging JSON/SRT text over stdin/stdout or files.
- If you distribute any binary or application bundling TinyASR or its models, you must comply with the GPL-3.0-or-later source release obligations.
