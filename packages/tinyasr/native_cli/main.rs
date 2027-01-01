//! Minimal, zero-dependency CLI wrapper around official `dkaraush/tinyasr`.
//! Licensed under GPL-3.0-or-later (matching upstream `dkaraush/tinyasr`).
//!
//! Reads raw 16 kHz mono f32le PCM from stdin (`--pcm-stdin`) or a file (`--pcm-file`)
//! and emits UTF-8 JSON to stdout with word-level timestamps, segmented utterances,
//! and optional language identification (`detect-lang`).

use std::env;
use std::fs::File;
use std::io::{self, Read, Write};
use std::path::Path;
use std::process;
use std::time::Instant;

const CLI_VERSION: &str = "0.1.0";
const CHUNK_SAMPLES: usize = 16_000; // 1.0 s of 16 kHz mono f32 audio

fn json_escape(s: &str, out: &mut String) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                const HEX: &[u8; 16] = b"0123456789abcdef";
                let v = c as usize;
                out.push_str("\\u00");
                out.push(HEX[(v >> 4) & 15] as char);
                out.push(HEX[v & 15] as char);
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn push_f64(out: &mut String, val: f64, decimals: usize) {
    if !val.is_finite() {
        out.push_str("0.0");
        return;
    }
    match decimals {
        2 => out.push_str(&format!("{:.2}", val)),
        3 => out.push_str(&format!("{:.3}", val)),
        4 => out.push_str(&format!("{:.4}", val)),
        _ => out.push_str(&format!("{:.3}", val)),
    }
}

fn die(msg: &str) -> ! {
    eprintln!("ERROR: {msg}");
    process::exit(1);
}

fn default_threads() -> usize {
    std::thread::available_parallelism()
        .map(|n| n.get().clamp(1, 4))
        .unwrap_or(4)
}

fn parse_flag_value(args: &[String], i: &mut usize, flag: &str) -> String {
    if *i + 1 >= args.len() {
        die(&format!("missing value for {flag}"));
    }
    *i += 1;
    args[*i].clone()
}

/// Streams raw little-endian f32 PCM from any `Read` source in `CHUNK_SAMPLES`-sized slices,
/// preserving byte alignment across partial reads (important for pipes on Windows/POSIX).
fn stream_f32le<R: Read, F: FnMut(&[f32])>(mut reader: R, mut on_chunk: F) -> io::Result<usize> {
    let mut raw_buf = vec![0u8; CHUNK_SAMPLES * 4];
    let mut carry = [0u8; 4];
    let mut carry_len: usize = 0;
    let mut samples = Vec::with_capacity(CHUNK_SAMPLES + 1);
    let mut total_samples: usize = 0;

    loop {
        let n = reader.read(&mut raw_buf)?;
        if n == 0 {
            break;
        }
        samples.clear();
        let mut offset = 0usize;
        if carry_len > 0 {
            let need = 4 - carry_len;
            if n < need {
                carry[carry_len..carry_len + n].copy_from_slice(&raw_buf[..n]);
                carry_len += n;
                continue;
            }
            carry[carry_len..4].copy_from_slice(&raw_buf[..need]);
            samples.push(f32::from_le_bytes(carry));
            carry_len = 0;
            offset = need;
        }
        let body = &raw_buf[offset..n];
        let full = body.len() / 4;
        for chunk in body[..full * 4].chunks_exact(4) {
            samples.push(f32::from_le_bytes([chunk[0], chunk[1], chunk[2], chunk[3]]));
        }
        let rem = body.len() % 4;
        if rem > 0 {
            carry[..rem].copy_from_slice(&body[full * 4..]);
            carry_len = rem;
        }
        if !samples.is_empty() {
            total_samples += samples.len();
            on_chunk(&samples);
        }
    }
    Ok(total_samples)
}

fn append_word_text(dest: &mut String, word: &tinyasr::Word) {
    if word.text == "\n" || word.text == "\n\n" {
        if !dest.is_empty() && !dest.ends_with('\n') {
            dest.push_str(&word.text);
        }
        return;
    }
    if !dest.is_empty() && !word.join && !dest.ends_with('\n') && !dest.ends_with(' ') {
        dest.push(' ');
    }
    dest.push_str(&word.text);
}

struct SegmentOut {
    start: f32,
    end: f32,
    text: String,
    words: Vec<tinyasr::Word>,
}

