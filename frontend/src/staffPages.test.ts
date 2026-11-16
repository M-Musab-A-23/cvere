import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { loaders } from "./staffPages.js";

const SRC = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"));
const app = fs.readFileSync(path.join(SRC, "App.jsx"), "utf8");

describe("the staff workspace is split from the public site", () => {
  it("is not imported statically by the routes", () => {
    const statics = app.split("\n").filter((line) => /^import /.test(line));
    expect(statics.filter((line) => /pages\/app\/|pages\/dashboard\/|components\/app\/|ChangePasswordPage/.test(line))).toEqual([]);
  });

  it("loads every staff page through a dynamic import", () => {
    const source = fs.readFileSync(path.join(SRC, "staffPages.js"), "utf8");
    expect(source).not.toMatch(/^import /m);
    for (const name of ["AppLayout", "Dashboard", "JobPage", "CandidatePage", "Users", "DataRetention"]) {
      expect(typeof loaders[name as keyof typeof loaders]).toBe("function");
      expect(app).toContain(`lazy(loaders.${name})`);
    }
  });
});
