import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import CareersList from "./CareersList";

vi.mock("../../api.js", () => ({ api: { publicJobs: vi.fn() }, ApiError: class extends Error {} }));

const job = (id: number, title: string, department: string, summary = "A role.") => ({
  id,
  title,
  department,
  location: null,
  employment_type: "full_time",
  closes_at: "2026-11-30",
  summary,
});

const renderList = () =>
  render(
    <MemoryRouter>
      <CareersList />
    </MemoryRouter>
  );

describe("CareersList", () => {
  beforeEach(() => vi.resetAllMocks());

  it("lists the open roles as links and counts them", async () => {
    vi.mocked(api.publicJobs).mockResolvedValue([job(1, "Backend Engineer", "Platform"), job(2, "Data Analyst", "Data")]);
    renderList();
    expect(await screen.findByRole("link", { name: /Backend Engineer/ })).toHaveAttribute("href", "/careers/1");
    expect(screen.getByRole("link", { name: /Data Analyst/ })).toHaveAttribute("href", "/careers/2");
    expect(screen.getByText("open roles")).toBeInTheDocument();
  });

  it("filters by what is typed and says when nothing matches", async () => {
    vi.mocked(api.publicJobs).mockResolvedValue([job(1, "Backend Engineer", "Platform"), job(2, "Data Analyst", "Data")]);
    renderList();
    await screen.findByRole("link", { name: /Backend Engineer/ });
    const box = screen.getByRole("searchbox", { name: "Search open roles" });
    await userEvent.type(box, "analyst");
    expect(screen.queryByRole("link", { name: /Backend Engineer/ })).toBeNull();
    expect(screen.getByRole("link", { name: /Data Analyst/ })).toBeInTheDocument();

    await userEvent.clear(box);
    await userEvent.type(box, "zzz");
    expect(screen.getByText("No roles match your search")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });

  it("filters by team when there is more than one", async () => {
    vi.mocked(api.publicJobs).mockResolvedValue([job(1, "Backend Engineer", "Platform"), job(2, "Data Analyst", "Data")]);
    renderList();
    await screen.findByRole("link", { name: /Backend Engineer/ });
    const filter = screen.getByRole("radiogroup", { name: "Filter by team" });
    await userEvent.click(within(filter).getByRole("radio", { name: "Data" }));
    expect(screen.queryByRole("link", { name: /Backend Engineer/ })).toBeNull();
    expect(screen.getByRole("link", { name: /Data Analyst/ })).toBeInTheDocument();
  });

  it("hides the team filter when there is only one team", async () => {
    vi.mocked(api.publicJobs).mockResolvedValue([job(1, "Backend Engineer", "Platform")]);
    renderList();
    await screen.findByRole("link", { name: /Backend Engineer/ });
    expect(screen.queryByRole("radiogroup", { name: "Filter by team" })).toBeNull();
  });

  it("shows an empty state, without search, when no roles are open", async () => {
    vi.mocked(api.publicJobs).mockResolvedValue([]);
    renderList();
    expect(await screen.findByText("No open positions right now")).toBeInTheDocument();
    expect(screen.queryByRole("searchbox")).toBeNull();
  });

  it("shows the server message and can try again after an error", async () => {
    vi.mocked(api.publicJobs)
      .mockRejectedValueOnce(new Error("The server is down"))
      .mockResolvedValueOnce([job(1, "Backend Engineer", "Platform")]);
    renderList();
    expect(await screen.findByRole("alert")).toHaveTextContent("The server is down");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: /Backend Engineer/ })).toBeInTheDocument();
  });

  it("does not invent a decision-time figure unless sample data is switched on", async () => {
    vi.mocked(api.publicJobs).mockResolvedValue([job(1, "Backend Engineer", "Platform")]);
    renderList();
    await screen.findByRole("link", { name: /Backend Engineer/ });
    expect(screen.queryByText("average decision time")).toBeNull();
  });
});
