"""
Bistoori Video — Broadcast Framing & Composition Calibrator (`reframe_multicam.py` v1.0).

Non-destructively applies calibrated broadcast framing (`motion` scale + position + anchor)
per source file inside `MC_Interview_Master` (so ALL Main Interview cuts AND Teaser clips
inherit the exact calibrated composition simultaneously!).

Enforces mandatory zero-black-border geometric assertions on every single clip:
  left_edge   = px - (src_w / 2) * (scale / 100) <= 0.0
  right_edge  = px + (src_w / 2) * (scale / 100) >= canvas_w
  top_edge    = py - (src_h / 2) * (scale / 100) <= 0.0
  bottom_edge = py + (src_h / 2) * (scale / 100) >= canvas_h

Also supports `--verify-dir` to render a Rule-of-Thirds verification contact sheet +
full-resolution 1920x1080 spot-check frames directly through `filmcraft-cli render`.
"""
import argparse
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SHARED_SCRIPTS = os.path.join(REPO_ROOT, "shared", "scripts")
sys.path.insert(0, SHARED_SCRIPTS)
import fcproj_twin  # noqa: E402

TICKS = 254_016_000_000
FILMCRAFT_CLI = os.environ.get("FILMCRAFT_CLI", r"C:\Program Files\FilmCraft\filmcraft-cli.exe")


def check_no_filmcraft_gui():
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.ProcessName -match '^filmcraft$' } | Select-Object -ExpandProperty Id"],
        capture_output=True, text=True,
    )
    if r.stdout.strip():
        raise RuntimeError(f"FilmCraft GUI is running (PID {r.stdout.strip()})! Close it before editing .fcproj.")


def assert_zero_black_borders(name, src_w, src_h, scale_pct, px, py, rotation_deg=0.0, canvas_w=1920.0, canvas_h=1080.0):
    """Exact 4-corner inverse-rotated coverage gate: guarantees ZERO black borders or rotated corner triangles!"""
    s = abs(scale_pct) / 100.0
    half_w = (src_w * 0.5) * s
    half_h = (src_h * 0.5) * s
    # FCPXML positive rotation = CCW in Y-up = negative angle in Y-down screen coordinates
    rad = math.radians(-float(rotation_deg))
    c, sn = math.cos(rad), math.sin(rad)

    errs = []
    min_mx = 1e9
    min_my = 1e9
    for cx, cy in ((0.0, 0.0), (canvas_w, 0.0), (0.0, canvas_h), (canvas_w, canvas_h)):
        dx = cx - px
        dy = cy - py
        # Inverse rotate canvas corner into source-aligned frame
        lx = dx * c + dy * sn
        ly = -dx * sn + dy * c
        mx = half_w - abs(lx)
        my = half_h - abs(ly)
        min_mx = min(min_mx, mx)
        min_my = min(min_my, my)
        if mx < -0.5 or my < -0.5:
            errs.append(f"corner ({int(cx)},{int(cy)}) outside source by ({mx:.1f}px, {my:.1f}px)")
    if errs:
        raise ValueError(f"Rotated framing border violation on {name}: " + "; ".join(errs))
    return {
        "left": round(px - half_w, 1), "right": round(px + half_w, 1),
        "top": round(py - half_h, 1), "bottom": round(py + half_h, 1),
        "min_corner_margin_x_px": round(min_mx, 1), "min_corner_margin_y_px": round(min_my, 1),
    }


def apply_framing(fcproj_path, profile_path, mc_seq_name="MC_Interview_Master"):
    check_no_filmcraft_gui()
    profile = json.load(open(profile_path, "r", encoding="utf-8"))
    rules = profile["clips"]  # dict: filename -> {scale, px, py, src_w, src_h}
    canvas_w = float(profile.get("canvas_w", 1920.0))
    canvas_h = float(profile.get("canvas_h", 1080.0))

    fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
    items = fc["project"]["items"]

    mc_seq = None
    for _k, it in items.items():
        if "Sequence" in it.get("kind", {}) and it["name"] == mc_seq_name:
            mc_seq = it["kind"]["Sequence"]
            break
    if not mc_seq:
        raise RuntimeError(f"Sequence '{mc_seq_name}' not found in {fcproj_path}")

    updated = []
    missing = []
    for tr in mc_seq["video_tracks"]:
        for c in tr["items"]:
            cname = c["name"]
            rule = rules.get(cname) or rules.get(cname.lower())
            if not rule:
                # Try wildcard prefix match (e.g. "C46" -> Sony 4K)
                for rk, rv in rules.items():
                    if rk.endswith("*") and cname.lower().startswith(rk[:-1].lower()):
                        rule = rv
                        break
            if not rule:
                missing.append(f"{tr['name']}/{cname}")
                continue

            src_w = float(rule.get("src_w", 1920.0))
            src_h = float(rule.get("src_h", 1080.0))
            scale = float(rule["scale"])
            px = float(rule["px"])
            py = float(rule["py"])
            rot = float(rule.get("rotation", 0.0))
            flip_h = bool(rule.get("flip_h", False))
            bounds = assert_zero_black_borders(cname, src_w, src_h, scale, px, py, rotation_deg=rot, canvas_w=canvas_w, canvas_h=canvas_h)

            mot = next((e for e in c.get("effects", []) if e["effect"] == "motion"), None)
            if mot is None:
                mot = {"effect": "motion", "enabled": True, "params": {}}
                c.setdefault("effects", []).insert(0, mot)
            mot["enabled"] = True
            mot["params"] = {
                "anchor": {"value": {"Vec2": {"x": src_w * 0.5, "y": src_h * 0.5}}},
                "anti_flicker": {"value": {"Float": 0.0}},
                "position": {"value": {"Vec2": {"x": px, "y": py}}},
                "rotation": {"value": {"Float": rot}},
                "scale": {"value": {"Float": scale}},
                "scale_width": {"value": {"Float": -scale if flip_h else scale}},
                "uniform_scale": {"value": {"Bool": not flip_h}},
            }
            updated.append({
                "track": tr["name"], "cid": c["id"], "clip": cname,
                "scale": scale, "px": px, "py": py, "rotation": rot, "flip_h": flip_h, "bounds": bounds,
            })

    if missing:
        raise RuntimeError(f"Missing framing rules for clips: {missing}")

    with open(fcproj_path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)

    fcproj_twin.sync_twin(
        fcproj_path, actor="ai", op="reframe_multicam",
        note=f"Applied broadcast framing to {len(updated)} clips in {mc_seq_name} (0 black borders)",
    )
    return updated


