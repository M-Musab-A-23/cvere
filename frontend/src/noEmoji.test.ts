// The project has no emoji and no text symbols standing in for icons (ticks, crosses, arrows,
// bullets). Icons come from lucide-react through components/ui/Icon. This test fails when one
// appears in the frontend, the docs, the README files or the code. It is written with escapes so
// that it does not trip over itself.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { describe, expect, it } from "vitest";

// Emoji and pictographs, emoji presentation selectors and joiners, then the blocks that hold the
// arrows, technical signs (such as the Mac command key), geometric shapes, dingbats and bullets.
// The copyright, registered and trademark signs are plain text and allowed. So are the
// multiplication sign, the middle dot and the typographic dashes and quotes, which are not icons.
const FORBIDDEN = new RegExp(
  String.raw`[\p{Extended_Pictographic}\p{Emoji_Presentation}\u2190-\u21FF\u2300-\u23FF\u25A0-\u25FF\u2600-\u27BF\u2900-\u297F\u2B00-\u2BFF\u2022\u2023\u2043]`,
  "u"
);
// The emoji presentation selector, the joiner and the keycap mark are checked on their own: inside
// a character class they trip the "misleading character class" lint rule.
const MARKS = new Set(["\uFE0F", "\u200D", "\u20E3"]);
const ALLOWED = new Set(["\u00A9", "\u00AE", "\u2122"]);

export function forbiddenCharacters(text: string): string[] {
  const found: string[] = [];
  for (const ch of text) {
    if (!ALLOWED.has(ch) && (MARKS.has(ch) || FORBIDDEN.test(ch))) found.push(`U+${ch.codePointAt(0)!.toString(16).toUpperCase().padStart(4, "0")}`);
  }
  return found;
}

describe("the detector", () => {
  it("finds emoji, ticks, crosses, arrows, bullets and key symbols", () => {
    for (const sample of ["\u{1F44D}", "\u2705", "\u2713", "\u2715", "\u2192", "\u2190", "\u2022", "\u2318", "\u2691", "\u2764\uFE0F", "\u25B8"]) {
      expect(forbiddenCharacters(`text ${sample} text`).length, sample).toBeGreaterThan(0);
    }
  });

  it("allows plain text, the copyright sign, the multiplication sign and typographic punctuation", () => {
    expect(forbiddenCharacters("Plain text, (c) \u00A9 2026 CVere. 3 \u00D7 4, a \u00B7 b, wait\u2026 \u2013 \u2014 \u201Cquoted\u201D")).toEqual([]);
  });
});

const ROOT = resolve(process.cwd(), "..");
const SCAN = [
  "frontend/src",
  "frontend/e2e",
  "frontend/public",
  "frontend/index.html",
  "docs",
  "README.md",
  "evaluation",
  "agents",
  "backend/app",
  "backend/tests",
  "backend/migrations",
  "scripts",
  "tests",
  ".github",
  "docker",
  "docker-compose.yml",
  "Dockerfile.backend",
  "Dockerfile.frontend",
];
const SKIP = new Set(["node_modules", ".git", "dist", ".stack", "playwright-report", "test-results", "__pycache__", ".venv", "data", "models"]);
const TEXT = /\.(m?[jt]sx?|css|html|md|json|py|yml|yaml|txt|svg|ps1|sh|toml|ini|cfg|mako|sql)$|(^|[\\/])(Dockerfile[^\\/]*|\.env\.example)$/;

function files(path: string): string[] {
  let st;
  try {
    st = statSync(path);
  } catch {
    return [];
  }
  if (st.isDirectory()) {
    return readdirSync(path)
      .filter((name) => !SKIP.has(name))
      .flatMap((name) => files(join(path, name)));
  }
  return TEXT.test(path) ? [path] : [];
}

describe("the project text", () => {
  it("has no emoji and no symbols used as icons", () => {
    const problems: string[] = [];
    for (const entry of SCAN) {
      for (const file of files(join(ROOT, entry))) {
        // This file lists the forbidden characters as escapes, so it has none of its own to find.
        readFileSync(file, "utf8")
          .split("\n")
          .forEach((line, i) => {
            const found = forbiddenCharacters(line);
            if (found.length) problems.push(`${relative(ROOT, file).replace(/\\/g, "/")}:${i + 1} ${found.join(" ")}`);
          });
      }
    }
    expect(problems, `Use an icon from components/ui/Icon, or words, instead:\n${problems.join("\n")}`).toEqual([]);
  });
});
