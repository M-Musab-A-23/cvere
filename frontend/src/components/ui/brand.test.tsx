import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Glow, DocLines, BandArt, PipsArt, ArrowArt } from "../art";
import { AppTopBar, IconButton, Icon, Logo, iconNames } from ".";

describe("Logo", () => {
  it("is named CVere and shows the mark and the wordmark with CV and ere split", () => {
    const { container } = render(<Logo />);
    expect(screen.getByRole("img", { name: "CVere" })).toBeInTheDocument();
    expect(container.querySelector("img")).toHaveAttribute("src");
    const word = container.querySelector('span[aria-hidden="true"]')!;
    expect(word.textContent).toBe("CVere");
    const [cv, ere] = Array.from(word.querySelectorAll("span"));
    expect(cv).toHaveTextContent("CV");
    expect(cv.style.color).toBe("var(--color-text-primary)");
    expect(ere).toHaveTextContent("ere");
    expect(ere.style.color).toBe("rgb(56, 189, 248)");
  });

  it("can show the mark alone, and set CV in dark ink on white", () => {
    const { container, rerender } = render(<Logo markOnly />);
    expect(container.querySelector('span[aria-hidden="true"]')).toBeNull();
    rerender(<Logo tone="on-white" />);
    const cv = container.querySelector('span[aria-hidden="true"] span') as HTMLElement;
    expect(cv.style.color).toBe("rgb(8, 25, 58)");
  });
});

describe("Icon", () => {
  it("is decorative by default and has one stroke width at every size", () => {
    const { container } = render(
      <div>
        {[16, 18, 20, 24].map((size) => (
          <Icon key={size} name="check" size={size as 16 | 18 | 20 | 24} />
        ))}
      </div>
    );
    const svgs = Array.from(container.querySelectorAll("svg"));
    expect(svgs).toHaveLength(4);
    for (const svg of svgs) {
      expect(svg).toHaveAttribute("aria-hidden", "true");
      expect(svg).toHaveAttribute("stroke-width", "1.75");
    }
    expect(svgs.map((s) => s.getAttribute("width"))).toEqual(["16", "18", "20", "24"]);
  });

  it("is exposed as an image only when it has a label", () => {
    render(<Icon name="info" aria-label="Information" />);
    expect(screen.getByRole("img", { name: "Information" })).toBeInTheDocument();
  });

  it("covers every icon in the Figma icon set", () => {
    const figma = [
      "alert-triangle", "arrow-right", "award", "bar-chart", "board", "book-open", "briefcase", "calendar", "check",
      "check-circle", "chevron-down", "chevron-left", "chevron-right", "clock", "code", "cpu", "dashboard", "download",
      "external-link", "eye", "eye-off", "file-text", "filter", "git-branch", "info", "layers", "link", "lock", "log-out",
      "mail", "menu", "message", "more", "plus", "refresh", "scale", "search", "shield-check", "sliders", "upload", "user",
      "users", "x",
    ];
    for (const name of figma) expect(iconNames, name).toContain(name);
  });
});

describe("icon-only controls", () => {
  it("an icon button is named by its aria-label", () => {
    render(<IconButton icon="more" aria-label="More actions" />);
    expect(screen.getByRole("button", { name: "More actions" })).toBeInTheDocument();
  });

  it("every button in the app top bar has a name", () => {
    render(
      <MemoryRouter>
        <AppTopBar
          search={{ value: "", onChange: () => undefined }}
          queue={{ label: "Model idle", state: "idle" }}
          user={{ name: "Sara Khan", role: "recruiter" }}
          onHelp={() => undefined}
          onMessages={() => undefined}
        />
      </MemoryRouter>
    );
    for (const button of screen.getAllByRole("button")) {
      expect(button.getAttribute("aria-label") ?? button.textContent, button.outerHTML).toBeTruthy();
    }
    expect(screen.getByText(/^(Ctrl|Cmd) K$/)).toBeInTheDocument();
  });
});

describe("illustration art", () => {
  it("is hidden from assistive technology and takes its colour from the text colour", () => {
    const { container } = render(
      <div>
        <Glow />
        <DocLines rows={[100, 60]} />
        <BandArt from={20} to={60} />
        <PipsArt level={3} />
        <ArrowArt />
      </div>
    );
    const svgs = Array.from(container.querySelectorAll("svg"));
    expect(svgs).toHaveLength(5);
    for (const svg of svgs) expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector("svg rect")).toHaveAttribute("fill", "currentColor");
  });

  it("fills as many pips as the level", () => {
    const { container } = render(<PipsArt level={3} filledClassName="text-accent" />);
    expect(container.querySelectorAll("rect.text-accent")).toHaveLength(3);
    expect(container.querySelectorAll("rect")).toHaveLength(5);
  });
});
