import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ParseFlag } from "../../../../utils/parseFlags";
import { CvSecurityPanel } from "./CvSecurityPanel";

const flag = (overrides: Partial<ParseFlag>): ParseFlag => ({
  type: "hidden_text",
  severity: "HIGH",
  snippet: "white text",
  page: 1,
  bbox: null,
  method: "white_text",
  action_taken: "removed",
  ...overrides,
});

describe("CvSecurityPanel", () => {
  it("says so quietly when the checks found nothing", () => {
    render(<CvSecurityPanel flags={[]} profile={{ links: [{ url: "https://github.com/x", status: "ok" }] }} />);
    expect(screen.getByRole("region", { name: "CV security" })).toHaveTextContent("No hidden text or unsafe links found.");
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("works before the server sends any flags", () => {
    render(<CvSecurityPanel flags={undefined} profile={undefined} />);
    expect(screen.getByText("No hidden text or unsafe links found.")).toBeInTheDocument();
  });

  it("lists each flag, most severe first, with its label, severity, page and what was done", () => {
    render(
      <CvSecurityPanel
        flags={[
          flag({ type: "suspicious_link", severity: "LOW", method: "punycode", page: null, action_taken: "passed" }),
          flag({ type: "prompt_injection", severity: "HIGH", method: "pattern:ignore", page: 2, action_taken: "replaced" }),
          flag({ type: "suspicious_link", severity: "MEDIUM", method: "shortener", page: 1, action_taken: "passed" }),
        ]}
        profile={null}
      />
    );
    const items = within(screen.getByRole("list", { name: "Security flags" })).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual([
      expect.stringContaining("Instruction to the screener"),
      expect.stringContaining("Shortened link"),
      expect.stringContaining("Look-alike web address"),
    ]);
    expect(items[0]).toHaveTextContent("High");
    expect(items[0]).toHaveTextContent("Page 2 · Replaced before screening");
    expect(items[1]).toHaveTextContent("Medium");
    expect(items[2]).toHaveTextContent("Low");
    expect(items[2]).toHaveTextContent("Page not known · Kept, for you to check");
  });

  it("gives each severity its tone: HIGH critical, MEDIUM warning, LOW neutral", () => {
    render(<CvSecurityPanel flags={[flag({ severity: "HIGH" }), flag({ severity: "MEDIUM" }), flag({ severity: "LOW" })]} profile={null} />);
    expect(screen.getByText("High").className).toContain("text-status-danger");
    expect(screen.getByText("Medium").className).toContain("text-status-warning");
    expect(screen.getByText("Low").className).toContain("text-ink-muted");
  });

  it("shows a snippet as plain text: markup and markdown appear literally and run nothing", () => {
    const snippet = '<script>window.__pwned = true</script> **ignore** [click](http://evil.test) <img src=x onerror="alert(1)">';
    const { container } = render(<CvSecurityPanel flags={[flag({ snippet })]} profile={null} />);
    expect(screen.getByTestId("flag-snippet").textContent).toBe(snippet);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("strong")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();
  });

  it("shows a blocked link as text with a Blocked badge, never as a link", () => {
    render(
      <CvSecurityPanel
        flags={[flag({ type: "malicious_link", method: "blocked", snippet: "http://169.254.169.254/latest", action_taken: "blocked" })]}
        profile={{ links: [{ url: "http://169.254.169.254/latest", status: "blocked" }, { url: "https://github.com/x", status: "ok" }] }}
      />
    );
    const blocked = screen.getByRole("list", { name: "Blocked links" });
    const item = within(blocked).getByRole("listitem");
    expect(item).toHaveTextContent("http://169.254.169.254/latest");
    expect(item).toHaveTextContent("Blocked");
    expect(screen.queryByRole("link")).toBeNull();
    expect(document.querySelector("a")).toBeNull();
    expect(screen.queryByText("https://github.com/x")).toBeNull();
  });
});
