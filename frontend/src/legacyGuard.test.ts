// Keeps the old workspace from coming back: no page under the old folders, and no import of the old
// components or stylesheets, which were replaced by the design system.
import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const SRC = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"));
const OLD_FOLDERS = ["pages/recruiter", "pages/admin"];
const OLD_MODULES = [
  "components/Alert",
  "components/Button.jsx",
  "components/EmptyState.jsx",
  "components/Field",
  "components/QueueIndicator",
  "components/Spinner",
  "components/StatusBadge",
  "styles/components.css",
  "styles/workspace.css",
  "styles/interviews.css",
  "styles/variables.css",
  "styles/base.css",
];

function files(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return files(full);
    return [full];
  });
}

describe("the old workspace is gone", () => {
  it.each(OLD_FOLDERS)("has no file under src/%s", (folder) => {
    expect(files(path.join(SRC, folder))).toEqual([]);
  });

  it("imports none of the old components or stylesheets", () => {
    const offenders = files(SRC)
      .filter((f) => /\.(jsx?|tsx?|css)$/.test(f) && !f.endsWith("legacyGuard.test.ts"))
      .flatMap((f) => {
        const text = fs.readFileSync(f, "utf8");
        return OLD_MODULES.filter((m) => new RegExp(`["'/]${m.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}["'.]`).test(text) || text.includes(`/${m}"`)).map(
          (m) => `${path.relative(SRC, f)} imports ${m}`
        );
      });
    expect(offenders).toEqual([]);
  });
});
