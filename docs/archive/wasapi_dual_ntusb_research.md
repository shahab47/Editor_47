# Architecture Overview

We plan to use the Windows Core Audio stack (WASAPI) to capture two RØDE NT-USB microphones concurrently. Each NT-USB is a *class-compliant* USB audio device (“plug & play” on Windows). It draws power from USB (5 VDC) and may require a *powered USB hub* if the host port cannot supply enough current. In Windows, each mic appears as a separate “endpoint device” accessible via the MMDevice API. We will enumerate endpoints with `IMMDeviceEnumerator`, identify the two NT-USB devices (by device ID, friendly name, or hardware ID), and open a capture stream on each via WASAPI’s `IAudioClient`/`IAudioCaptureClient`. We should register for endpoint notifications (`RegisterEndpointNotificationCallback`) so that plug/unplug events can be handled (to restart or recover streams on disconnect). 

WASAPI offers two modes: **shared mode** (default, mixed by the audio engine) and **exclusive mode** (app controls endpoint directly). For professional audio recording we will use WASAPI exclusive mode if supported by the NT-USB drivers, as it minimizes latency and avoids system mixing (though NT-USB may support only shared mode). The Microsoft docs advise WASAPI when “you need direct control over buffer sizes, exclusive-mode device access, or the lowest latency”. In exclusive mode, we can choose the exact sample format (e.g. 48 kHz, 16-bit) that matches the hardware. In shared mode, the audio engine may resample or mix, which we want to avoid for recording fidelity.

Once the two `IAudioClient` streams are initialized, we will use event-driven capture callbacks or WaitableEvents to read buffers from each mic’s `IAudioCaptureClient`. Likely we will run each capture in its own thread. We must use **lock-free buffers** or synchronized queues to pass audio data to disk-writing threads, keeping the high-priority capture path real-time safe.

# Windows Audio APIs (WASAPI) 

WASAPI (Windows Audio Session API) is the native low-level interface for audio I/O on Windows. To capture from a USB mic:

- Use `IMMDeviceEnumerator` to list audio capture endpoints (`eRender`/`eCapture`). The NT-USB will appear by name (e.g. “RØDE NT-USB”) or by Device ID (GUID). Each identical mic will have a unique endpoint ID (often including a USB serial or port path). In code, call `EnumAudioEndpoints(eCapture, DEVICE_STATE_ACTIVE, &collection)` then loop through `collection` and use `GetId`, `GetState`, or property store (e.g. `PKEY_Device_FriendlyName`) to identify each NT-USB.
- For each endpoint, call `IMMDevice::Activate(IID_IAudioClient)` to get `IAudioClient`. Initialize it with `IAudioClient::Initialize`. In exclusive mode, use `AUDCLNT_SHAREMODE_EXCLUSIVE`; in shared mode, `AUDCLNT_SHAREMODE_SHARED`. Specify the desired format (e.g. 48000 Hz, 16-bit, 1-channel or 2-channel) and buffer duration (e.g. 10 ms).
- Obtain `IAudioCaptureClient` via `IAudioClient::GetService(IID_IAudioCaptureClient)`. Then start the stream with `IAudioClient::Start()`. From that point, calls to `IAudioCaptureClient::GetBuffer` will retrieve audio data frames.
- The COM interfaces require careful reference counting. We must `AddRef`/`Release` properly, and unregister notifications via `IMMDeviceEnumerator::UnregisterEndpointNotificationCallback` when shutting down.

**Device Hotplug:** Windows can notify us of device changes. We should implement `IMMNotificationClient` and register it with `IMMDeviceEnumerator::RegisterEndpointNotificationCallback`. This lets our app detect if a mic is unplugged or a new mic appears. If a stream’s device is removed, most WASAPI calls will return `AUDCLNT_E_DEVICE_INVALIDATED`. We can catch this error and attempt to restart the stream (or at least stop cleanly and alert the user). The documentation notes that “Frequently, the application can recover from [an invalid-device] error” by reinitializing the endpoint.

