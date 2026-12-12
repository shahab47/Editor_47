//! High-definition zoomed waveform rendering for long disk-streamed audio files (`StreamedAudio`).
//!
//! Upstream SoundCraft draws disk-streamed files exclusively from their coarse `OVERVIEW_FRAMES`
//! (256-sample, ~5.33 ms @ 48 kHz) overview cache at every zoom level, causing blocky staircase
//! rectangles when editing long recordings closely. This module keeps zoomed-out views on the fast
//! overview cache, and whenever zoom goes finer than `OVERVIEW_FRAMES` samples per physical pixel:
//! - Decodes only the small visible 65,536-frame tiles asynchronously on a dedicated worker thread
//!   via `StreamedAudio::decode_span` (zero UI blocking, zero interference with realtime playback).
//! - Builds `craft_audio::Peaks` per tile in the background for O(log n) exact per-pixel queries.
//! - Stores tiles in a strictly bounded LRU cache (<= 32 MB total across all tracks).
//! - Draws missing tiles seamlessly from `st.overview()` until the background decode finishes (~1 ms),
//!   then repaints with razor-sharp per-pixel peaks and sample-level line drawing (`step <= 1.0`),
//!   matching SoundCraft's in-memory `channel()` renderer and Studio One.

use super::{Canvas, Grid, bands, level, mean_power};
use egui::{Color32, Rect, Shape, Stroke, pos2};
use soundcraft_mix::StreamedAudio;
use soundcraft_model::Clip;
use soundcraft_time::Samples;
use std::sync::Arc;

#[cfg(target_arch = "wasm32")]
pub(super) fn draw_streamed_hd(
    _canvas: Canvas<'_>,
    _clip: &Clip,
    _st: &Arc<StreamedAudio>,
    _channels: usize,
    _body: Rect,
    _wave: Color32,
) -> bool {
    false
}

#[cfg(not(target_arch = "wasm32"))]
pub(super) use native::draw_streamed_hd;

#[cfg(not(target_arch = "wasm32"))]
mod native {
    use super::*;
    use craft_audio::peaks::Peaks;
    use std::collections::{HashMap, HashSet};
    use std::sync::{Condvar, Mutex, OnceLock, Weak};

    /// Frames decoded per aligned tile (~1.365 s at 48 kHz; 256 KB mono / 512 KB stereo).
    pub(super) const TILE_FRAMES: usize = 1 << 16;
    const TILE_FRAMES_U64: u64 = TILE_FRAMES as u64;
    /// Total RAM cap across all cached HD waveform tiles (32 MB).
    const MAX_CACHE_BYTES: usize = 32 * 1024 * 1024;
    /// Maximum tiles fetched for a single visible clip draw (~22 s @ 48 kHz).
    const MAX_VISIBLE_TILES: u64 = 16;
    /// Maximum pending jobs kept in the LIFO background decode queue.
    const MAX_QUEUE: usize = 64;

    #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
    struct TileKey {
        ptr: usize,
        frames: u64,
        channels: usize,
        tile: u64,
    }

    impl TileKey {
        fn new(st: &Arc<StreamedAudio>, tile: u64) -> Self {
            Self { ptr: Arc::as_ptr(st) as usize, frames: st.frames(), channels: st.channels(), tile }
        }
    }

    pub(super) struct Tile {
        pub(super) channels: Vec<Vec<f32>>,
        pub(super) peaks: Vec<Peaks>,
    }

    impl Tile {
        pub(super) fn from_channels(channels: Vec<Vec<f32>>) -> Self {
            let peaks = channels.iter().map(|c| Peaks::build(c)).collect();
            Self { channels, peaks }
        }

        fn approx_bytes(&self) -> usize {
            let samples: usize = self.channels.iter().map(|c| c.len() * size_of::<f32>()).sum();
            // Peaks tree overhead is ~10% of sample bytes.
            samples + samples / 8
        }
    }

    struct CacheEntry {
        owner: Weak<StreamedAudio>,
        tile: Arc<Tile>,
        bytes: usize,
        last_used: u64,
    }

    struct LruCache {
        entries: HashMap<TileKey, CacheEntry>,
        total_bytes: usize,
        max_bytes: usize,
        tick: u64,
    }

