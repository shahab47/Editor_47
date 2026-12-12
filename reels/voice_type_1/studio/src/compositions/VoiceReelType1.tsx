import React from "react";
import {
  AbsoluteFill,
  Audio,
  Composition,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import reelConfigRaw from "../runtime/reel_config.json";

export interface FaceExclusionBox {
  xMin: number;
  xMax: number;
  yMin: number;
  yMax: number;
}

export interface ReelConfig {
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  hasAudio: boolean;
  hasPoster: boolean;
  audioFile: string;
  posterFile: string;
  avatarFile: string;
  username: string;
  timeLabel: string;
  zoomStart: number;
  zoomEnd: number;
  enableEffects: boolean;
  faceExclusionBox: FaceExclusionBox | null;
}

const config = reelConfigRaw as ReelConfig;

interface LightParticle {
  id: number;
  baseX: number;
  baseY: number;
  size: number;
  speedY: number;
  swayAmp: number;
  swayFreq: number;
  phase: number;
  color: string;
  glowColor: string;
}

function buildParticles(faceBox: FaceExclusionBox | null): LightParticle[] {
  return Array.from({ length: 36 }, (_, i) => {
    const seed = i * 1499 + 83;
    const r1 = Math.abs((Math.sin(seed) * 10000) % 1);
    const r2 = Math.abs((Math.sin(seed + 1) * 10000) % 1);
    const r3 = Math.abs((Math.sin(seed + 2) * 10000) % 1);
    const r4 = Math.abs((Math.sin(seed + 3) * 10000) % 1);

    let x = r1 * 920 + 38;
    let y = r2 * 1480 + 60;

    if (
      faceBox &&
      x > faceBox.xMin &&
      x < faceBox.xMax &&
      y > faceBox.yMin &&
      y < faceBox.yMax
    ) {
      if (i % 2 === 0) {
        x = x + 350;
      } else {
        y = y + 500;
      }
    }

    const isGold = i % 3 !== 0;
    return {
      id: i,
      baseX: x,
      baseY: y,
      size: r3 * 4.5 + 3,
      speedY: r4 * 0.4 + 0.3,
      swayAmp: r2 * 16 + 8,
      swayFreq: r3 * 0.02 + 0.025,
      phase: r1 * Math.PI * 2,
      color: isGold ? "#fff4cc" : "#c6f8ff",
      glowColor: isGold
        ? "rgba(245, 195, 80, 0.85)"
        : "rgba(85, 220, 255, 0.85)",
    };
  });
}

const PARTICLES = buildParticles(config.faceExclusionBox);

export const VoiceReelComposition: React.FC = () => {
  return (
    <Composition
      id="VoiceReelType1"
      component={VoiceReelVideo}
      durationInFrames={config.durationInFrames}
      fps={config.fps}
      width={config.width}
      height={config.height}
    />
  );
};

export const VoiceReelVideo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const progress = Math.min(1, Math.max(0, frame / durationInFrames));
  const totalSeconds = Math.round(durationInFrames / fps);
  const currentSeconds = Math.min(
    totalSeconds,
    frame >= durationInFrames - 1 ? totalSeconds : Math.floor(frame / fps)
  );

  const formatTime = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  };

  // 1. Smooth ~10% Ken Burns Push-In Zoom (0.91 -> 1.00 ending on exact full frame)
  const posterScale = interpolate(
    frame,
    [0, Math.max(1, durationInFrames - 1)],
    [config.zoomStart ?? 0.91, config.zoomEnd ?? 1.0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // 2. Cinematic Diagonal Light Sweep (every 240 frames = 8 seconds)
  const sweepCycle = frame % 240;
  const sweepProgress = interpolate(sweepCycle, [0, 90], [-450, 1450], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sweepOpacity = interpolate(
    sweepCycle,
    [0, 20, 65, 90],
    [0, 0.2, 0.2, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const moonPulse = 0.18 + 0.08 * Math.sin(frame * 0.06);
  const waveShimmer = 0.14 + 0.07 * Math.sin(frame * 0.08 + 1.5);

  const CARD_HEIGHT = 1614;
  const faceBox = config.faceExclusionBox;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#011222",
        background:
          "radial-gradient(circle at 50% 50%, #042038 0%, #011222 65%, #000c17 100%)",
        fontFamily:
          '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
        overflow: "hidden",
      }}
    >
      {config.hasAudio && <Audio src={staticFile(config.audioFile)} />}

      {/* Main Story / Reel Glass Card Container */}
      <div
        style={{
          position: "absolute",
          left: "42px",
          top: "66px",
          width: "996px",
          height: `${CARD_HEIGHT}px`,
          borderRadius: "50px",
          border: "2px solid rgba(85, 145, 185, 0.45)",
          backgroundColor: "#011526",
          overflow: "hidden",
          boxShadow: "0 25px 60px rgba(0, 0, 0, 0.65)",
        }}
      >
        {/* 1. Ambient Blurred Backdrop */}
        {config.hasPoster && (
          <Img
            src={staticFile(config.posterFile)}
            style={{
              position: "absolute",
              left: 0,
              top: "40px",
              width: "996px",
              height: "1494px",
              objectFit: "cover",
              filter: "blur(24px) brightness(0.6)",
              transform: "scale(1.08)",
            }}
          />
        )}

        {/* 2. Main Sharp Poster Artwork with Smooth Push-In Zoom */}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: "40px",
            width: "996px",
            height: "1494px",
            transform: `scale(${posterScale})`,
            transformOrigin: "50% 45%",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: "#cbd5e1",
            fontSize: 28,
          }}
        >
          {config.hasPoster ? (
            <Img
              src={staticFile(config.posterFile)}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
              }}
            />
          ) : (
            <span>Editor_47 / reels/voice_type_1 — Run prepare_reel.py</span>
          )}
        </div>

        {/* 3-6. Ethereal Lighting Effects */}
        {config.enableEffects && (
          <>
            <div
              style={{
                position: "absolute",
                left: "470px",
                top: "65px",
                width: "400px",
                height: "400px",
                borderRadius: "50%",
                background: `radial-gradient(circle, rgba(245, 205, 100, ${moonPulse}) 0%, rgba(240, 180, 60, ${moonPulse * 0.4}) 45%, transparent 70%)`,
                mixBlendMode: "screen",
                pointerEvents: "none",
              }}
            />

            <div
              style={{
                position: "absolute",
                left: "20px",
                bottom: "220px",
                width: "550px",
                height: "550px",
                borderRadius: "50%",
                background: `radial-gradient(circle, rgba(60, 210, 245, ${waveShimmer}) 0%, rgba(30, 160, 210, ${waveShimmer * 0.35}) 50%, transparent 70%)`,
                mixBlendMode: "screen",
                pointerEvents: "none",
              }}
            />

            <div
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                width: "100%",
                height: "100%",
                pointerEvents: "none",
                overflow: "hidden",
              }}
            >
              {PARTICLES.map((p) => {
                const yOffset = (p.baseY - frame * p.speedY) % CARD_HEIGHT;
                const currentY = yOffset < 0 ? yOffset + CARD_HEIGHT : yOffset;
                const currentX =
                  p.baseX + Math.sin(frame * p.swayFreq + p.phase) * p.swayAmp;
                const twinkle = 0.35 + 0.55 * Math.sin(frame * 0.08 + p.phase);

                if (
                  faceBox &&
                  currentX > faceBox.xMin &&
                  currentX < faceBox.xMax &&
                  currentY > faceBox.yMin &&
                  currentY < faceBox.yMax
                ) {
                  return null;
                }

                return (
                  <div
                    key={p.id}
                    style={{
                      position: "absolute",
                      left: `${currentX}px`,
                      top: `${currentY}px`,
                      width: `${p.size}px`,
                      height: `${p.size}px`,
                      borderRadius: "50%",
                      backgroundColor: p.color,
                      opacity: twinkle,
                      boxShadow: `0 0 6px ${p.glowColor}, 0 0 14px ${p.glowColor}`,
                      mixBlendMode: "screen",
                    }}
                  />
                );
              })}
            </div>

            {sweepOpacity > 0 && (
              <div
                style={{
                  position: "absolute",
                  left: `${sweepProgress}px`,
                  top: "-300px",
                  width: "360px",
                  height: "2200px",
                  transform: "rotate(-32deg)",
                  background:
                    "linear-gradient(90deg, transparent 0%, rgba(255, 230, 140, 0.05) 30%, rgba(255, 245, 190, 0.20) 50%, rgba(255, 230, 140, 0.05) 70%, transparent 100%)",
                  opacity: sweepOpacity,
                  mixBlendMode: "screen",
                  pointerEvents: "none",
                }}
              />
            )}
          </>
        )}

        {/* 7. Top Header Gradient Vignette */}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            width: "100%",
            height: "145px",
            background:
              "linear-gradient(to bottom, rgba(1, 21, 38, 0.90) 0%, rgba(1, 21, 38, 0.4) 65%, rgba(1, 21, 38, 0) 100%)",
            pointerEvents: "none",
          }}
        />

        {/* 8. Bottom Player Bar Gradient Vignette */}
        <div
          style={{
            position: "absolute",
            left: 0,
            bottom: 0,
            width: "100%",
            height: "285px",
            background:
              "linear-gradient(to top, rgba(1, 16, 28, 0.97) 0%, rgba(1, 18, 32, 0.85) 45%, rgba(1, 21, 38, 0.35) 75%, rgba(1, 21, 38, 0) 100%)",
            pointerEvents: "none",
          }}
        />

        {/* 9. Top Story Segment Progress Bar */}
        <div
          style={{
            position: "absolute",
            top: "22px",
            left: "40px",
            right: "40px",
            height: "4px",
            backgroundColor: "rgba(255, 255, 255, 0.35)",
            borderRadius: "2px",
            overflow: "hidden",
            zIndex: 10,
          }}
        >
          <div
            style={{
              width: `${progress * 100}%`,
              height: "100%",
              backgroundColor: "#ffffff",
              borderRadius: "2px",
            }}
          />
        </div>

        {/* 10. Top Header Row */}
        <div
          style={{
            position: "absolute",
            top: "38px",
            left: "30px",
            right: "30px",
            height: "72px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            zIndex: 10,
          }}
        >
          <div style={{ display: "flex", alignItems: "center" }}>
            <div
              style={{
                width: "72px",
                height: "72px",
                borderRadius: "50%",
                padding: "2.5px",
                background:
                  "linear-gradient(135deg, #e5b964 0%, #b87d26 100%)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                boxShadow: "0 2px 10px rgba(0, 0, 0, 0.45)",
              }}
            >
              <Img
                src={staticFile(config.avatarFile || "default_avatar.png")}
                style={{
                  width: "100%",
                  height: "100%",
                  borderRadius: "50%",
                  objectFit: "cover",
                }}
              />
            </div>

            <div
              style={{
                marginLeft: "18px",
                display: "flex",
                alignItems: "center",
                gap: "8px",
              }}
            >
              <span
                style={{
                  color: "#ffffff",
                  fontSize: "25px",
                  fontWeight: "700",
                  letterSpacing: "0.2px",
                  textShadow: "0 2px 4px rgba(0,0,0,0.5)",
                }}
              >
                {config.username}
              </span>
              <span
                style={{
                  color: "rgba(255, 255, 255, 0.7)",
                  fontSize: "23px",
                  fontWeight: "400",
                  textShadow: "0 2px 4px rgba(0,0,0,0.5)",
                }}
              >
                · {config.timeLabel}
              </span>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "26px" }}>
            <svg
              width="28"
              height="28"
              viewBox="0 0 24 24"
              fill="#ffffff"
              style={{
                opacity: 0.92,
                filter: "drop-shadow(0 2px 4px rgba(0,0,0,0.5))",
              }}
            >
              <circle cx="12" cy="6" r="2" />
              <circle cx="12" cy="18" r="2" />
              <circle cx="6" cy="12" r="2" />
              <circle cx="18" cy="12" r="2" />
            </svg>

            <svg
              width="30"
              height="30"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#ffffff"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              style={{
                opacity: 0.92,
                filter: "drop-shadow(0 2px 4px rgba(0,0,0,0.5))",
              }}
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </div>
        </div>

        {/* 11. Dynamic Audio / Video Player Bar */}
        <div
          style={{
            position: "absolute",
            bottom: "38px",
            left: "32px",
            right: "32px",
            height: "110px",
            display: "flex",
            alignItems: "center",
            zIndex: 10,
          }}
        >
          <div
            style={{
              width: "100px",
              height: "100px",
              minWidth: "100px",
              borderRadius: "50%",
              backgroundColor: "rgba(18, 38, 60, 0.82)",
              border: "2px solid rgba(255, 255, 255, 0.3)",
              backdropFilter: "blur(14px)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              boxShadow: "0 8px 26px rgba(0, 0, 0, 0.5)",
            }}
          >
            <svg
              width="38"
              height="38"
              viewBox="0 0 24 24"
              fill="#ffffff"
              style={{ marginLeft: "5px" }}
            >
              <path d="M8 5v14l11-7z" />
            </svg>
          </div>

          <div
            style={{
              flex: 1,
              marginLeft: "24px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                position: "relative",
                width: "100%",
                height: "24px",
                display: "flex",
                alignItems: "center",
              }}
            >
              <div
                style={{
                  width: "100%",
                  height: "5px",
                  backgroundColor: "rgba(255, 255, 255, 0.32)",
                  borderRadius: "3px",
                }}
              />
              <div
                style={{
                  position: "absolute",
                  left: 0,
                  width: `${progress * 100}%`,
                  height: "5px",
                  backgroundColor: "#ffffff",
                  borderRadius: "3px",
                }}
              />
              <div
                style={{
                  position: "absolute",
                  left: `calc(${progress * 100}% - 12px)`,
                  width: "24px",
                  height: "24px",
                  borderRadius: "50%",
                  backgroundColor: "#ffffff",
                  boxShadow:
                    "0 2px 8px rgba(0, 0, 0, 0.5), 0 0 10px rgba(255, 255, 255, 0.6)",
                }}
              />
            </div>

            <div
              style={{
                marginTop: "6px",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
              }}
            >
              <span
                style={{
                  color: "#ffffff",
                  fontSize: "25px",
                  fontWeight: "600",
                  letterSpacing: "0.5px",
                  fontVariantNumeric: "tabular-nums",
                  textShadow: "0 2px 4px rgba(0, 0, 0, 0.4)",
                }}
              >
                {formatTime(currentSeconds)} / {formatTime(totalSeconds)}
              </span>

              <div style={{ display: "flex", alignItems: "center", gap: "24px" }}>
                <svg
                  width="30"
                  height="30"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="#ffffff"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <polygon
                    points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"
                    fill="#ffffff"
                  />
                  <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
                  <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
                </svg>

                <svg
                  width="28"
                  height="28"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="#ffffff"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3" />
                </svg>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 12. Bottom Instagram Comment Bar */}
      <div
        style={{
          position: "absolute",
          bottom: "38px",
          left: "42px",
          right: "42px",
          height: "82px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div
          style={{
            flex: 1,
            height: "80px",
            borderRadius: "40px",
            border: "2px solid rgba(255, 255, 255, 0.42)",
            backgroundColor: "rgba(255, 255, 255, 0.04)",
            display: "flex",
            alignItems: "center",
            paddingLeft: "32px",
            boxShadow: "inset 0 1px 3px rgba(0,0,0,0.2)",
          }}
        >
          <span
            style={{
              color: "rgba(255, 255, 255, 0.65)",
              fontSize: "24px",
              fontWeight: "400",
            }}
          >
            Add a comment...
          </span>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "26px",
            marginLeft: "26px",
          }}
        >
          <svg
            width="36"
            height="40"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#ffffff"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z" />
          </svg>

          <svg
            width="38"
            height="38"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#ffffff"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <line x1="22" y1="2" x2="11" y2="13" />
            <polygon points="22 2 15 22 11 13 2 9 22 2" fill="none" />
          </svg>
        </div>
      </div>
    </AbsoluteFill>
  );
};