# RØDE NT-USB Specifics

The NT-USB is a cardioid condenser USB microphone with built-in 16-bit/48 kHz ADC. (It converts audio at 16-bit/48k samples and feeds it over USB.) As a **USB Audio Class** device, Windows uses the generic USB audio driver; no special RØDE drivers are needed. The manual explicitly calls it “Plug & Play” on Windows and Mac.

Important NT-USB details to account for:

- **Clock and Drift:** Each USB mic has its own clock. In general “their clock rates are completely independent”. Even if both are nominally 48 kHz, slight oscillator differences (PPM-level errors) mean recorded samples will drift over time. (One expert notes that if you record long enough, the streams will slowly go out of sync.) We must handle this: see “Synchronization” below.

- **Bus and Power:** Each mic draws power from USB 5 V. If both mics are on one USB root hub, ensure the combined current (typically <500 mA each) is within limits; if not, use a **powered USB hub** as RØDE recommends. Bandwidth-wise, a USB2 port can handle two channels of 48 k×16-bit easily, but on USB1 it would be impossible (so require USB2 or higher). 

- **Device Channel:** The NT-USB is a mono microphone. The Windows driver may expose it as a 1-channel capture device (some USB mics actually appear as stereo, with the mic on one channel and the other silent). We will inspect the captured channel count; our app can record all reported channels (likely just one) and map them per-track.

- **Gain and Monitoring:** NT-USB has fixed internal gain. There is no gain knob on the mic body (the manual says “set to an ideal internal gain setting, without need for physical level adjustments”), so the app cannot change hardware gain. We must rely on Windows/volume controls or post-capture normalization if needed. The mic has a headphone output for zero-latency monitoring; our software should either mute its own monitoring or allow routing mic output to speakers if requested (with inevitable latency). We will provide VU meters per-channel and possibly warning indicators if clipping is detected (samples near ±full-scale).

# Rust Libraries and Crates

For implementation, we can choose between high-level crates or direct WinAPI calls:

- **cpal**: A popular cross-platform audio I/O crate in Rust. On Windows it uses WASAPI by default. It can enumerate devices, build input streams, and deliver audio callbacks. CPAL abstracts away many COM details, but its support for advanced WASAPI features (like exclusive mode or `IAudioClock2`) is uncertain. It might be used for rapid prototyping of capture, but we should verify if it supports two independent input streams simultaneously. 

- **windows-rs**: The official Windows crate (bindings to Win32 APIs). Using windows-rs, we can call WASAPI directly (IMMDeviceEnumerator, IAudioClient, etc.). This gives full control (exclusive mode, clocks, notification callbacks) at the cost of more boilerplate. For reliability, using windows-rs for the core capture loop might be best.  

- **Audio Processing Crates**:
  - *dasp*: for audio data manipulation (though not strictly needed here).
  - *rubato*: a high-quality resampling library, useful if we need to adjust sample rates at runtime. If drift is significant, we can apply a slight resample (e.g. using sinc interpolation) to one channel to keep it in sync.
  - *hound* or *hound-lite* or *wav*: for writing WAV files. Hound is mature and can write WAV headers and PCM data. We must ensure files are finalized properly (update RIFF lengths). For crash resilience, consider writing to a temporary file and moving it on completion; or write in small chunks and flush often. 

