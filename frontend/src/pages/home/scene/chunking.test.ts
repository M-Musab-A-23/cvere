// The performance budget says the 3D scene is its own chunk. That holds only while nothing in the
// main bundle imports three.js or SceneCanvas directly, so this test fails when someone does.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { describe, expect, it } from "vitest";

const SRC = resolve(__dirname, "../../..");
const SCENE_DIR = resolve(__dirname);

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return files(full);
    return /\.(ts|tsx|js|jsx)$/.test(name) && !/\.test\./.test(name) ? [full] : [];
  });
}

describe("the 3D scene stays in its own chunk", () => {
  const all = files(SRC).map((f) => ({ file: relative(SRC, f).split(sep).join("/"), text: readFileSync(f, "utf8") }));

  it("imports three.js only from the scene folder", () => {
    const offenders = all.filter((f) => !f.file.startsWith("pages/home/scene/") && /from\s+["']three["']|import\(\s*["']three/.test(f.text));
    expect(offenders.map((f) => f.file)).toEqual([]);
  });

  it("imports SceneCanvas only through a dynamic import (or as a type)", () => {
    const staticImport = /^import\s+(?!type\b)[^;]*from\s+["'][^"']*SceneCanvas["']/m;
    const offenders = all.filter((f) => f.file !== "pages/home/scene/SceneCanvas.tsx" && staticImport.test(f.text));
    expect(offenders.map((f) => f.file)).toEqual([]);
    const lazy = all.find((f) => f.file === "pages/home/LazyScene.tsx")!;
    expect(lazy.text).toMatch(/import\(\s*["']\.\/scene\/SceneCanvas["']\s*\)/);
  });

  it("keeps the files the page imports free of three.js", () => {
    for (const name of ["capability.ts", "track.ts", "poses.ts"]) {
      expect(readFileSync(join(SCENE_DIR, name), "utf8")).not.toMatch(/from\s+["']three["']/);
    }
  });

  it("caps the pixel ratio at 1.5", async () => {
    const src = readFileSync(join(SCENE_DIR, "SceneCanvas.tsx"), "utf8");
    expect(src).toMatch(/export const MAX_DPR = 1\.5/);
    expect(src).toMatch(/setPixelRatio\(ratio\)/);
  });
});
