import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { CvTab } from "./CvTab";
import { groupBySection } from "./sections";
import type { Application } from "../types";

const claim = (claim_id: string, section: string, kind: string, text: string) => ({
  claim_id,
  section,
  kind,
  text,
  verdict: null,
  results: [],
});

const CLAIMS = [
  claim("edu-0", "education", "education", "BSc Computer Science, NUST."),
  claim("exp-0", "experience", "experience", "Backend engineer at Acme."),
  claim("proj-1", "projects", "project", "Built a project called Shop."),
  claim("skill-go", "skills", "skill", "Lists the skill Go."),
  claim("cert-0", "credentials", "certification", "Holds a cloud certificate."),
  claim("link-github", "credentials", "link", "The CV lists a GitHub link: github.com/jane."),
];

const app = (extra: Partial<Application> = {}): Application => ({
  id: 7,
  job_id: 3,
  stage: "screened",
  created_at: null,
  parse_status: "parsed",
  parse_error: null,
  job_status: "open",
  job_kind: null,
  queue_position: null,
  ...extra,
});

function show(props: Partial<React.ComponentProps<typeof CvTab>> = {}) {
  return render(
    <MemoryRouter>
      <CvTab applicationId="7" application={app()} identity={null} onShowIdentity={() => undefined} busy={false} {...props} />
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "verification").mockResolvedValue({ status: "done", claims: CLAIMS } as never);
});
afterEach(() => vi.restoreAllMocks());

describe("groupBySection", () => {
  it("orders the sections and moves links out of credentials", () => {
    const groups = groupBySection(CLAIMS as never);
    expect(groups.map((g) => g.id)).toEqual(["education", "experience", "projects", "skills", "credentials", "links"]);
    expect(groups.find((g) => g.id === "credentials")?.claims.map((c) => c.claim_id)).toEqual(["cert-0"]);
  });

  it("leaves out a section with no claims", () => {
    expect(groupBySection(CLAIMS.slice(0, 2) as never).map((g) => g.id)).toEqual(["education", "experience"]);
  });
});

describe("CvTab", () => {
  it("shows a card per section with each claim ID in upper case", async () => {
    show();
    const experience = await screen.findByRole("region", { name: "Experience" });
    expect(within(experience).getByText("EXP-0")).toBeInTheDocument();
    expect(within(experience).getByText("Backend engineer at Acme.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Links" })).toBeInTheDocument();
  });

  it("hides the original CV and the name until the identity is shown", async () => {
    const onShow = vi.fn();
    show({ onShowIdentity: onShow });
    await screen.findByRole("region", { name: "Education" });
    expect(screen.queryByTitle("Original CV")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show identity" }));
    expect(onShow).toHaveBeenCalled();
  });

  it("opens the original CV from the same endpoint once the identity is shown", async () => {
    show({ identity: { name: "Jane Doe", email: "j@example.com", phone: "" } });
    const frame = await screen.findByTitle("Original CV");
    expect(frame).toHaveAttribute("src", "/api/applications/7/cv");
    expect(screen.getByRole("link", { name: /Open in a new tab/ })).toHaveAttribute("href", "/api/applications/7/cv");
  });

  it("asks for no CV passage while the candidate is blinded", async () => {
    const spy = vi.spyOn(api, "cvPassages");
    show();
    await screen.findByRole("region", { name: "Experience" });
    expect(spy).not.toHaveBeenCalled();
    expect(screen.queryByText("Show in CV")).not.toBeInTheDocument();
  });

  it("shows each claim's passage highlighted in the CV once the identity is shown", async () => {
    vi.spyOn(api, "cvPassages").mockResolvedValue({
      passages: { "exp-0": { page: 2, before: "EXPERIENCE ", text: "Backend Engineer, Acme, 2020 - 2022", after: " Built APIs." } },
    } as never);
    show({ identity: { name: "Jane Doe", email: "j@example.com", phone: "" } });
    const experience = await screen.findByRole("region", { name: "Experience" });
    const passage = await within(experience).findByText("Backend Engineer, Acme, 2020 - 2022");
    expect(passage.tagName).toBe("MARK");
    expect(within(experience).getByText("Show in CV")).toBeInTheDocument();
    expect(within(experience).getByRole("link", { name: "Open page 2 of the CV" })).toHaveAttribute(
      "href",
      "/api/applications/7/cv#page=2"
    );
  });

  it("offers a Word CV as a download instead of embedding it", async () => {
    show({ application: app({ cv_format: "docx" }), identity: { name: "Jane Doe", email: "j@example.com", phone: "" } });
    const link = await screen.findByRole("link", { name: /Download the Word file/ });
    expect(link).toHaveAttribute("href", "/api/applications/7/cv");
    expect(screen.queryByTitle("Original CV")).not.toBeInTheDocument();
  });

  it("warns when the CV could not be read in full", async () => {
    show({ application: app({ parse_status: "partial", parse_error: "The PDF has no text layer." }) });
    expect(await screen.findByText("Some of this CV could not be read")).toBeInTheDocument();
    expect(screen.getByText("The PDF has no text layer.")).toBeInTheDocument();
  });

  it("shows no warning for a CV that was read", async () => {
    show();
    await screen.findByRole("region", { name: "Education" });
    expect(screen.queryByText("Some of this CV could not be read")).not.toBeInTheDocument();
  });

  it("says so when there are no claims yet", async () => {
    vi.spyOn(api, "verification").mockResolvedValue({ status: "none" } as never);
    show();
    expect(await screen.findByText("No claims yet")).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "verification").mockRejectedValueOnce(new Error("Boom"));
    show();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockResolvedValue({ status: "done", claims: CLAIMS } as never);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("region", { name: "Education" })).toBeInTheDocument());
  });
});