    impl LruCache {
        fn new(max_bytes: usize) -> Self {
            Self { entries: HashMap::new(), total_bytes: 0, max_bytes, tick: 0 }
        }

        fn get(&mut self, key: TileKey, owner: &Arc<StreamedAudio>) -> Option<Arc<Tile>> {
            let valid = self
                .entries
                .get(&key)
                .is_some_and(|e| e.owner.strong_count() > 0 && std::ptr::eq(e.owner.as_ptr(), Arc::as_ptr(owner)));
            if !valid {
                if let Some(stale) = self.entries.remove(&key) {
                    self.total_bytes = self.total_bytes.saturating_sub(stale.bytes);
                }
                return None;
            }
            self.tick = self.tick.wrapping_add(1);
            let tick = self.tick;
            let entry = self.entries.get_mut(&key)?;
            entry.last_used = tick;
            Some(Arc::clone(&entry.tile))
        }

        fn insert(&mut self, key: TileKey, owner: Weak<StreamedAudio>, tile: Arc<Tile>) {
            self.prune_dead();
            let bytes = tile.approx_bytes();
            if let Some(old) = self.entries.remove(&key) {
                self.total_bytes = self.total_bytes.saturating_sub(old.bytes);
            }
            self.tick = self.tick.wrapping_add(1);
            self.entries.insert(key, CacheEntry { owner, tile, bytes, last_used: self.tick });
            self.total_bytes = self.total_bytes.saturating_add(bytes);
            self.evict_to_cap();
        }

        fn prune_dead(&mut self) {
            let dead: Vec<TileKey> = self.entries.iter().filter(|(_, e)| e.owner.strong_count() == 0).map(|(&k, _)| k).collect();
            for k in dead {
                if let Some(old) = self.entries.remove(&k) {
                    self.total_bytes = self.total_bytes.saturating_sub(old.bytes);
                }
            }
        }

        fn evict_to_cap(&mut self) {
            while self.total_bytes > self.max_bytes && self.entries.len() > 1 {
                let Some((&oldest_key, _)) = self.entries.iter().min_by_key(|(_, e)| e.last_used) else { break };
                if let Some(old) = self.entries.remove(&oldest_key) {
                    self.total_bytes = self.total_bytes.saturating_sub(old.bytes);
                }
            }
        }
    }

    struct DecodeJob {
        key: TileKey,
        stream: Weak<StreamedAudio>,
        ctx: egui::Context,
    }

    struct WorkerState {
        queue: Vec<DecodeJob>,
        pending: HashSet<TileKey>,
        failed: HashSet<TileKey>,
    }

    struct HdPool {
        cache: Mutex<LruCache>,
        work: Mutex<WorkerState>,
        wake: Condvar,
    }

