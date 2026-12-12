import React from "react";
import {
  AbsoluteFill,
  Audio,
  Composition,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import sepanjConfigRaw from "../runtime/sepanj_config.json";
import visualizerRawData from "../runtime/visualizer_data.json";

export interface BoxRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface SepanjConfig {
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  cycleSeconds: number;
  bannerHoldSeconds: number;
  hasAudio: boolean;
  hasAssets: boolean;
  audioFile: string;
  dashedStrokeFile: string;
  episodeLabel: string;
  circle: { left: number; top: number; size: number };
  redLogo: BoxRect;
  topLeftBadge: BoxRect;
  upperBanner: BoxRect;
  lowerBanner: BoxRect;
  sepanjBadge: BoxRect;
  visualizer: BoxRect;
}

const config = sepanjConfigRaw as SepanjConfig;
const visualizerData = visualizerRawData as number[][];

const ENTER_DURATION = 40;
const EXIT_DURATION = 35;

export const SepanjVideoComposition: React.FC = () => {
  return (
    <Composition
      id="PodcastEpisode"
      component={SepanjPodcastVideo}
      durationInFrames={config.durationInFrames}
      fps={config.fps}
      width={config.width}
      height={config.height}
    />
  );
};

export const SepanjPodcastVideo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();

  const totalPodcastSeconds = Math.floor(durationInFrames / fps);
  const cycleFrames = (config.cycleSeconds || 300) * fps;
  const holdDuration = (config.bannerHoldSeconds || 30) * fps;
  const exitStart = ENTER_DURATION + holdDuration;

  // --- 1. Continuous Rotation for the Yellow Dashed Stroke ONLY ---
  // Rotate smoothly: 12 degrees per second -> 360 degrees every 30 seconds
  const rotationDeg = (frame / fps) * 12;

  // --- 2. In / Out Motion Timing Calculation for Text Banners (Every 5 minutes) ---
  const cycleFrame = frame % cycleFrames;

  const inProgress = spring({
    frame: cycleFrame,
    fps,
    config: { damping: 14, stiffness: 90, mass: 0.9 },
  });

  const outProgress = interpolate(
    cycleFrame,
    [exitStart, exitStart + EXIT_DURATION],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );

  const inProgressStagger = spring({
    frame: Math.max(0, cycleFrame - 6),
    fps,
    config: { damping: 14, stiffness: 90, mass: 0.9 },
  });

  const outProgressStagger = interpolate(
    cycleFrame,
    [exitStart + 5, exitStart + EXIT_DURATION + 5],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );

  const isBannerVisible = cycleFrame <= exitStart + EXIT_DURATION + 10;

  const topLeftX =
    interpolate(inProgress, [0, 1], [-750, 0]) - outProgress * 750;
  const topLeftOpacity = interpolate(outProgress, [0, 1], [1, 0]);

  const cyanX =
    interpolate(inProgress, [0, 1], [1200, 0]) + outProgress * 1200;
  const cyanOpacity = interpolate(outProgress, [0, 0.9], [1, 0]);

  const blueX =
    interpolate(inProgressStagger, [0, 1], [1200, 0]) +
    outProgressStagger * 1200;
  const blueOpacity = interpolate(outProgressStagger, [0, 0.9], [1, 0]);

  const sepanjScale =
    interpolate(inProgressStagger, [0, 1], [0.8, 1]) *
    (1 - outProgressStagger * 0.2);
  const sepanjOpacity =
    interpolate(inProgressStagger, [0, 1], [0, 1]) * (1 - outProgressStagger);

  // --- 3. Progress & Time Calculation (HH:MM:SS) ---
  const progressRatio = Math.min(1, frame / durationInFrames);
  const currentSeconds = Math.floor(frame / fps);

  const formatTime = (sec: number) => {
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    return `${h.toString().padStart(2, "0")}:${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
  };

  // --- 4. Audio Visualizer Spectrum for Current Frame ---
  const visIndex =
    visualizerData.length > 0
      ? Math.min(frame, visualizerData.length - 1)
      : 0;
  const rawFrequencies =
    visualizerData[visIndex] || new Array(20).fill(12);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0d1117",
        overflow: "hidden",
        fontFamily: "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif",
      }}
    >
      {/* Audio Track */}
      {config.hasAudio && <Audio src={staticFile(config.audioFile)} />}

      {/* 1. Base Clean Background Image (Stationary people + studio, no dashed stroke, banners hidden) */}
      {config.hasAssets ? (
        <Img
          src={staticFile("bg_clean.png")}
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            width,
            height,
          }}
        />
      ) : (
        <AbsoluteFill
          style={{
            justifyContent: "center",
            alignItems: "center",
            background: "radial-gradient(circle, #182334 0%, #0a0f1a 100%)",
            color: "#e2e8f0",
            fontSize: 34,
          }}
        >
          Editor_47 / sepanj/video — Run prepare_sepanj.py --dir &lt;episode_dir&gt;
        </AbsoluteFill>
      )}

      {/* 2. Rotating Yellow Dashed Stroke ONLY (people remain 100% stationary!) */}
      <div
        style={{
          position: "absolute",
          left: config.circle.left,
          top: config.circle.top,
          width: config.circle.size,
          height: config.circle.size,
          transform: `rotate(${rotationDeg}deg)`,
          transformOrigin: "center center",
          pointerEvents: "none",
        }}
      >
        <Img
          src={staticFile(config.dashedStrokeFile || "dashed_stroke_only.png")}
          style={{ width: "100%", height: "100%" }}
        />
      </div>

      {/* 3. Red Circle Logo placed ON TOP of the dashed stroke (dashed lines pass UNDER it) */}
      {config.hasAssets && (
        <Img
          src={staticFile("red_circle_logo.png")}
          style={{
            position: "absolute",
            left: config.redLogo.left,
            top: config.redLogo.top,
            width: config.redLogo.width,
            height: config.redLogo.height,
            pointerEvents: "none",
            zIndex: 10,
          }}
        />
      )}

      {/* 4. Top-Left Badge (Animated In / Out every 5 mins) */}
      {config.hasAssets && isBannerVisible && (
        <div
          style={{
            position: "absolute",
            left: config.topLeftBadge.left,
            top: config.topLeftBadge.top,
            width: config.topLeftBadge.width,
            height: config.topLeftBadge.height,
            transform: `translateX(${topLeftX}px)`,
            opacity: topLeftOpacity,
            pointerEvents: "none",
            zIndex: 20,
          }}
        >
          <Img
            src={staticFile("top_left_badge.png")}
            style={{ width: "100%", height: "100%" }}
          />
        </div>
      )}

      {/* 5. Bottom-Right Upper Banner (Animated In / Out every 5 mins) */}
      {config.hasAssets && isBannerVisible && (
        <div
          style={{
            position: "absolute",
            left: config.upperBanner.left,
            top: config.upperBanner.top,
            width: config.upperBanner.width,
            height: config.upperBanner.height,
            transform: `translateX(${cyanX}px)`,
            opacity: cyanOpacity,
            pointerEvents: "none",
            zIndex: 20,
          }}
        >
          <Img
            src={staticFile("cyan_banner.png")}
            style={{ width: "100%", height: "100%" }}
          />
        </div>
      )}

      {/* 6. Bottom-Right Lower Banner (Animated In / Out every 5 mins) */}
      {config.hasAssets && isBannerVisible && (
        <div
          style={{
            position: "absolute",
            left: config.lowerBanner.left,
            top: config.lowerBanner.top,
            width: config.lowerBanner.width,
            height: config.lowerBanner.height,
            transform: `translateX(${blueX}px)`,
            opacity: blueOpacity,
            pointerEvents: "none",
            zIndex: 20,
          }}
        >
          <Img
            src={staticFile("blue_banner.png")}
            style={{ width: "100%", height: "100%" }}
          />
        </div>
      )}

      {/* 7. Bottom-Right Sepanj Episode Badge (Animated In / Out every 5 mins) */}
      {config.hasAssets && isBannerVisible && (
        <div
          style={{
            position: "absolute",
            left: config.sepanjBadge.left,
            top: config.sepanjBadge.top,
            width: config.sepanjBadge.width,
            height: config.sepanjBadge.height,
            transform: `scale(${sepanjScale})`,
            opacity: sepanjOpacity,
            transformOrigin: "center center",
            pointerEvents: "none",
            zIndex: 20,
          }}
        >
          <Img
            src={staticFile("sepanj_badge.png")}
            style={{ width: "100%", height: "100%" }}
          />
        </div>
      )}

      {/* 8. 20-Band Audio Visualizer on the Studio Table */}
      <div
        style={{
          position: "absolute",
          left: config.visualizer.left,
          top: config.visualizer.top,
          width: config.visualizer.width,
          height: config.visualizer.height,
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "space-between",
          padding: "16px 18px",
          background:
            "linear-gradient(135deg, rgba(10, 15, 26, 0.88) 0%, rgba(18, 28, 48, 0.80) 100%)",
          borderRadius: 22,
          border: "1.5px solid rgba(255, 255, 255, 0.20)",
          backdropFilter: "blur(14px)",
          boxShadow:
            "0 14px 32px rgba(0, 0, 0, 0.50), inset 0 1px 0 rgba(255, 255, 255, 0.25)",
          zIndex: 25,
        }}
      >
        {rawFrequencies.map((byteVal, i) => {
          const amplitude = byteVal / 255.0;
          const barHeight = Math.max(10, Math.pow(amplitude, 0.72) * 95);
          const isHigh = i > 14;
          const isMid = i > 7 && i <= 14;
          const barColor = isHigh
            ? "linear-gradient(180deg, #D1E39B 0%, #a3e635 100%)"
            : isMid
              ? "linear-gradient(180deg, #38bdf8 0%, #0284c7 100%)"
              : "linear-gradient(180deg, #60a5fa 0%, #2563eb 100%)";

          return (
            <div
              key={i}
              style={{
                width: 13,
                height: `${barHeight}%`,
                background: barColor,
                borderRadius: 7,
                boxShadow:
                  amplitude > 0.35
                    ? "0 0 10px rgba(56, 189, 248, 0.65)"
                    : "none",
              }}
            />
          );
        })}
      </div>

      {/* 9. 3x Top-Left Time & Duration Badge (HH:MM:SS / HH:MM:SS) */}
      <div
        style={{
          position: "absolute",
          left: 36,
          top: 24,
          display: "flex",
          alignItems: "center",
          gap: 16,
          padding: "10px 24px",
          background: "rgba(10, 15, 26, 0.92)",
          borderRadius: 22,
          border: "1.5px solid rgba(255, 255, 255, 0.22)",
          boxShadow: "0 10px 28px rgba(0, 0, 0, 0.55)",
          backdropFilter: "blur(12px)",
          color: "#ffffff",
          fontFamily: "'Courier New', Courier, monospace, sans-serif",
          fontSize: 34,
          fontWeight: 800,
          fontVariantNumeric: "tabular-nums",
          zIndex: 50,
        }}
      >
        <div
          style={{
            width: 16,
            height: 16,
            borderRadius: "50%",
            backgroundColor: "#ef4444",
            boxShadow: "0 0 14px #ef4444",
            opacity: 0.4 + 0.6 * Math.sin((frame / fps) * Math.PI * 2),
          }}
        />
        <span style={{ color: "#ffffff", letterSpacing: "1px" }}>
          {formatTime(currentSeconds)}
        </span>
        <span style={{ color: "rgba(255, 255, 255, 0.35)" }}>/</span>
        <span style={{ color: "rgba(255, 255, 255, 0.75)", letterSpacing: "1px" }}>
          {formatTime(totalPodcastSeconds)}
        </span>
      </div>

      {/* 10. 10px Bottom Edge Progress Bar */}
      <div
        style={{
          position: "absolute",
          left: 0,
          bottom: 0,
          width,
          height: 10,
          backgroundColor: "rgba(10, 15, 26, 0.85)",
          borderTop: "1px solid rgba(255, 255, 255, 0.15)",
          zIndex: 30,
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${progressRatio * 100}%`,
            background:
              "linear-gradient(90deg, #00b4d8 0%, #3b82f6 65%, #D1E39B 100%)",
            boxShadow: "0 0 12px rgba(0, 180, 216, 0.85)",
            position: "relative",
          }}
        >
          <div
            style={{
              position: "absolute",
              right: -4,
              top: -3,
              width: 16,
              height: 16,
              borderRadius: "50%",
              backgroundColor: "#ffffff",
              boxShadow: "0 0 8px #ffffff, 0 0 16px #D1E39B",
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};
