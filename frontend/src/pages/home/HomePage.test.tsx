import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import SiteLayout from "../../components/SiteLayout";
import HomePage from "./HomePage";

function renderHome() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route element={<SiteLayout />}>
          <Route path="/" element={<HomePage />} />
        </Route>
      </Routes>
    </MemoryRouter>
  );
}

describe("Home", () => {
  it("has one h1 and the main calls to action", () => {
    renderHome();
    const h1 = screen.getAllByRole("heading", { level: 1 });
    expect(h1).toHaveLength(1);
    expect(h1[0]).toHaveTextContent("Hire on evidence, not on keywords.");
    expect(screen.getAllByRole("link", { name: "See how it works" })[0]).toHaveAttribute("href", "/#how-it-works");
  });

  it("explains all six steps in order, with the fairness step linkable", () => {
    const { container } = renderHome();
    for (const title of [
      "Every CV becomes a set of checkable claims.",
      "Specialist agents score each section against your rubric.",
      "Claims are checked against the evidence candidates link.",
      "Names never reach the model.",
      "Ranked with honest uncertainty.",
      "A person makes every decision.",
    ]) {
      expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    }
    expect(container.querySelector("#fairness")).not.toBeNull();
    expect(container.querySelector("#how-it-works")).not.toBeNull();
  });

  it("lists the same six steps as stacked cards for narrow screens", () => {
    const { container } = renderHome();
    const cards = container.querySelectorAll("#how-it-works ol > li");
    expect(Array.from(cards).map((li) => li.querySelector("p")?.textContent?.replace(/^\d+/, ""))).toEqual([
      "Parse",
      "Assess",
      "Verify",
      "Blind",
      "Rank",
      "Decide",
    ]);
  });

  it("states the measured numbers it can back with the evaluation", () => {
    renderHome();
    const proof = screen.getByRole("region", { name: /Numbers from our own evaluation/ });
    expect(within(proof).getByText("0.94")).toBeInTheDocument();
    expect(within(proof).getByText("0.88")).toBeInTheDocument();
    expect(within(proof).getByText("5/5")).toBeInTheDocument();
    expect(within(proof).getByText("100%")).toBeInTheDocument();
    expect(within(proof).getByText("168 of 168 name and pronoun variants")).toBeInTheDocument();
    // Claims the evaluation README does not state are not shown as measured.
    expect(within(proof).queryByText(/external AI APIs/)).toBeNull();
  });

  it("points Book a demo at an email to the project owner", () => {
    renderHome();
    const demo = screen.getAllByRole("link", { name: "Book a demo" })[0];
    expect(demo).toHaveAttribute("href", "mailto:mmusab.bese23seecs@seecs.edu.pk");
    expect(demo).not.toHaveAttribute("target");
  });

  it("has a skip link, a sign-in link and footer links that open the project documents", () => {
    renderHome();
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main");
    expect(screen.getAllByRole("link", { name: "Sign in" })[0]).toHaveAttribute("href", "/login");
    const footer = screen.getByRole("navigation", { name: "Footer" });
    const privacy = within(footer).getByRole("link", { name: /Privacy/ });
    expect(privacy.getAttribute("href")).toMatch(/^https:\/\/github\.com\/.*docs\/privacy\.md$/);
    expect(privacy).toHaveAttribute("target", "_blank");
    expect(privacy).toHaveAttribute("rel", expect.stringContaining("noopener"));
  });

  it("hides the decorative illustrations from assistive technology", () => {
    const { container } = renderHome();
    const hidden = container.querySelectorAll('[aria-hidden="true"]');
    expect(hidden.length).toBeGreaterThan(5);
  });
});
