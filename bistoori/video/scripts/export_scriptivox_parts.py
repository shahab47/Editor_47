"""
Bistoori Video — Clean Synced Scriptivox MP3 Exporter (`export_scriptivox_parts.py` v1.0).

Exports ultra-lightweight ~29-minute 16kbps mono 16kHz MP3 chunks (~3.5 MB each, exact Sepanj standard)
directly from the Strip-Bled, synced, leveled Host+Guest mix so Scriptivox (or any ASR) gets crystal-clear,
zero-echo, zero-street-noise speech!
Also writes `04_transcripts/for_scriptivox/scriptivox_map.json` mapping EVERY second of every MP3 chunk
back to exact `(source_file, raw_start_s, live_start_s)` so imported `.srt` files automatically carry
permanent raw-file traceability through any future cuts or moves via `fcproj_twin.py`!
"""
import argparse
import json
import os
import subprocess
import wave
import numpy as np

FFMPEG = "ffmpeg"


def render_clean_block_wav(blk, sr=16000, scratch_dir=None):
    """Render one block's clean de-bled + leveled Host+Guest mono 16kHz numpy array."""
    dur_s = float(blk["dur_s"])
    n_samples = int(round(dur_s * sr))

    def decode_slice(path, start_s, dur, mono_left=False):
        cmd = [FFMPEG, "-hide_banner", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{dur:.3f}", "-i", path, "-vn"]
        if mono_left:
            cmd += ["-af", "pan=mono|c0=c0,highpass=f=90"]
        else:
            cmd += ["-af", "highpass=f=85"]
        cmd += ["-ar", str(sr), "-ac", "1", "-f", "s16le", "-"]
        raw = subprocess.check_output(cmd)
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if len(x) < n_samples:
            x = np.pad(x, (0, n_samples - len(x)))
        return x[:n_samples]

    def apply_keep_mask(x, intervals, gain_db, fade_s=0.05):
        mask = np.zeros(len(x), dtype=np.float32)
        fade_n = max(1, int(round(fade_s * sr)))
        for s, e in intervals:
            i0 = max(0, int(round(s * sr)))
            i1 = min(len(x), int(round(e * sr)))
            if i1 <= i0:
                continue
            seg = np.ones(i1 - i0, dtype=np.float32)
            fn = min(fade_n, (i1 - i0) // 3)
            if fn > 1:
                seg[:fn] = np.linspace(0.0, 1.0, fn, dtype=np.float32)
                seg[-fn:] = np.linspace(1.0, 0.0, fn, dtype=np.float32)
            mask[i0:i1] = np.maximum(mask[i0:i1], seg)
        g = 10.0 ** (float(gain_db) / 20.0)
        return x * mask * g

    xg = decode_slice(blk["cam1_path"], blk["cam1_start"], dur_s, mono_left=False)
    xh = decode_slice(blk["cam3_path"], blk["cam3_start"], dur_s, mono_left=True)
    mg = apply_keep_mask(xg, blk["guest_audio_ivs"], blk["guest_gain_db"])
    mh = apply_keep_mask(xh, blk["host_audio_ivs"], blk["host_gain_db"])
    mix = np.tanh((mg + mh) * 0.95) / 0.95  # gentle soft clip safety
    return np.clip(mix, -0.98, 0.98)


def export_parts(blocks_json_path, chunk_min=29.5):
    meta = json.load(open(blocks_json_path, "r", encoding="utf-8"))
    ep_root = meta["episode_root"]
    out_dir = os.path.join(ep_root, "04_transcripts", "for_scriptivox")
    os.makedirs(out_dir, exist_ok=True)
    sr = 16000

    # Concatenate all blocks in memory (~145 min @ 16kHz float32 = ~530 MB; use int16 -> 265 MB!)
    full_chunks = []
    block_spans = []
    cursor_s = 0.0
    for blk in meta["blocks"]:
        print(f"  Rendering clean de-bled mix for Block {blk['block']} ({blk['dur_s']:.1f}s)...")
        arr = render_clean_block_wav(blk, sr=sr)
        pcm16 = (arr * 32767.0).astype(np.int16)
        full_chunks.append(pcm16)
        block_spans.append({
            "block": blk["block"],
            "label": blk["label"],
            "mix_start_s": round(cursor_s, 3),
            "mix_end_s": round(cursor_s + blk["dur_s"], 3),
            "live_start_s": blk["live_start_s"],
            "cam1_file": os.path.basename(blk["cam1_path"]),
            "cam1_start_s": blk["cam1_start"],
            "cam3_file": os.path.basename(blk["cam3_path"]),
            "cam3_start_s": blk["cam3_start"],
            "host_audio_ivs": blk["host_audio_ivs"],
            "guest_audio_ivs": blk["guest_audio_ivs"],
        })
        cursor_s += blk["dur_s"]

    full_pcm = np.concatenate(full_chunks)
    total_s = len(full_pcm) / sr
    chunk_s = chunk_min * 60.0
    n_parts = int(np.ceil(total_s / chunk_s))
    parts_meta = []

    for idx in range(n_parts):
        s_s = idx * chunk_s
        e_s = min(total_s, (idx + 1) * chunk_s)
        i0 = int(round(s_s * sr))
        i1 = int(round(e_s * sr))
        mp3_name = f"bistoori_online_03_part_{idx+1:02d}.mp3"
        mp3_path = os.path.join(out_dir, mp3_name)
        cmd = [
            FFMPEG, "-y", "-hide_banner", "-v", "error",
            "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
            "-c:a", "libmp3lame", "-b:a", "16k", mp3_path,
        ]
        p = subprocess.run(cmd, input=full_pcm[i0:i1].tobytes(), check=True)
        sz_mb = round(os.path.getsize(mp3_path) / 1048576.0, 2)
        parts_meta.append({
            "part": idx + 1,
            "file": mp3_name,
            "mix_start_s": round(s_s, 3),
            "mix_end_s": round(e_s, 3),
            "dur_s": round(e_s - s_s, 2),
            "size_mb": sz_mb,
        })
        print(f"  Wrote {mp3_name}: {e_s - s_s:.1f}s ({sz_mb} MB)")

    map_path = os.path.join(out_dir, "scriptivox_map.json")
    with open(map_path, "w", encoding="utf-8") as f:
        json.dump({
            "fcproj": meta["fcproj"],
            "main_sequence": meta["main_sequence"],
            "total_interview_s": round(total_s, 2),
            "parts": parts_meta,
            "block_spans": block_spans,
        }, f, ensure_ascii=False, indent=2)
    print(f"Saved Scriptivox provenance map: {map_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks-json", required=True)
    ap.add_argument("--chunk-min", type=float, default=29.5)
    args = ap.parse_args()
    export_parts(args.blocks_json, chunk_min=args.chunk_min)
