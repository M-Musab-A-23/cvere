import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { QueueCallout } from "./QueueCallout";
import type { Application, Assessment } from "./types";

const app = (extra: Partial<Application> = {}) => ({ id: 7, job_id: 1, parse_status: "parsed", stage: "screened", ...extra }) as Application;
const assessment = (status: Assessment["status"], extra: Partial<Assessment> = {}) => ({ status, ...extra }) as Assessment;

describe("QueueCallout", () => {
  it("says the CV is being parsed, with its place in the queue", () => {
    render(
      <QueueCallout application={app({ parse_status: "pending", job_status: "queued", job_kind: "parse", queue_position: 3 })} assessment={assessment("none")} parsePending running={false} elapsed={0} />
    );
    expect(screen.getByRole("status")).toHaveTextContent("The CV is still being parsed");
    expect(screen.getByRole("status")).toHaveTextContent("Queued, position 3");
    expect(screen.queryByText("Not assessed yet")).not.toBeInTheDocument();
  });

  it("shows a queued assessment with its position and the elapsed time", () => {
    render(
      <QueueCallout application={app({ job_status: "queued", job_kind: "assess", queue_position: 2 })} assessment={assessment("pending")} parsePending={false} running elapsed={65} />
    );
    expect(screen.getByText("Assessment queued")).toBeInTheDocument();
    expect(screen.getByTestId("elapsed")).toHaveTextContent("1:05 elapsed");
    expect(screen.getByRole("status")).toHaveTextContent("Queued, position 2");
  });

  it("shows a running assessment", () => {
    render(<QueueCallout application={app({ job_status: "running", job_kind: "assess" })} assessment={assessment("running")} parsePending={false} running elapsed={9} />);
    expect(screen.getByText("Assessment running")).toBeInTheDocument();
    expect(screen.getByTestId("elapsed")).toHaveTextContent("0:09 elapsed");
  });

  it("reports a failed assessment with the server's error as an alert", () => {
    render(<QueueCallout application={app()} assessment={assessment("failed", { error: "The model timed out" })} parsePending={false} running={false} elapsed={0} />);
    expect(screen.getByRole("alert")).toHaveTextContent("The model timed out");
  });

  it("says when nothing has been assessed yet", () => {
    render(<QueueCallout application={app()} assessment={assessment("none")} parsePending={false} running={false} elapsed={0} />);
    expect(screen.getByText("Not assessed yet")).toBeInTheDocument();
  });

  it("shows nothing for a finished assessment", () => {
    const { container } = render(<QueueCallout application={app()} assessment={assessment("done")} parsePending={false} running={false} elapsed={0} />);
    expect(container).toBeEmptyDOMElement();
  });
});
