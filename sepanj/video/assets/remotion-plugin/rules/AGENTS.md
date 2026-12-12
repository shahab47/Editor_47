# Remotion Development Guidelines

When developing programmatic videos using Remotion:

## Core Principles
1. **Deterministic Rendering**: Every frame must render identically given the same frame number.
   - Do NOT use `Math.random()`, `Date.now()`, or external mutable state inside components.
   - Use `random(seed)` from `remotion` for deterministic pseudo-random values.
2. **Animation Over CSS Transitions**:
   - Do NOT use CSS transitions or `@keyframes` for video animations; they can drop frames or jitter.
   - Use `spring()` and `interpolate()` driven by `useCurrentFrame()` and `useVideoConfig()`.
3. **Media Components**:
   - Use `<Audio />`, `<Video />`, `<Img />`, and `<OffthreadVideo />` provided by `remotion` instead of standard HTML `<video>` or `<img>` elements.
4. **Sequencing**:
   - Organize timelines cleanly using `<Sequence>` and `<Series>` components.
5. **Interactive Preview**:
   - Preview compositions interactively with `npx remotion studio` before triggering full renders.