fn push_piece(
    piece: Vec<tinyasr::Word>,
    full_text: &mut String,
    all_words: &mut Vec<tinyasr::Word>,
    segments: &mut Vec<SegmentOut>,
) {
    if piece.is_empty() {
        return;
    }
    let mut seg_text = String::new();
    let mut seg_words: Vec<tinyasr::Word> = Vec::new();
    let mut seg_start: Option<f32> = None;
    let mut seg_end: f32 = 0.0;

    for w in piece {
        append_word_text(full_text, &w);
        if w.text.trim().is_empty() {
            if w.text.contains('\n') && !seg_words.is_empty() {
                segments.push(SegmentOut {
                    start: seg_start.unwrap_or(0.0),
                    end: seg_end,
                    text: seg_text.trim().to_string(),
                    words: std::mem::take(&mut seg_words),
                });
                seg_text.clear();
                seg_start = None;
                seg_end = 0.0;
            }
            continue;
        }
        append_word_text(&mut seg_text, &w);
        if seg_start.is_none() {
            seg_start = Some(w.start);
        }
        if w.end >= seg_end {
            seg_end = w.end;
        }
        all_words.push(w.clone());
        seg_words.push(w);
    }

    if !seg_words.is_empty() {
        segments.push(SegmentOut {
            start: seg_start.unwrap_or(0.0),
            end: seg_end,
            text: seg_text.trim().to_string(),
            words: seg_words,
        });
    }
}

fn write_words_json(words: &[tinyasr::Word], out: &mut String) {
    out.push('[');
    for (i, w) in words.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str("{\"text\":");
        json_escape(&w.text, out);
        out.push_str(",\"start\":");
        push_f64(out, w.start as f64, 3);
        out.push_str(",\"end\":");
        push_f64(out, w.end as f64, 3);
        if w.join {
            out.push_str(",\"join\":true");
        }
        out.push('}');
    }
    out.push(']');
}

fn cmd_inspect_model(args: &[String]) {
    let mut model_path = String::new();
    let mut vad_path = String::new();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--model" => model_path = parse_flag_value(args, &mut i, "--model"),
            "--vad" => vad_path = parse_flag_value(args, &mut i, "--vad"),
            other => die(&format!("unknown flag for inspect-model: {other}")),
        }
        i += 1;
    }
    if model_path.is_empty() || vad_path.is_empty() {
        die("inspect-model requires --model <path.tzf> and --vad <path/silero_vad.onnx>");
    }
    let models = tinyasr::Models::load_file(&model_path, &vad_path)
        .unwrap_or_else(|e| die(&format!("failed to load model: {e}")));
    let langs = models.langs();
    let mut out = String::new();
    out.push_str("{\"api_version\":");
    out.push_str(&tinyasr::version().to_string());
    out.push_str(",\"chunk_ms\":");
    out.push_str(&models.chunk_ms().to_string());
    out.push_str(",\"langs\":[");
    for (idx, code) in langs.iter().enumerate() {
        if idx > 0 {
            out.push(',');
        }
        json_escape(code, &mut out);
    }
    out.push_str("]}\n");
    let _ = io::stdout().write_all(out.as_bytes());
}

fn cmd_detect_lang(args: &[String]) {
    let mut lid_path = String::new();
    let mut vad_path = String::new();
    let mut candidates_csv = String::new();
    let mut threads = default_threads();
    let mut pcm_stdin = false;
    let mut pcm_file = String::new();

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--lid" => lid_path = parse_flag_value(args, &mut i, "--lid"),
            "--vad" => vad_path = parse_flag_value(args, &mut i, "--vad"),
            "--candidates" => candidates_csv = parse_flag_value(args, &mut i, "--candidates"),
            "--threads" => {
                let raw = parse_flag_value(args, &mut i, "--threads");
                threads = raw.parse().unwrap_or_else(|_| die("invalid --threads"));
            }
            "--pcm-stdin" => pcm_stdin = true,
            "--pcm-file" => pcm_file = parse_flag_value(args, &mut i, "--pcm-file"),
            other => die(&format!("unknown flag for detect-lang: {other}")),
        }
        i += 1;
    }

    if lid_path.is_empty() {
        die("detect-lang requires --lid <path/tinylid.bin>");
    }
    if !pcm_stdin && pcm_file.is_empty() {
        die("detect-lang requires --pcm-stdin or --pcm-file <path>");
    }

    let mut lid = tinyasr::lid::Model::from_file(&lid_path)
        .unwrap_or_else(|e| die(&format!("failed to load tinylid model: {e}")));
    if !vad_path.is_empty() {
        let vad_bytes = std::fs::read(&vad_path)
            .unwrap_or_else(|e| die(&format!("failed to read vad file: {e}")));
        lid.set_vad(&vad_bytes)
            .unwrap_or_else(|e| die(&format!("failed to bind vad to tinylid: {e}")));
    }
    lid.set_threads(threads.max(1));

    // tinylid inspects up to the first ~60 s of speech; cap buffer at 90 s to stay lightweight.
    let max_samples = 90 * tinyasr::SAMPLE_RATE as usize;
    let mut audio: Vec<f32> = Vec::new();
    let read_res = if pcm_stdin {
        stream_f32le(io::stdin().lock(), |chunk| {
            if audio.len() < max_samples {
                let take = (max_samples - audio.len()).min(chunk.len());
                audio.extend_from_slice(&chunk[..take]);
            }
        })
    } else {
        let f = File::open(&pcm_file).unwrap_or_else(|e| die(&format!("cannot open pcm file: {e}")));
        stream_f32le(f, |chunk| {
            if audio.len() < max_samples {
                let take = (max_samples - audio.len()).min(chunk.len());
                audio.extend_from_slice(&chunk[..take]);
            }
        })
    };
    if let Err(e) = read_res {
        die(&format!("failed reading pcm audio: {e}"));
    }

    let cands: Vec<&str> = candidates_csv
        .split(',')
        .map(|s| s.trim())
        .filter(|s| !s.is_empty())
        .collect();
    let detected = lid.detect(&audio, &cands);

    let mut out = String::new();
    match detected {
        Some((lang, prob)) => {
            out.push_str("{\"detected\":true,\"language\":");
            json_escape(&lang, &mut out);
            out.push_str(",\"probability\":");
            push_f64(&mut out, prob as f64, 4);
            out.push_str("}\n");
        }
        None => {
            out.push_str("{\"detected\":false,\"language\":null,\"probability\":0.0}\n");
        }
    }
    let _ = io::stdout().write_all(out.as_bytes());
}

