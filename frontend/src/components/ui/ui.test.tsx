import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import {
  Badge,
  Button,
  Callout,
  Checkbox,
  CvUpload,
  DimensionScore,
  EvidenceItem,
  IconButton,
  Input,
  NavItem,
  ReasonModal,
  Segmented,
  SiteNav,
  TabPanel,
  Table,
  TableBody,
  TableCell,
  TableHeadCell,
  TableHeader,
  TableRow,
  Tabs,
  Toggle,
  VerdictBadge,
  cvProblem,
  initials,
} from ".";

const wrap = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("Button", () => {
  it("is busy and disabled while loading", () => {
    render(<Button loading>Save</Button>);
    const b = screen.getByRole("button", { name: "Save" });
    expect(b).toBeDisabled();
    expect(b).toHaveAttribute("aria-busy", "true");
  });

  it("calls onClick when enabled and not when disabled", async () => {
    const onClick = vi.fn();
    const { rerender } = render(<Button onClick={onClick}>Go</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(onClick).toHaveBeenCalledTimes(1);
    rerender(
      <Button onClick={onClick} disabled>
        Go
      </Button>
    );
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("gives an icon button its accessible name", () => {
    render(<IconButton icon="more" aria-label="More actions" />);
    expect(screen.getByRole("button", { name: "More actions" })).toBeInTheDocument();
  });
});

describe("Badge and verdicts", () => {
  it("shows Unverifiable as neutral, never danger", () => {
    render(<VerdictBadge verdict="unverifiable" />);
    const el = screen.getByText("Unverifiable");
    expect(el.className).toContain("tint-neutral");
    expect(el.className).not.toContain("danger");
  });

  it("shows Contradicted as danger", () => {
    render(<VerdictBadge verdict="contradicted" />);
    expect(screen.getByText("Contradicted").className).toContain("tint-danger");
  });

  it("can hide the dot", () => {
    const { container } = render(<Badge noDot>Plain</Badge>);
    expect(container.querySelector("span > span")).toBeNull();
  });
});

describe("Input", () => {
  it("links the label, helper and error to the field", () => {
    render(<Input label="Email" helper="We send your link here." error="Enter a valid email." />);
    const field = screen.getByLabelText("Email");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a valid email.");
    expect(field.getAttribute("aria-describedby")).toBeTruthy();
  });

  it("disables the field", () => {
    render(<Input label="Locked" disabled />);
    expect(screen.getByLabelText("Locked")).toBeDisabled();
  });
});

describe("Checkbox", () => {
  it("toggles with a click on the label", async () => {
    render(<Checkbox label="I agree" />);
    const box = screen.getByLabelText("I agree");
    expect(box).not.toBeChecked();
    await userEvent.click(screen.getByText("I agree"));
    expect(box).toBeChecked();
  });
});

describe("Toggle and Segmented", () => {
  it("toggle reports the new value and exposes switch semantics", async () => {
    const onChange = vi.fn();
    render(<Toggle checked={false} onChange={onChange} label="Notify me" />);
    const sw = screen.getByRole("switch", { name: "Notify me" });
    expect(sw).toHaveAttribute("aria-checked", "false");
    await userEvent.click(sw);
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("segmented moves the choice with the arrow keys", async () => {
    function Demo() {
      const [v, setV] = useState("a");
      return (
        <Segmented
          aria-label="Range"
          value={v}
          onChange={setV}
          options={[
            { value: "a", label: "A" },
            { value: "b", label: "B" },
          ]}
        />
      );
    }
    render(<Demo />);
    screen.getByRole("radio", { name: "A" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("radio", { name: "B" })).toHaveAttribute("aria-checked", "true");
  });
});

describe("Tabs", () => {
  it("selects with the keyboard and shows only the active panel", async () => {
    function Demo() {
      const [t, setT] = useState("one");
      const tabs = [
        { id: "one", label: "One" },
        { id: "two", label: "Two" },
      ];
      return (
        <>
          <Tabs aria-label="Sections" idBase="t" tabs={tabs} value={t} onChange={setT} />
          {tabs.map((x) => (
            <TabPanel key={x.id} idBase="t" id={x.id} active={x.id === t}>
              Content {x.label}
            </TabPanel>
          ))}
        </>
      );
    }
    render(<Demo />);
    expect(screen.getByText("Content One")).toBeVisible();
    screen.getByRole("tab", { name: "One" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Two" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Content Two")).toBeVisible();
    expect(screen.queryByText("Content One")).toBeNull();
  });
});

describe("DimensionScore", () => {
  it("describes the level to screen readers", () => {
    render(<DimensionScore dimension="Python" level={4} />);
    expect(screen.getByRole("img", { name: "Level 4 of 5" })).toBeInTheDocument();
  });

  it("says Insufficient evidence instead of a low score when there is no level", () => {
    render(<DimensionScore dimension="Cloud" level={null} />);
    expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Level/ })).toBeNull();
  });
});

describe("EvidenceItem", () => {
  it("opens web sources in a new tab and says so", () => {
    render(<EvidenceItem source="github.com/x/y" href="https://github.com/x/y" detail="Owner" verdict="supported" />);
    const link = screen.getByRole("link", { name: /github.com\/x\/y/ });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(link).toHaveTextContent("opens in a new tab");
  });

  it("truncates the source and detail by default and wraps them when asked", () => {
    const { rerender } = render(<EvidenceItem source="github.com/x/y" detail="A long detail" verdict="supported" />);
    expect(screen.getByText("A long detail").className).toContain("truncate");
    rerender(<EvidenceItem wrap source="github.com/x/y" detail="A long detail" verdict="supported" />);
    expect(screen.getByText("A long detail").className).not.toContain("truncate");
    expect(screen.getByText("github.com/x/y").className).not.toContain("truncate");
  });
});

describe("Callout", () => {
  it("renders the title and body", () => {
    render(
      <Callout tone="fairness" title="Blind review">
        Identity stays hidden.
      </Callout>
    );
    expect(screen.getByText("Blind review")).toBeInTheDocument();
    expect(screen.getByText("Identity stays hidden.")).toBeInTheDocument();
  });
});

describe("CvUpload", () => {
  it("rejects a file that is neither PDF nor Word, and a file over the limit", () => {
    expect(cvProblem(new File(["x"], "cv.doc", { type: "application/msword" }))).toMatch(/PDF/);
    expect(cvProblem(new File(["x"], "cv.docx", { type: "" }))).toBeNull();
    expect(cvProblem(new File(["x"], "scan.JPG", { type: "" }))).toBeNull();
    expect(cvProblem(new File(["x"], "scan.png", { type: "image/png" }))).toBeNull();
    const big = new File([new Uint8Array(6 * 1024 * 1024)], "cv.pdf", { type: "application/pdf" });
    expect(cvProblem(big)).toMatch(/larger/);
    expect(cvProblem(new File(["x"], "cv.pdf", { type: "application/pdf" }))).toBeNull();
  });

  it("shows the problem and does not pass a bad file on", async () => {
    const onChange = vi.fn();
    render(<CvUpload file={null} onChange={onChange} />);
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    await userEvent.upload(input, new File(["x"], "notes.txt", { type: "text/plain" }), { applyAccept: false });
    expect(screen.getByRole("alert")).toHaveTextContent("Only PDF, Word (.docx) and image (PNG, JPEG) files are accepted.");
    expect(onChange).not.toHaveBeenCalled();
  });

  it("passes a valid PDF on and reports progress", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<CvUpload file={null} onChange={onChange} />);
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    const pdf = new File(["%PDF"], "cv.pdf", { type: "application/pdf" });
    await userEvent.upload(input, pdf);
    expect(onChange).toHaveBeenCalledWith(pdf);
    rerender(<CvUpload file={pdf} onChange={onChange} progress={40} />);
    expect(screen.getByRole("progressbar", { name: "Upload progress" })).toHaveAttribute("aria-valuenow", "40");
  });
});

describe("ReasonModal", () => {
  const open = (props = {}) => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<ReasonModal open title="Reject" confirmLabel="Reject with reason" onConfirm={onConfirm} onCancel={onCancel} {...props} />);
    return { onConfirm, onCancel };
  };

  it("keeps the confirm button disabled until the reason is long enough", async () => {
    const { onConfirm } = open();
    const confirm = screen.getByRole("button", { name: "Reject with reason" });
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Reason"), "short");
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Reason"), " and now long enough");
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    expect(onConfirm).toHaveBeenCalledWith("short and now long enough");
  });

  it("does not count spaces toward the length", async () => {
    open();
    await userEvent.type(screen.getByLabelText("Reason"), "          ");
    expect(screen.getByRole("button", { name: "Reject with reason" })).toBeDisabled();
  });

  it("is a labelled modal dialog that focuses the reason field and closes on Escape", async () => {
    const { onCancel } = open();
    const dialog = screen.getByRole("dialog", { name: "Reject" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByLabelText("Reason")).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalled();
  });

  it("renders nothing when closed", () => {
    render(<ReasonModal open={false} title="Reject" confirmLabel="Go" onConfirm={() => undefined} onCancel={() => undefined} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("Navigation", () => {
  it("marks the current route and shows the count", () => {
    render(
      <MemoryRouter initialEntries={["/jobs"]}>
        <NavItem to="/jobs" label="Jobs" icon="briefcase" count={3} />
        <NavItem to="/activity" label="Activity" icon="activity" />
      </MemoryRouter>
    );
    expect(screen.getByRole("link", { name: /Jobs/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: /Activity/ })).not.toHaveAttribute("aria-current");
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("opens the mobile menu, closes it on Escape and returns focus to the button", async () => {
    wrap(
      <SiteNav
        links={[{ to: "/careers", label: "Careers" }]}
        signIn={{ to: "/login" }}
        cta={{ to: "/careers", label: "Book a demo" }}
      />
    );
    const toggle = screen.getByRole("button", { name: "Open menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Close menu" })).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("site-menu")).not.toBeNull();
    await userEvent.keyboard("{Escape}");
    expect(document.getElementById("site-menu")).toBeNull();
    expect(screen.getByRole("button", { name: "Open menu" })).toHaveFocus();
  });
});

describe("Table", () => {
  it("makes an activatable row reachable and operable by keyboard", async () => {
    const onActivate = vi.fn();
    render(
      <Table caption="Applications">
        <TableHeader>
          <TableHeadCell>Candidate</TableHeadCell>
        </TableHeader>
        <TableBody>
          <TableRow onActivate={onActivate} rowLabel="Open Candidate #1">
            <TableCell>Candidate #1</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    );
    expect(screen.getByRole("columnheader", { name: "Candidate" })).toBeInTheDocument();
    const row = screen.getByRole("row", { name: "Open Candidate #1" });
    row.focus();
    await userEvent.keyboard("{Enter}");
    expect(onActivate).toHaveBeenCalledTimes(1);
  });
});

describe("helpers", () => {
  it("builds initials from a name", () => {
    expect(initials("Sara Khan")).toBe("SK");
    expect(initials("ali")).toBe("A");
    expect(initials("  ")).toBe("?");
  });
});