    fn pool() -> &'static HdPool {
        static POOL: OnceLock<HdPool> = OnceLock::new();
        POOL.get_or_init(|| {
            let _ = std::thread::Builder::new().name("soundcraft-wave-hd".into()).spawn(worker_loop);
            HdPool {
                cache: Mutex::new(LruCache::new(MAX_CACHE_BYTES)),
                work: Mutex::new(WorkerState { queue: Vec::new(), pending: HashSet::new(), failed: HashSet::new() }),
                wake: Condvar::new(),
            }
        })
    }

    fn worker_loop() {
        let p = pool();
        loop {
            let job = {
                let mut w = p.work.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                while w.queue.is_empty() {
                    w = p.wake.wait(w).unwrap_or_else(std::sync::PoisonError::into_inner);
                }
                // LIFO: decode the most recently requested viewport tiles first during fast scrolling.
                w.queue.pop()
            };
            let Some(job) = job else { continue };
            let decoded = job.stream.upgrade().and_then(|st| {
                let start = job.key.tile.saturating_mul(TILE_FRAMES_U64);
                let len = TILE_FRAMES_U64.min(st.frames().saturating_sub(start)) as usize;
                if len == 0 {
                    return None;
                }
                match st.decode_span(start, len) {
                    Ok(ch) => Some((st, Arc::new(Tile::from_channels(ch)))),
                    Err(_) => None,
                }
            });
            match decoded {
                Some((st, tile)) => {
                    let mut c = p.cache.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                    c.insert(job.key, Arc::downgrade(&st), tile);
                    drop(c);
                    let mut w = p.work.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                    w.pending.remove(&job.key);
                    drop(w);
                    job.ctx.request_repaint();
                }
                None => {
                    let mut w = p.work.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                    w.pending.remove(&job.key);
                    if job.stream.strong_count() > 0 {
                        if w.failed.len() > 256 {
                            w.failed.clear();
                        }
                        w.failed.insert(job.key);
                    }
                }
            }
        }
    }

    fn fetch_tiles(st: &Arc<StreamedAudio>, ctx: &egui::Context, first_tile: u64, last_tile: u64) -> Vec<Option<Arc<Tile>>> {
        let p = pool();
        let count = (last_tile.saturating_sub(first_tile) + 1) as usize;
        let mut out = Vec::with_capacity(count);
        let mut missing = Vec::new();
        {
            let mut c = p.cache.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            for idx in first_tile..=last_tile {
                let key = TileKey::new(st, idx);
                if let Some(tile) = c.get(key, st) {
                    out.push(Some(tile));
                } else {
                    out.push(None);
                    missing.push(key);
                }
            }
        }
        if !missing.is_empty() {
            let mut w = p.work.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            let mut added = false;
            for key in missing {
                if w.pending.contains(&key) || w.failed.contains(&key) {
                    continue;
                }
                if w.queue.len() >= MAX_QUEUE {
                    let dropped = w.queue.remove(0);
                    w.pending.remove(&dropped.key);
                }
                w.pending.insert(key);
                w.queue.push(DecodeJob { key, stream: Arc::downgrade(st), ctx: ctx.clone() });
                added = true;
            }
            if added {
                p.wake.notify_one();
            }
        }
        out
    }

    pub(super) struct TileWindow<'a> {
        pub(super) first_tile: u64,
        pub(super) frames: u64,
        pub(super) tiles: &'a [Option<Arc<Tile>>],
    }

    impl TileWindow<'_> {
        pub(super) fn sample_at(&self, ch: usize, frame: u64) -> Option<f32> {
            if frame >= self.frames {
                return None;
            }
            let tile_idx = frame / TILE_FRAMES_U64;
            let off = (frame % TILE_FRAMES_U64) as usize;
            let slot = usize::try_from(tile_idx.checked_sub(self.first_tile)?).ok()?;
            let tile = self.tiles.get(slot)?.as_ref()?;
            tile.channels.get(ch)?.get(off).copied()
        }

        fn interp_at(&self, ch: usize, t: f64) -> Option<f32> {
            let i = t.floor().max(0.0) as u64;
            let a = self.sample_at(ch, i)?;
            let b = self.sample_at(ch, i.saturating_add(1)).unwrap_or(a);
            Some(a + (b - a) * (t - i as f64) as f32)
        }

        /// Queries exact `(min, max)` or RMS `(-rms, rms)` over `[a, b]` (in source frames) from
        /// the cached HD tiles, returning `None` if a required tile is still decoding.
        pub(super) fn query_span(&self, ch: usize, a: f64, b: f64, show_power: bool) -> Option<(f32, f32)> {
            let last_frame = self.frames.checked_sub(1)?;
            let a = a.max(0.0).min(last_frame as f64);
            let b = b.max(a).min(last_frame as f64);
            if show_power {
                let s = a.floor() as u64;
                let e = (b.ceil() as u64).saturating_add(1).min(self.frames);
                return self.query_rms(ch, s, e).map(|r| (-r, r));
            }
            let va = self.interp_at(ch, a)?;
            let vb = self.interp_at(ch, b)?;
            let mut lo = va.min(vb);
            let mut hi = va.max(vb);
            let s = a.ceil() as u64;
            let e = (b.floor() as u64).saturating_add(1).min(self.frames);
            if s < e {
                let (mlo, mhi) = self.query_minmax(ch, s, e)?;
                lo = lo.min(mlo);
                hi = hi.max(mhi);
            }
            Some((lo, hi))
        }

        fn query_minmax(&self, ch: usize, start: u64, end: u64) -> Option<(f32, f32)> {
            let t0 = start / TILE_FRAMES_U64;
            let t1 = end.saturating_sub(1) / TILE_FRAMES_U64;
            let mut lo = f32::INFINITY;
            let mut hi = f32::NEG_INFINITY;
            for ti in t0..=t1 {
                let slot = usize::try_from(ti.checked_sub(self.first_tile)?).ok()?;
                let tile = self.tiles.get(slot)?.as_ref()?;
                let samples = tile.channels.get(ch)?;
                let peaks = tile.peaks.get(ch)?;
                let base = ti * TILE_FRAMES_U64;
                let ls = start.saturating_sub(base) as usize;
                let le = end.saturating_sub(base).min(samples.len() as u64) as usize;
                if ls < le {
                    let (a, b) = peaks.minmax(samples, ls, le);
                    lo = lo.min(a);
                    hi = hi.max(b);
                }
            }
            (lo <= hi).then_some((lo, hi))
        }

        fn query_rms(&self, ch: usize, start: u64, end: u64) -> Option<f32> {
            let t0 = start / TILE_FRAMES_U64;
            let t1 = end.saturating_sub(1) / TILE_FRAMES_U64;
            let mut sum_sq = 0.0_f64;
            let mut count = 0_usize;
            for ti in t0..=t1 {
                let slot = usize::try_from(ti.checked_sub(self.first_tile)?).ok()?;
                let tile = self.tiles.get(slot)?.as_ref()?;
                let samples = tile.channels.get(ch)?;
                let base = ti * TILE_FRAMES_U64;
                let ls = start.saturating_sub(base) as usize;
                let le = end.saturating_sub(base).min(samples.len() as u64) as usize;
                if ls < le {
                    for &v in samples.get(ls..le).unwrap_or_default() {
                        if v.is_finite() {
                            sum_sq += f64::from(v) * f64::from(v);
                        }
                    }
                    count += le - ls;
                }
            }
            (count > 0).then(|| (sum_sq / count as f64).sqrt() as f32)
        }
    }

    fn overview_span(st: &StreamedAudio, ch: usize, a: f64, b: f64, show_power: bool) -> Option<(f32, f32)> {
        let len = soundcraft_mix::OVERVIEW_FRAMES as f64;
        let i = (a / len).floor().max(0.0) as usize;
        let j = (b / len).ceil().max(0.0) as usize;
        let (lo, hi) = if show_power {
            let power = st.power().get(ch)?;
            let rms = mean_power(power.get(i..j.min(power.len()))?, i, st.frames())?.sqrt();
            (-rms, rms)
        } else {
            let blocks = st.overview().get(ch)?;
            blocks.get(i..j.min(blocks.len()))?.iter().fold((f32::INFINITY, f32::NEG_INFINITY), |(lo, hi), b| (lo.min(b.0), hi.max(b.1)))
        };
        (lo <= hi).then_some((lo, hi))
    }

    fn paint_sample_line(
        painter: &egui::Painter,
        g: &Grid,
        win: &TileWindow<'_>,
        ch: usize,
        origin: f64,
        gain: &impl Fn(f64) -> f32,
        wave: Color32,
    ) -> bool {
        let first = (g.pos_at(g.vis.min.x) - origin).floor().max(0.0) as u64;
        let last = (g.pos_at(g.vis.max.x) - origin).ceil().max(0.0) as u64;
        let from = first.saturating_sub(1);
        let to = win.frames.min(last.saturating_add(2));
        if from >= to {
            return false;
        }
        let mut points = Vec::with_capacity((to - from) as usize);
        for i in from..to {
            let Some(v) = win.sample_at(ch, i) else { return false };
            let pos = origin + i as f64;
            points.push(pos2(g.x_at(pos), g.cy - level(v * gain(pos)) * g.half));
        }
        painter.add(Shape::line(points, Stroke::new(g.weight, wave)));
        true
    }

    /// Draws `st` at full per-pixel / sample-level resolution when zoomed finer than
    /// `OVERVIEW_FRAMES` samples per physical pixel. Returns `false` when zoomed out so upstream
    /// `overview()` runs with zero overhead.
    pub fn draw_streamed_hd(
        canvas: Canvas<'_>,
        clip: &Clip,
        st: &Arc<StreamedAudio>,
        channels: usize,
        body: Rect,
        wave: Color32,
    ) -> bool {
        let frames = st.frames();
        if frames == 0 || st.channels() == 0 {
            return false;
        }
        let Canvas { painter, s, tl } = canvas;
        let ppp = painter.pixels_per_point();
        let step = s.edit.zoom.samples_per_px.max(0.01) * f64::from(1.0 / ppp);
        if step >= soundcraft_mix::OVERVIEW_FRAMES as f64 {
            return false;
        }
        let vis = painter.clip_rect().intersect(body);
        if !vis.is_positive() {
            return true;
        }
        let origin = clip.start.saturating_sub(clip.source_offset()) as f64;
        let scroll = s.edit.zoom.scroll as f64;
        let spp = s.edit.zoom.samples_per_px.max(0.01);
        let src_start = (scroll + f64::from(vis.min.x - tl.min.x) * spp - origin).floor() - 2.0;
        let src_end = (scroll + f64::from(vis.max.x - tl.min.x) * spp - origin).ceil() + 2.0;
        if src_end <= 0.0 || src_start >= frames as f64 {
            return false;
        }
        let lo_frame = src_start.max(0.0) as u64;
        let hi_frame = (src_end.max(1.0) as u64).min(frames);
        let first_tile = lo_frame / TILE_FRAMES_U64;
        let last_tile = hi_frame.saturating_sub(1) / TILE_FRAMES_U64;
        if last_tile.saturating_sub(first_tile) + 1 > MAX_VISIBLE_TILES {
            return false;
        }

        let tiles = fetch_tiles(st, painter.ctx(), first_tile, last_tile);
        let win = TileWindow { first_tile, frames, tiles: &tiles };
        let (rectified, outlines) = (s.edit.flag("waveform.rectified"), s.edit.flag("waveform.outlines"));
        let show_power = s.edit.flag("waveform.power");
        let gain = |pos: f64| clip.gain_at((pos as Samples).saturating_sub(clip.start).min(clip.length).max(0)) * s.edit.zoom.waveform_zoom;
        let n_ch = channels.min(st.channels()).max(1);

        for (ch, band) in bands(body, n_ch).enumerate() {
            let Some(g) = Grid::new(painter, s, tl, band) else { continue };
            if g.step <= 1.0 && !rectified && !show_power && paint_sample_line(painter, &g, &win, ch, origin, &gain, wave) {
                continue;
            }
            let base = g.cy + g.half;
            let last_f = frames.saturating_sub(1) as f64;
            let ys: Vec<Option<(f32, f32)>> = (0..g.cols)
                .map(|c| {
                    let a = g.start() + c as f64 * g.step - origin;
                    let b = a + g.step + g.overlap();
                    if b < 0.0 || a > last_f {
                        return None;
                    }
                    let (lo, hi) = win.query_span(ch, a, b, show_power).or_else(|| overview_span(st, ch, a, b, show_power))?;
                    let k = gain((g.k0 + c as f64 + 0.5) * g.step);
                    Some(if rectified {
                        (base - level(lo.abs().max(hi.abs()) * k) * g.half * 2.0, base)
                    } else {
                        (g.cy - level(hi * k) * g.half, g.cy - level(lo * k) * g.half)
                    })
                })
                .collect();
            g.paint(painter, &ys, wave, outlines, rectified);
        }
        true
    }

    #[cfg(test)]
    #[allow(clippy::unwrap_used, clippy::expect_used)]
    mod tests {
        use super::*;

        #[test]
        fn custom_waveform_hd_resolves_sub_256_sample_cycles_unlike_coarse_overview() {
            // Build a 1024-sample mono signal: first 128 samples are strictly positive (+0.8),
            // next 128 samples are strictly negative (-0.8) inside the SAME 256-sample overview block!
            let mut ch = vec![0.0_f32; 1024];
            for v in ch.iter_mut().take(128) {
                *v = 0.8;
            }
            for v in ch.iter_mut().skip(128).take(128) {
                *v = -0.8;
            }
            let tile = Arc::new(Tile::from_channels(vec![ch]));
            let tiles = [Some(tile)];
            let win = TileWindow { first_tile: 0, frames: 1024, tiles: &tiles };

            // Fine query inside [10..20] resolves exact positive half-cycle (+0.8, +0.8), NOT [-0.8, +0.8]!
            let pos_half = win.query_span(0, 10.0, 20.0, false).unwrap();
            assert!((pos_half.0 - 0.8).abs() < 1e-5 && (pos_half.1 - 0.8).abs() < 1e-5, "got {pos_half:?}");

            // Fine query inside [150..160] resolves exact negative half-cycle (-0.8, -0.8)!
            let neg_half = win.query_span(0, 150.0, 160.0, false).unwrap();
            assert!((neg_half.0 + 0.8).abs() < 1e-5 && (neg_half.1 + 0.8).abs() < 1e-5, "got {neg_half:?}");

            // RMS mode over [10..20] equals 0.8:
            let rms = win.query_span(0, 10.0, 20.0, true).unwrap();
            assert!((rms.1 - 0.8).abs() < 1e-5 && (rms.0 + 0.8).abs() < 1e-5, "got {rms:?}");
        }

        #[test]
        fn custom_waveform_hd_merges_across_tile_boundary_cleanly() {
            let mut t0 = vec![0.1_f32; TILE_FRAMES];
            let mut t1 = vec![0.2_f32; 1024];
            t0[TILE_FRAMES - 1] = -0.75;
            t1[0] = 0.9;
            let tiles = [Some(Arc::new(Tile::from_channels(vec![t0]))), Some(Arc::new(Tile::from_channels(vec![t1])))];
            let win = TileWindow { first_tile: 0, frames: TILE_FRAMES_U64 + 1024, tiles: &tiles };

            let boundary = win.query_span(0, (TILE_FRAMES - 2) as f64, (TILE_FRAMES + 2) as f64, false).unwrap();
            assert!((boundary.0 + 0.75).abs() < 1e-5 && (boundary.1 - 0.9).abs() < 1e-5, "got {boundary:?}");
        }

        #[test]
        fn custom_waveform_hd_lru_cache_enforces_memory_budget_and_decodes_streamed_wav() {
            // Test bounded eviction + real StreamedAudio::decode_span against a temporary 48 kHz WAV.
            let mut cache = LruCache::new(80_000);
            let dir = std::env::temp_dir().join(format!("sc47-wave-hd-{}", std::process::id()));
            let _ = std::fs::create_dir_all(&dir);
            let wav = dir.join("test.wav");
            // 4096 samples with a crisp 1 kHz sine wave (period = 48 samples, well below 256-sample overview!)
            let samples: Vec<f32> = (0..4096).map(|i| (i as f32 * std::f32::consts::TAU / 48.0).sin() * 0.75).collect();
            let buf = craft_audio::AudioBuffer { sample_rate: 48_000, channels: vec![samples] };
            let opts = craft_audio::EncodeOptions::new(craft_audio::EncodeFormat::Wav).with_bit_depth(craft_audio::BitDepth::Int16);
            let wav_bytes = craft_audio::encode(&buf, &opts).unwrap();
            std::fs::write(&wav, wav_bytes).unwrap();
            let stub = soundcraft_mix::open_streamed(&wav, 48_000, 0).unwrap().unwrap();
            let st = soundcraft_mix::streamed(&stub).unwrap();

            // Verify real decode_span produces sub-256-sample exact cycle peaks:
            let decoded = st.decode_span(0, 4096).unwrap();
            let real_tile = Arc::new(Tile::from_channels(decoded));
            let win = TileWindow { first_tile: 0, frames: st.frames(), tiles: &[Some(real_tile)] };
            // Positive crest around sample 12 (+0.75), negative trough around sample 36 (-0.75):
            let crest = win.query_span(0, 10.0, 14.0, false).unwrap();
            let trough = win.query_span(0, 34.0, 38.0, false).unwrap();
            assert!(crest.0 > 0.65 && crest.1 > 0.74, "expected positive crest, got {crest:?}");
            assert!(trough.1 < -0.65 && trough.0 < -0.74, "expected negative trough, got {trough:?}");

            for i in 0..4u64 {
                let tile = Arc::new(Tile::from_channels(vec![vec![0.1_f32; 8192]]));
                cache.insert(TileKey::new(&st, i), Arc::downgrade(&st), tile);
            }
            assert!(cache.total_bytes <= 80_000, "bytes={} exceeded cap", cache.total_bytes);
            assert!(cache.entries.len() <= 2, "oldest tiles must be evicted");
            let _ = std::fs::remove_dir_all(&dir);
        }
    }
}
