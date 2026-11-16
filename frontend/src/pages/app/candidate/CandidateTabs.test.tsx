import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { CandidatePanels } from "./CandidatePanels";
import { CandidateTabs } from "./CandidateTabs";
import { INTERVIEWER_TABS, STAFF_TABS, type TabDef, type TabId } from "./constants";

function Harness({ tabs, start }: { tabs: readonly TabDef[]; start: TabId }) {
  const [tab, setTab] = useState<TabId>(start);
  return (
    <>
      <CandidateTabs tabs={tabs} value={tab} onChange={setTab} idBase="c" />
      <CandidatePanels tabs={tabs} active={tab} idBase="c" render={(id) => <p>Body of {id}</p>} />
    </>
  );
}

describe("tab strip semantics", () => {
  it("is a labelled tablist of tabs, one selected, each controlling its own panel", () => {
    render(<Harness tabs={STAFF_TABS} start="overview" />);
    expect(screen.getByRole("tablist", { name: "Candidate sections" })).toBeInTheDocument();
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(8);
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(tabs.filter((t) => t.getAttribute("aria-selected") === "true")).toHaveLength(1);
    for (const tab of tabs) {
      const panel = document.getElementById(tab.getAttribute("aria-controls") ?? "");
      expect(panel, tab.textContent ?? "").not.toBeNull();
      expect(panel).toHaveAttribute("role", "tabpanel");
      expect(panel).toHaveAttribute("aria-labelledby", tab.id);
    }
  });

  it("shows only the selected panel's content", () => {
    render(<Harness tabs={STAFF_TABS} start="notes" />);
    expect(screen.getByRole("tabpanel", { name: "Notes" })).toHaveTextContent("Body of notes");
    expect(screen.queryByText("Body of overview")).not.toBeInTheDocument();
  });

  it("only the selected tab is in the tab order", () => {
    render(<Harness tabs={STAFF_TABS} start="assessment" />);
    expect(screen.getByRole("tab", { name: "Assessment" })).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("tabindex", "-1");
  });

  it("switches with the mouse", async () => {
    render(<Harness tabs={STAFF_TABS} start="overview" />);
    await userEvent.setup().click(screen.getByRole("tab", { name: "Verification" }));
    expect(screen.getByRole("tab", { name: "Verification" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Body of verification")).toBeInTheDocument();
  });

  it("moves with the arrow keys, Home and End, and wraps at the ends", async () => {
    const user = userEvent.setup();
    render(<Harness tabs={INTERVIEWER_TABS} start="assessment" />);
    screen.getByRole("tab", { name: "Assessment" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Verification" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Verification" })).toHaveFocus();
    await user.keyboard("{End}");
    expect(screen.getByRole("tab", { name: "Notes" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Assessment" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "Notes" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{Home}");
    expect(screen.getByRole("tab", { name: "Assessment" })).toHaveAttribute("aria-selected", "true");
  });
});
