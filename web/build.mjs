import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const webDir = __dirname;
const distDir = path.join(rootDir, "dist");

fs.rmSync(distDir, { recursive: true, force: true });
fs.mkdirSync(distDir, { recursive: true });

// 1. Copy web frontend files (index.html, styles.css, js/)
for (const entry of ["index.html", "styles.css", "js"]) {
  const src = path.join(webDir, entry);
  const dst = path.join(distDir, entry);
  if (fs.existsSync(src)) {
    fs.cpSync(src, dst, { recursive: true });
  }
}

// 2. Copy shared Minecraft visual & audio assets (skip heavy Python-only ONNX & .fsb files)
const assetDirs = [
  "font",
  "audio",
  "textures/gui",
  "textures/ui",
  "textures/armor",
  "textures/entity",
  "textures/particle",
];

for (const rel of assetDirs) {
  const src = path.join(rootDir, "assets", rel);
  const dst = path.join(distDir, "assets", rel);
  if (!fs.existsSync(src)) continue;
  fs.cpSync(src, dst, {
    recursive: true,
    filter: (filePath) => !filePath.toLowerCase().endsWith(".fsb"),
  });
}

// Copy favicon icon.ico if present
for (const [srcRel, dstRel] of [
  ["icon.ico", "favicon.ico"],
  ["icon.ico", "icon.ico"],
]) {
  const src = path.join(rootDir, srcRel);
  if (fs.existsSync(src)) {
    const dst = path.join(distDir, dstRel);
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    fs.copyFileSync(src, dst);
  }
}

// Report bundle stats
let count = 0;
let bytes = 0;
function walk(dir) {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, ent.name);
    if (ent.isDirectory()) walk(full);
    else {
      count += 1;
      bytes += fs.statSync(full).size;
    }
  }
}
walk(distDir);
console.log(`[mineface-web] Built dist/ (${count} files, ${(bytes / 1024).toFixed(1)} KB)`);