def render_verify_sheet(fcproj_path, verify_dir, samples, mc_seq_name="MC_Interview_Master"):
    """
    Renders reframed frames directly through `filmcraft-cli render` on `MC_Interview_Master`
    (temporarily muting tracks above target angle in a scratch copy so EVERY camera angle
    is verified cleanly through FilmCraft's exact compositor!) and draws Rule-of-Thirds grid.
    """
    from PIL import Image, ImageDraw

    os.makedirs(verify_dir, exist_ok=True)
    # Create a temporary copy of .fcproj in verify_dir for angle-isolated rendering
    base_fc = json.load(open(fcproj_path, "r", encoding="utf-8"))
    mc_seq_id = None
    for _k, it in base_fc["project"]["items"].items():
        if "Sequence" in it.get("kind", {}) and it["name"] == mc_seq_name:
            mc_seq_id = int(it["id"])
            break

    rendered_tiles = []
    for idx, sp in enumerate(samples):
        ang_idx = int(sp["track_idx"])
        t_sec = float(sp["mc_time_s"])
        label = sp["label"]

        tmp_proj = os.path.join(verify_dir, f"_tmp_ang_{ang_idx}.fcproj")
        fc_copy = json.loads(json.dumps(base_fc))
        for _k, it in fc_copy["project"]["items"].items():
            if "Sequence" in it.get("kind", {}) and int(it["id"]) == mc_seq_id:
                for ti, tr in enumerate(it["kind"]["Sequence"]["video_tracks"]):
                    tr["enabled"] = (ti == ang_idx)
        fc_copy.setdefault("view", {})["active_sequence"] = mc_seq_id
        with open(tmp_proj, "w", encoding="utf-8") as f:
            json.dump(fc_copy, f, ensure_ascii=False)

        out_png = os.path.join(verify_dir, f"frame_{idx+1:02d}_{sp['tag']}.png")
        r = subprocess.run(
            [FILMCRAFT_CLI, "--project", tmp_proj, "render",
             "--seconds", f"{t_sec:.2f}", "--out", out_png, "--scale", str(sp.get("render_scale", 1.0))],
            capture_output=True, text=True, encoding="utf-8",
        )
        if r.returncode != 0 or not os.path.exists(out_png):
            raise RuntimeError(f"Render failed for {label}: {r.stdout}\n{r.stderr}")
        rendered_tiles.append((label, out_png))

    # Build 2x4 or 3x3 contact sheet with Rule-of-Thirds cyan + Center white grid
    tw, th = 960, 540
    cols = 4 if len(rendered_tiles) >= 8 else 3
    rows = (len(rendered_tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (15, 15, 18))
    draw = ImageDraw.Draw(sheet)

    for i, (label, png_path) in enumerate(rendered_tiles):
        im = Image.open(png_path).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        ox = (i % cols) * tw
        oy = (i // cols) * th
        sheet.paste(im, (ox, oy))
        # Rule of thirds (cyan)
        for frac in (1/3, 2/3):
            x = ox + int(round(tw * frac))
            y = oy + int(round(th * frac))
            draw.line([(x, oy), (x, oy + th)], fill=(0, 220, 255), width=1)
            draw.line([(ox, y), (ox + tw, y)], fill=(0, 220, 255), width=1)
        # Center cross (white)
        draw.line([(ox + tw // 2, oy), (ox + tw // 2, oy + th)], fill=(255, 255, 255), width=1)
        draw.line([(ox, oy + th // 2), (ox + tw, oy + th // 2)], fill=(255, 255, 255), width=1)
        # Label banner
        draw.rectangle([ox, oy, ox + tw, oy + 26], fill=(10, 10, 14))
        draw.text((ox + 10, oy + 6), label, fill=(255, 240, 140))

    sheet_path = os.path.join(verify_dir, "reframed_verify_sheet.jpg")
    sheet.save(sheet_path, quality=92)
    # Clean temporary fcproj copies
    for fn in os.listdir(verify_dir):
        if fn.startswith("_tmp_ang_") and fn.endswith(".fcproj"):
            try:
                os.remove(os.path.join(verify_dir, fn))
            except OSError:
                pass
    return sheet_path, [p for _, p in rendered_tiles]


def main():
    ap = argparse.ArgumentParser(description="Calibrate broadcast framing inside MC_Interview_Master")
    ap.add_argument("--fcproj", required=True)
    ap.add_argument("--profile", required=True, help="JSON framing profile")
    ap.add_argument("--verify-dir", default=None)
    args = ap.parse_args()

    updated = apply_framing(args.fcproj, args.profile)
    res = {"updated_clips": len(updated), "clips": updated}
    if args.verify_dir:
        profile = json.load(open(args.profile, "r", encoding="utf-8"))
        if profile.get("verify_samples"):
            sheet, frames = render_verify_sheet(args.fcproj, args.verify_dir, profile["verify_samples"])
            res["verify_sheet"] = sheet
            res["verify_frames"] = frames
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