fn cmd_transcribe(args: &[String]) {
    let mut model_path = String::new();
    let mut vad_path = String::new();
    let mut para_path = String::new();
    let mut lang = String::from("fa");
    let mut beam: usize = tinyasr::DEFAULT_BEAM;
    let mut threads: usize = default_threads();
    let mut pcm_stdin = false;
    let mut pcm_file = String::new();
    let mut ctx_title = String::new();
    let mut ctx_desc = String::new();
    let mut ctx_caption = String::new();
    let mut ctx_score: f32 = tinyasr::DEFAULT_CONTEXT_SCORE;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--model" => model_path = parse_flag_value(args, &mut i, "--model"),
            "--vad" => vad_path = parse_flag_value(args, &mut i, "--vad"),
            "--para" => para_path = parse_flag_value(args, &mut i, "--para"),
            "--lang" => lang = parse_flag_value(args, &mut i, "--lang"),
            "--beam" => {
                let raw = parse_flag_value(args, &mut i, "--beam");
                beam = raw.parse().unwrap_or_else(|_| die("invalid --beam"));
            }
            "--threads" => {
                let raw = parse_flag_value(args, &mut i, "--threads");
                threads = raw.parse().unwrap_or_else(|_| die("invalid --threads"));
            }
            "--pcm-stdin" => pcm_stdin = true,
            "--pcm-file" => pcm_file = parse_flag_value(args, &mut i, "--pcm-file"),
            "--context-title" => ctx_title = parse_flag_value(args, &mut i, "--context-title"),
            "--context-desc" => ctx_desc = parse_flag_value(args, &mut i, "--context-desc"),
            "--context-caption" => ctx_caption = parse_flag_value(args, &mut i, "--context-caption"),
            "--context-score" => {
                let raw = parse_flag_value(args, &mut i, "--context-score");
                ctx_score = raw.parse().unwrap_or_else(|_| die("invalid --context-score"));
            }
            other => die(&format!("unknown flag for transcribe: {other}")),
        }
        i += 1;
    }

    if model_path.is_empty() || vad_path.is_empty() {
        die("transcribe requires --model <path.tzf> and --vad <path/silero_vad.onnx>");
    }
    if !pcm_stdin && pcm_file.is_empty() {
        die("transcribe requires --pcm-stdin or --pcm-file <path>");
    }

    let t0 = Instant::now();
    let mut models = tinyasr::Models::load_file(&model_path, &vad_path)
        .unwrap_or_else(|e| die(&format!("failed to load models: {e}")));
    if !para_path.is_empty() {
        models
            .set_para_file(Some(Path::new(&para_path)))
            .unwrap_or_else(|e| die(&format!("failed to load tinypar model: {e}")));
    }
    models.set_threads(threads.max(1));

    let mut tr = tinyasr::Transcription::new(&models, &lang, beam.max(1))
        .unwrap_or_else(|e| die(&format!("failed to start transcription: {e}")));

    let mut ctx_sources: Vec<(&str, f32)> = Vec::new();
    if !ctx_title.trim().is_empty() {
        ctx_sources.push((ctx_title.as_str(), 2.0));
    }
    if !ctx_caption.trim().is_empty() {
        ctx_sources.push((ctx_caption.as_str(), 1.3));
    }
    if !ctx_desc.trim().is_empty() {
        ctx_sources.push((ctx_desc.as_str(), 1.0));
    }
    if !ctx_sources.is_empty() {
        tr.set_context(&ctx_sources, ctx_score);
    }

    let mut full_text = String::new();
    let mut all_words: Vec<tinyasr::Word> = Vec::new();
    let mut segments: Vec<SegmentOut> = Vec::new();

    let total_samples = if pcm_stdin {
        stream_f32le(io::stdin().lock(), |chunk| {
            tr.push(chunk);
            for piece in tr.by_ref() {
                push_piece(piece, &mut full_text, &mut all_words, &mut segments);
            }
        })
    } else {
        let f = File::open(&pcm_file).unwrap_or_else(|e| die(&format!("cannot open pcm file: {e}")));
        stream_f32le(f, |chunk| {
            tr.push(chunk);
            for piece in tr.by_ref() {
                push_piece(piece, &mut full_text, &mut all_words, &mut segments);
            }
        })
    }
    .unwrap_or_else(|e| die(&format!("failed reading pcm stream: {e}")));

    tr.finish();
    for piece in tr.by_ref() {
        push_piece(piece, &mut full_text, &mut all_words, &mut segments);
    }

    let elapsed_s = t0.elapsed().as_secs_f64();
    let audio_duration_s = total_samples as f64 / tinyasr::SAMPLE_RATE as f64;
    let rtf = if audio_duration_s > 0.0 {
        elapsed_s / audio_duration_s
    } else {
        0.0
    };

    let mut out = String::with_capacity(full_text.len() * 2 + all_words.len() * 48 + 512);
    out.push_str("{\"engine\":\"tinyasr\",\"cli_version\":");
    json_escape(CLI_VERSION, &mut out);
    out.push_str(",\"api_version\":");
    out.push_str(&tinyasr::version().to_string());
    out.push_str(",\"language\":");
    json_escape(&lang, &mut out);
    out.push_str(",\"beam\":");
    out.push_str(&beam.max(1).to_string());
    out.push_str(",\"threads\":");
    out.push_str(&threads.max(1).to_string());
    out.push_str(",\"audio_duration_s\":");
    push_f64(&mut out, audio_duration_s, 3);
    out.push_str(",\"elapsed_s\":");
    push_f64(&mut out, elapsed_s, 3);
    out.push_str(",\"rtf\":");
    push_f64(&mut out, rtf, 4);
    out.push_str(",\"word_count\":");
    out.push_str(&all_words.len().to_string());
    out.push_str(",\"text\":");
    json_escape(full_text.trim(), &mut out);
    out.push_str(",\"segments\":[");
    for (idx, seg) in segments.iter().enumerate() {
        if idx > 0 {
            out.push(',');
        }
        out.push_str("{\"start\":");
        push_f64(&mut out, seg.start as f64, 3);
        out.push_str(",\"end\":");
        push_f64(&mut out, seg.end as f64, 3);
        out.push_str(",\"text\":");
        json_escape(&seg.text, &mut out);
        out.push_str(",\"words\":");
        write_words_json(&seg.words, &mut out);
        out.push('}');
    }
    out.push_str("],\"words\":");
    write_words_json(&all_words, &mut out);
    out.push_str("}\n");

    io::stdout()
        .write_all(out.as_bytes())
        .unwrap_or_else(|e| die(&format!("failed writing stdout: {e}")));
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.is_empty() || matches!(args[0].as_str(), "-h" | "--help" | "help") {
        println!(
            "tinyasr-cli {CLI_VERSION} (tinyasr api v{})\n\
             Usage:\n\
             \x20 tinyasr-cli --version\n\
             \x20 tinyasr-cli inspect-model --model <path.tzf> --vad <silero_vad.onnx>\n\
             \x20 tinyasr-cli detect-lang --lid <tinylid.bin> [--vad <silero_vad.onnx>] [--candidates fa,en] --pcm-stdin\n\
             \x20 tinyasr-cli transcribe --model <path.tzf> --vad <silero_vad.onnx> --lang fa [--para <tinypar.tpar>] [--beam 4] [--threads 4] --pcm-stdin",
            tinyasr::version()
        );
        return;
    }
    match args[0].as_str() {
        "--version" | "-V" | "version" => {
            println!("tinyasr-cli {CLI_VERSION} (tinyasr api v{})", tinyasr::version());
        }
        "inspect-model" => cmd_inspect_model(&args[1..]),
        "detect-lang" => cmd_detect_lang(&args[1..]),
        "transcribe" => cmd_transcribe(&args[1..]),
        other => die(&format!("unknown subcommand: {other}")),
    }
}
