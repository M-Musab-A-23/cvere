import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import ApplyForm from "./ApplyForm";

vi.mock("../../api.js", () => ({
  api: { publicJob: vi.fn(), apply: vi.fn() },
  ApiError: class extends Error {},
}));

function Landing() {
  return <pre data-testid="landing">{JSON.stringify(useLocation().state)}</pre>;
}

function renderForm() {
  return render(
    <MemoryRouter initialEntries={["/careers/7/apply"]}>
      <Routes>
        <Route path="/careers/:jobId/apply" element={<ApplyForm />} />
        <Route path="/application/submitted" element={<Landing />} />
      </Routes>
    </MemoryRouter>
  );
}

const pdf = (size = 1000, name = "cv.pdf", type = "application/pdf") => {
  const file = new File(["x"], name, { type });
  Object.defineProperty(file, "size", { value: size });
  return file;
};

async function fill(user, { name = "Jane Doe", email = "jane@example.com", file = pdf(), consent = true } = {}) {
  if (name) await user.type(screen.getByLabelText(/full name/i), name);
  if (email) await user.type(screen.getByLabelText(/^email/i), email);
  if (file) await user.upload(screen.getByLabelText(/drop your cv/i), file);
  if (consent) await user.click(screen.getByRole("checkbox"));
}

const submit = (user) => user.click(screen.getByRole("button", { name: /submit application/i }));

describe("ApplyForm", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.publicJob.mockResolvedValue({ id: 7, title: "Backend Engineer" });
  });

  it("tells the candidate that the public links they give may be checked", async () => {
    renderForm();
    await screen.findByText(/Backend Engineer/);
    expect(
      screen.getByText(
        "We may check the public links you provide (for example your GitHub profile or certificate pages) to confirm what you list."
      )
    ).toBeInTheDocument();
  });

  it("says how long the data is kept and what the candidate can do with it", async () => {
    api.publicJob.mockResolvedValue({ id: 7, title: "Backend Engineer", retention_days: 120 });
    renderForm();
    await screen.findByText(/Backend Engineer/);
    expect(screen.getByText(/until 120 days after this role closes, and then remove them/)).toBeInTheDocument();
    expect(screen.getByText(/download a copy of your data, and you can delete\s+your application whenever you wish/)).toBeInTheDocument();
  });

  it("flags every missing required field and does not call the API", async () => {
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await submit(user);

    expect(screen.getByText("Enter your full name.")).toBeInTheDocument();
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Attach your CV as a PDF, Word file or image.")).toBeInTheDocument();
    expect(screen.getByText("You need to agree before you can apply.")).toBeInTheDocument();
    expect(api.apply).not.toHaveBeenCalled();
  });

  it("links each error to its field with aria-describedby", async () => {
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await submit(user);
    const field = screen.getByLabelText(/full name/i);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(document.getElementById(field.getAttribute("aria-describedby"))).toHaveTextContent(
      "Enter your full name."
    );
  });

  it("rejects a badly formed email", async () => {
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user, { email: "not-an-email" });
    await submit(user);
    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(api.apply).not.toHaveBeenCalled();
  });

  it("rejects a bad link", async () => {
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user);
    await user.type(screen.getByLabelText(/github/i), "not a url");
    await submit(user);
    expect(screen.getByText(/valid GitHub web address/)).toBeInTheDocument();
  });

  it("rejects a file that is not a PDF, Word file or image", async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user, { file: pdf(1000, "cv.txt", "text/plain") });
    await submit(user);
    expect(
      screen.getByText("Only PDF, Word (.docx) and image (PNG, JPEG) files are accepted."),
    ).toBeInTheDocument();
    expect(api.apply).not.toHaveBeenCalled();
  });

  it.each([
    ["cv.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
    ["cv.jpg", "image/jpeg"],
  ])("sends a %s CV, as the server accepts it", async (name, type) => {
    api.apply.mockReturnValue(new Promise(() => {}));
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user, { file: pdf(1000, name, type) });
    await submit(user);
    expect(api.apply).toHaveBeenCalledTimes(1);
    expect(api.apply.mock.calls[0][1].get("cv").name).toBe(name);
  });

  it("rejects a PDF over 5 MB", async () => {
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user, { file: pdf(5 * 1024 * 1024 + 1) });
    await submit(user);
    expect(screen.getByText("The file is larger than 5 MB.")).toBeInTheDocument();
    expect(api.apply).not.toHaveBeenCalled();
  });

  it("promises a human review of a decision, as the status page offers it", async () => {
    renderForm();
    expect(await screen.findByText(/ask for a person to\s+review that decision/)).toBeInTheDocument();
    expect(screen.queryByText(/at any time/)).not.toBeInTheDocument();
  });

  it("requires the consent box", async () => {
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user, { consent: false });
    await submit(user);
    expect(screen.getByText("You need to agree before you can apply.")).toBeInTheDocument();
    expect(api.apply).not.toHaveBeenCalled();
  });

  it("submits once and navigates to the submitted page with the token", async () => {
    let resolve;
    api.apply.mockReturnValue(new Promise((r) => (resolve = r)));
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user);
    await user.type(screen.getByLabelText(/github/i), "github.com/jane");

    await submit(user);
    const button = screen.getByRole("button", { name: /submitting/i });
    expect(button).toBeDisabled();
    await user.click(button); // double submit is ignored
    expect(api.apply).toHaveBeenCalledTimes(1);

    const [jobId, body] = api.apply.mock.calls[0];
    expect(jobId).toBe("7");
    expect(body.get("full_name")).toBe("Jane Doe");
    expect(body.get("email")).toBe("jane@example.com");
    expect(body.get("consent")).toBe("true");
    expect(body.get("github_url")).toBe("github.com/jane");
    expect(body.get("cv")).toBeInstanceOf(File);

    resolve({ status_token: "tok123", reference: "CV-000001" });
    const landing = await screen.findByTestId("landing");
    expect(JSON.parse(landing.textContent)).toMatchObject({
      token: "tok123",
      reference: "CV-000001",
      jobTitle: "Backend Engineer",
    });
    expect(JSON.stringify(localStorage)).not.toContain("tok123");
  });

  it("shows the server's message when the application is rejected", async () => {
    api.apply.mockRejectedValue(new Error("An application from this email address already exists for this job"));
    const user = userEvent.setup();
    renderForm();
    await screen.findByText(/Backend Engineer/);
    await fill(user);
    await submit(user);
    expect(await screen.findByText(/already exists for this job/)).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /submit application/i })).toBeEnabled()
    );
  });
});
