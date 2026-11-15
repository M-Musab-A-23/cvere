import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { BoardHeader } from "./BoardHeader";
import { NO_FILTERS, type Filters } from "./helpers";

function Harness({ onFilters }: { onFilters?: (f: Filters) => void }) {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  return (
    <MemoryRouter>
      <BoardHeader
        jobId={7}
        title="Junior Backend Engineer"
        status="open"
        filters={filters}
        onFilters={(f) => {
          setFilters(f);
          onFilters?.(f);
        }}
      />
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "jobs").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe("BoardHeader", () => {
  it("shows the breadcrumb, the title and the job status", () => {
    render(<Harness />);
    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByRole("link", { name: "Jobs" })).toHaveAttribute("href", "/app/jobs");
    expect(within(crumbs).getByText("Junior Backend Engineer")).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeInTheDocument();
    expect(screen.getByText("Open")).toBeInTheDocument();
  });

  it("links to the job and its ranking", () => {
    render(<Harness />);
    expect(screen.getByRole("link", { name: "Job and rubric" })).toHaveAttribute("href", "/app/jobs/7");
    expect(screen.getByRole("link", { name: "Ranking" })).toHaveAttribute("href", "/app/jobs/7?tab=ranking");
  });

  it("has the job switcher", () => {
    render(<Harness />);
    expect(screen.getByRole("combobox", { name: "Job" })).toHaveValue("7");
  });
});

describe("BoardSearch", () => {
  it("passes what is typed on as the search filter", async () => {
    const seen: Filters[] = [];
    render(<Harness onFilters={(f) => seen.push(f)} />);
    await userEvent.setup().type(screen.getByRole("searchbox", { name: "Search candidates by code or gap" }), "cv-12");
    expect(seen.at(-1)?.search).toBe("cv-12");
  });
});

describe("BoardFilters", () => {
  it("offers the tier, flag and suggestion filters, and clears them", async () => {
    const seen: Filters[] = [];
    const user = userEvent.setup();
    render(<Harness onFilters={(f) => seen.push(f)} />);
    expect(screen.queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "Tier" }), "Strong match");
    expect(seen.at(-1)?.tier).toBe("strong_match");
    await user.selectOptions(screen.getByRole("combobox", { name: "Flag" }), "Must-have gap");
    expect(seen.at(-1)?.flag).toBe("must_have_gap");
    await user.click(screen.getByRole("radio", { name: "Suggested" }));
    expect(seen.at(-1)?.suggestedOnly).toBe(true);

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(seen.at(-1)).toEqual(NO_FILTERS);
    expect(screen.getByRole("radio", { name: "All" })).toBeChecked();
    expect(screen.queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();
  });
});