- **General-purpose Crates**:
  - *crossbeam* or *ringbuf*: lock-free queues for passing audio buffers between threads.
  - *log* or *tracing*: for diagnostic logging.
  - *serde*/*ron*/config: for saving user settings (device selection, sample rate, etc).
  - *clap*/*argh*: if a CLI or console mode is provided (though likely a GUI).
  - *dirs* or *directories*: for config/log file paths.

We should verify the maturity of these crates (CPAL is widely used, hound is stable, rubato is newer but published). Check crate docs/sources for WASAPI support, and look at their issue trackers for any known bugs in multi-device capture.

# Synchronization and Clock Drift

A key challenge is **synchronizing** the two independent USB streams. Since each mic may have its own clock, we expect small drift over time. Windows provides timing facilities to help:

- **IAudioClock2**: For each capture stream, we can query `IAudioClock2::GetDevicePosition(&DevicePosition, &QPCPosition)`. This returns the current sample-frame index captured (DevicePosition) and the corresponding timestamp (QPC) when it was read. By calling this periodically for each stream, we know exactly how many frames each mic has produced and the wall-clock time. This allows computing drift: e.g. after 10 minutes, one stream might have 28800000 frames and another 28800500. 

- **Aligning Streams**: We can define one mic as the “reference clock” and gradually adjust the other. For example, if we detect that mic B is running 0.1% faster, we could occasionally drop a few samples or apply a small downsampling factor so that B’s stream stays in sync with A’s timeline. Using *rubato* or a simple resampler, we can make sub-sample-rate adjustments seamlessly. Alternatively, we could buffer one stream slightly and delay it to match the other, but that only works if drift is slow and buffering latency can be tolerated. 

- **Timestamp Tags**: As we capture each buffer, tag it with the estimated recording time (via QPC). This helps realigning if we later merge or align the tracks. We can also use timestamped buffers to detect underruns/overruns: if the next buffer’s timestamp jumps unexpectedly, we know there was a hiccup.

- **Exclusive Mode Clocks**: In exclusive mode, the hardware clock is used directly, so `IAudioClock2` is critical. In shared mode, Windows re-clocks things to the audio engine’s mix rate; still, `GetDevicePosition` can be used (though the docs say it only works for shared mode streams – but likely exclusive mode is more accurate).

- **Resampling Strategy**: Choose a high-quality resampler (rubato’s synchronous IIR or sinc) to adjust one track as needed. For minor drift, a linear or Hermite resampler might suffice and is faster. We should unit-test the resampler by giving it synthetic slight-rate differences and verifying output stays aligned. 

- **Verification**: As part of testing, we will record a pure tone (e.g. 1 kHz sine) played in the room, capture with both mics, and check that the two WAV files remain in phase over time. Any phase change indicates drift that our algorithm must correct. We can also use loopback tests: feed a known WAV through the OS and capture via a virtual loopback to have a synthetic “second mic” with the same or slightly different sample rate.

# Pitfalls and Mitigations

- **Driver/Device Resets**: If Windows updates or power-saving resets the audio driver (especially after sleep), the streams may drop. We should handle `AUDCLNT_E_DEVICE_INVALIDATED` by stopping and recreating the IAudioClient. On reconnect, re-enumerate devices and match by hardware ID. 

- **USB Disconnections**: Physically unplugging a mic in mid-record will cause errors. We should catch these and either pause recording or fail gracefully (closing WAV headers properly). Prompt the user to replug to resume.

- **Buffer Underflow/Overflow**: If the CPU or disk I/O cannot keep up, buffers may underrun. We should allocate a reasonable buffer size (e.g. several hundred ms of audio, but not too large to hurt latency). Monitor for buffer events (some APIs can signal when capture skips). Logging any overruns is useful for tuning.

- **Thread Safety**: We will have at least three threads: one per capture stream and one for file writing (or writing per channel). Use thread-safe queues. Avoid blocking calls in the capture threads. Keep COM apartments correct (WASAPI COM calls usually need MTA thread, so initialize COM accordingly).

- **Latency**: Although recording, we want low capture latency to give the user responsive VU meters or monitoring. But absolute latency isn’t critical. If we use exclusive mode with a small buffer (10–20 ms), that should be fine. However, lower buffer = higher CPU wake-ups. We can tune via `IAudioClient::Initialize`.

- **USB Bandwidth**: On USB 2.0, two mics (each 48k * 16-bit * 1 channel) use ~1536 kbps each, well within a 480 Mbps bus. Only an issue if other bandwidth-heavy devices share the bus. We should recommend plugging the mics into separate USB controllers (if available) to isolate them. On USB3 ports (still backward compatible), bandwidth is ample.

- **Selective Suspend**: Windows may put USB ports to sleep if idle. We should disable selective suspend for the mics or advise the user to disable the USB selective suspend setting in power options to prevent dropouts during recording.

# WAV Output and File Safety

Each mic’s audio will be written to its own WAV file (mono). We will use 48 kHz sample rate and 24-bit (if device and APIs support it, otherwise 16-bit as per the NT-USB spec). The WAV header will be written at start, with sizes set to zero or max, then updated on completion. 

**Streaming to Disk:** Write in streaming mode (appending frames as we go). Use the **Hound** crate or similar, which can stream PCM data. To ensure safety:

- Flush output periodically (e.g. every few seconds or on each buffer) to minimize data loss if the program crashes. 
- If the app is stopped abruptly, finalize the WAV header (Hound does this on `Drop`). But in a crash, we may need a recovery mode that re-writes the header lengths by examining file size.
- Keep the recording session in memory (track total frames) so header can be finalized correctly. Alternatively, write the header after all data (but that means using a temporary raw file).

**File Structure:** We might also offer a “project” file that logs start times and any events (useful for debugging sync issues). But for basic recording, separate WAVs named with timestamps (and/or device ID) suffice.

# User Interface and Packaging

The app will be a Windows desktop program (Rust does not natively support WinForms/WPF, so we might use a GUI framework such as Tauri, Azul, or even build a Win32 GUI via `windows-rs`). The UI should allow:

- Selecting the two USB mic devices from a list of detected capture devices.
- Starting/stopping recording with one button (simultaneously starts both streams).
- Displaying live VU meters (one per mic) and recording time.
- Controls to mute/unmute or (software) adjust gain per mic.
- Indication of sync/delay (optional, maybe show any accumulated sample offset).
- Options for output directory, file naming, and recording format (44.1/48/96 kHz or bit-depth), though NT-USB max is 48k/16-bit, we could support sample rate conversion if user wants 44.1 or 24-bit.
- Logging window or log file path setting (for diagnostics).

**Packaging:** We can compile the Rust code into a single `.exe` (or an installer). Use a signing certificate to code-sign the executable (so Windows won’t warn on first run). Since we rely only on WASAPI, no special drivers are needed, but it’s good to note in documentation that Windows may request microphone permission on first use (on Windows 10+, users may need to enable mic access in Settings).

**Privacy/Diagnostics:** The app records *only* what the microphones capture; it should **not** send any data over the network. If we implement any update checker or analytics, it must be disclosed (and possibly disabled by default). For diagnostics, we should log errors to a file (in local `AppData`) and allow the user to view or email a crash report. No personal information is needed.

# Failure Modes and Mitigations

Below are key pitfalls and how we will address them:

- **Clock Drift:** As noted, two USB mic clocks drift. We mitigate this by timestamping (IAudioClock2) and resampling. We will implement an adaptive resampler to keep the tracks aligned (with tolerance, e.g. <1 ms drift). 

- **Device Reset/Disconnect:** If a mic is unplugged or the USB port resets, the IAudioClient will become invalid. We’ll catch `AUDCLNT_E_DEVICE_INVALIDATED` (or equivalent) in our capture loop, stop that stream, alert the user (e.g. red flashing icon), and attempt to re-enumerate/re-open if reconnected. Windows does not auto-reconnect WASAPI streams, so our code must gracefully shut down the failed stream and create a new one after re-enumeration.

- **Buffer Underrun:** If CPU is overloaded, the capture callback might not be serviced in time. We can mitigate by choosing a reasonable buffer size, setting thread priority to realtime (within safe limits), and minimizing work in the capture threads. We will log any underrun events (IAudioClient provides buffer events or we can detect `GetBuffer` timeouts). 

- **Disk I/O Bottleneck:** Writing uncompressed audio at 48 kHz * 2bytes * ~10ms buffer * 2 mics ≈ ~3.07 MB/min per mic, which is trivial for modern disks (0.03 MB/s). However, if writing to a slow USB drive, buffer the data and warn the user. We should check available disk space before starting, and handle write errors by stopping recording cleanly.

- **Thread Safety:** The WASAPI client may callback on one thread and we write to files on another. We will use proper synchronization (likely a lock-free queue or channel) to move audio blocks to the writer. Avoid mutexes inside the audio callbacks. Prefer moving whole buffers to writer thread via a channel (e.g. crossbeam-channel).

- **Application Crash:** If the app crashes (e.g. unhandled exception), the WAV files may have bad headers. We should handle termination signals (e.g. Ctrl+C or window close) to attempt a clean shutdown (stop streams, finalize files). For abrupt termination, we could offer a recovery mode on next launch: scan output dir for *.wav.temp or incomplete files and attempt to fix them (using file size to rewrite headers).

- **Privacy/Permissions:** On Windows 10/11, microphone access is gated by OS permission. Our app will likely trigger a “Allow microphone access” prompt at first run. We should document this. We will only record what the mics capture, with no hidden processing or network.

# Implementation Roadmap

1. **Research & Prototyping:** Begin by writing a small test using Windows WASAPI (via windows-rs) to open one NT-USB and record a few seconds, then two streams simultaneously. Confirm that both streams deliver audio and how they appear (mono/stereo, sample rate).

2. **Single Mic Capture (Rust):** Using CPAL or windows-rs, implement a capture pipeline for one mic. Ensure stable 48 kHz capture, write to WAV with Hound, update header correctly. Unit-test by comparing recorded data to a known signal (e.g., loopback).

3. **Dual Capture Setup:** Extend to two devices: enumerate, select two, start two streams in parallel threads. Synchronize start times as best as possible (call `Start()` on both back-to-back). Write each to its own WAV. Verify that files contain data.

4. **Clocks and Timestamps:** Integrate `IAudioClock2` calls. Begin logging DevicePosition and QPC periodically for each stream to inspect drift. Develop a simple algorithm to compare sample counts. Initially, do a naive alignment (just record, then see drift offline).

5. **Resampling & Sync:** Implement a test of resampling: after detection of drift, apply a resampler to one stream (e.g. insert/delete a sample every N frames, or use rubato to adjust rate by PPM). Verify that the two tracks stay aligned over long recordings. Automate this in code.

6. **Error Handling:** Add handling of `AUDCLNT_E_DEVICE_INVALIDATED`. Simulate by unplugging a USB mic while recording, see that our code catches the HRESULT and responds. Similarly handle disk-write errors (e.g. no space). Ensure capture threads can be stopped.

7. **UI Development:** Build a simple GUI (maybe a single window with start/stop and meters). For Rust, libraries like Tauri or egui + eframe could be used, or a C# front-end calling our Rust core library via FFI (if needed). The UI should present device lists, which can be refreshed via the MMDevice API (list of current endpoints). Provide feedback on state (recording / error / complete).

8. **Testing Suite:** Write automated tests for:
   - Device enumeration (mock if needed).
   - WAV file writing (compare known PCM to WAV bytes).
   - Resampler (feed in synthetic tone at slightly different rates, check output length).
   - Thread safety (maybe run capturing for 10 minutes in a test; not fully automated but run manually).
   - Create integration tests using a USB audio loopback tool, or a virtual microphone driver if possible.

9. **Packaging:** Use Cargo to build a release. Bundle needed VC++ redistributables if any. Create an installer or portable package. Code-sign the executable. Provide a help/about dialog.

10. **Documentation:** Prepare usage instructions. Document known limitations (e.g. “drift correction works within X PPM”, “requires Windows 10+”, etc.). 

# Test Plan

A rigorous test regime will ensure the app’s reliability:

- **Unit Tests:**
  - Test WAV writer: create known sample buffers and verify the resulting WAV file is playable and correct (e.g. use an audio analysis library to check sample values).
  - Test resampler: using chirps or known signals, verify that adjusting sample rate as expected yields minimal distortion.

- **Integration Tests:**
  - **Loopback Test:** If possible, use a virtual audio cable or loopback interface to feed a known audio file into the system and capture it with each “mic” to simulate two channels. Check that the two output tracks match the input.
  - **Audio Sync Test:** Play a reference signal (e.g. a metronome click track) through a speaker, record with both mics, then compute cross-correlation to measure any lag. Do this for short (5 min) and long (1 hour) sessions, verifying drift stays within tolerance (e.g. <10 ms per hour).
  - **Volume/Clipping Test:** Feed a range of amplitudes to ensure the app detects clipping and meters behave correctly. Confirm WAV peaks at 0 dBFS when appropriate.
  - **Hotplug Test:** Start recording, then unplug one mic after 30 seconds and replug after 30s. Observe how the app handles it: it should catch the error, stop recording that stream, and optionally resume (or at least not crash). If using a hardware hub, test that scenario too.
  - **Power Loss Simulation:** Unplug the USB hub (if used) or disable port to simulate power glitch. Ensure recovery or failure is handled gracefully.

- **Stress/Long-Duration Tests:**
  - **24-hour Recording:** Run the app continuously for 12–24 hours in a stable environment (e.g. record silence or a looped tone). After, measure drift and check for any buffer overruns or memory leaks. The total drift should be within spec (we aim for sub-second drift over hours).
  - **Resource Monitoring:** During long runs, use a profiler or task manager to check that CPU stays reasonable (<10%) and memory doesn’t leak.

- **Loopback/Acoustic Tests:**
  - For absolute verification, place both mics very close to each other pointing at a speaker, play a constant tone (or impulse), record for an extended period, then analyze the two files. They should remain in phase (no one channel gradually slipping relative to the other). This validates our sync algorithm. 

- **Acceptance Criteria:**
  - **Channel Separation:** Each mic records only its own channel (no crosstalk in software).
  - **Sync Accuracy:** After 10 minutes, the difference between the two channel’s start-of-recordings remains <5 ms (or similarly strict criterion). If drift occurs, our correction should keep it under, say, 1 ms over 1 hour.
  - **Stability:** Running 4 hours continuously should produce error-free WAV files (no underruns or file I/O errors).
  - **Recovery:** If a mic is reconnected mid-record, the app can create a new file or resume logically (up to spec).
  - **User Interface:** No UI freezes during recording; meters update smoothly.

All these tests should be repeatable. For logging, we will timestamp all major events (start/stop, errors, drift adjustments) to a log file, so testing can examine the logs for anomalies. Test cases will be documented so that QA or other developers can reproduce issues.

# Conclusion

By leveraging WASAPI on Windows and robust Rust crates (e.g. `windows-rs`, `hound`, `rubato`), we can build a stable dual-microphone recording app. Key challenges are multi-device synchronization and USB-specific issues. The plan above addresses each pitfall with mitigations and cites authoritative sources (Microsoft and RØDE docs) to justify choices. A thorough test suite – from unit tests to 24-hour stress tests – will validate the approach. In sum, the architecture uses two parallel exclusive-mode WASAPI streams, timestamped and drift-adjusted in software, writing to separate WAV tracks. With careful error-handling (device invalidation, USB power), this should meet professional podcast/interview recording needs on Windows.

**Sources:** Official Windows WASAPI documentation and the RØDE NT-USB manual provide guidance on APIs, errors, and device characteristics. Industry Q&A forums highlight clock drift as a key issue, reinforcing the need for timestamp syncing and resampling. All cited material is from authoritative docs and experienced practitioners.