const fs = require("fs");
const path = require("path");

const studioRoot = path.resolve(__dirname, "..");
const videoRoot = path.resolve(studioRoot, "..");
const defaultsDir = path.join(studioRoot, "src", "defaults");
const runtimeDir = path.join(studioRoot, "src", "runtime");
const publicDir = path.join(studioRoot, "public");
const sharedDashed = path.join(videoRoot, "assets", "dashed_stroke_only.png");

if (!fs.existsSync(runtimeDir)) {
  fs.mkdirSync(runtimeDir, { recursive: true });
}
if (!fs.existsSync(publicDir)) {
  fs.mkdirSync(publicDir, { recursive: true });
}

for (const file of fs.readdirSync(defaultsDir)) {
  const dst = path.join(runtimeDir, file);
  if (!fs.existsSync(dst)) {
    fs.copyFileSync(path.join(defaultsDir, file), dst);
  }
}

const publicDashed = path.join(publicDir, "dashed_stroke_only.png");
if (fs.existsSync(sharedDashed) && !fs.existsSync(publicDashed)) {
  fs.copyFileSync(sharedDashed, publicDashed);
}
