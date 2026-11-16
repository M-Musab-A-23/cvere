import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../../api.js";
import { renderWithApp } from "../decision/testUtils";
import { NotesTab } from "./NotesTab";

const note = (id: number, body: string, extra = {}) => ({
  id,
  application_id: 7,
  author_id: 1,
  author_name: "Rae Recruiter",
  body,
  visibility: "team",
  created_at: "2026-11-16T09:00:00",
  edited_at: null,
  can_edit: true,
  can_delete: true,
  ...extra,
});

afterEach(() => vi.restoreAllMocks());

describe("NotesTab", () => {
  it("lists notes with the author, a relative time with the exact time on hover, and line breaks kept", async () => {
    vi.spyOn(api, "notes").mockResolvedValue([note(2, "First line\nSecond line")] as never);
    renderWithApp(<NotesTab applicationId="7" />);
    const item = await screen.findByTestId("note-2");
    expect(within(item).getByText("Rae Recruiter")).toBeInTheDocument();
    const time = item.querySelector("time");
    expect(time).toHaveAttribute("title");
    expect(time?.getAttribute("title")).not.toBe("");
    const body = within(item).getByText(/First line/);
    expect(body.textContent).toBe("First line\nSecond line");
    expect(body.className).toMatch(/whitespace-pre-line/);
  });

  it("says there are no notes yet", async () => {
    vi.spyOn(api, "notes").mockResolvedValue([] as never);
    renderWithApp(<NotesTab applicationId="7" />);
    expect(await screen.findByText("No notes yet")).toBeInTheDocument();
  });

  it("adds a note: it appears at the top, the composer clears and a toast confirms", async () => {
    const spy = vi.spyOn(api, "notes").mockResolvedValue([note(1, "Older note")] as never);
    vi.spyOn(api, "addNote").mockResolvedValue(note(2, "Asked about the payments API") as never);
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithApp(<NotesTab applicationId="7" onChange={onChange} />);
    const box = await screen.findByLabelText("Add a note");
    await user.type(box, "Asked about the payments API");
    spy.mockResolvedValue([note(2, "Asked about the payments API"), note(1, "Older note")] as never);
    await user.click(screen.getByRole("button", { name: "Add note" }));
    await waitFor(() => expect(api.addNote).toHaveBeenCalledWith("7", "Asked about the payments API"));
    expect(await screen.findByText("Note added")).toBeInTheDocument();
    await waitFor(() => expect(box).toHaveValue(""));
    const list = screen.getByRole("list", { name: "Notes, newest first" });
    await waitFor(() => expect(within(list).getAllByRole("listitem")[0]).toHaveTextContent("Asked about the payments API"));
    expect(onChange).toHaveBeenCalled();
  });

  it("counts the characters left against the server's limit and cannot add an empty note", async () => {
    vi.spyOn(api, "notes").mockResolvedValue([] as never);
    const user = userEvent.setup();
    renderWithApp(<NotesTab applicationId="7" />);
    expect(await screen.findByText("2000 characters left")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add note" })).toBeDisabled();
    await user.type(screen.getByLabelText("Add a note"), "Hello");
    expect(screen.getByText("1995 characters left")).toBeInTheDocument();
    expect(screen.getByLabelText("Add a note")).toHaveAttribute("maxLength", "2000");
  });

  it("keeps the note in the composer when the server refuses it", async () => {
    vi.spyOn(api, "notes").mockResolvedValue([] as never);
    vi.spyOn(api, "addNote").mockRejectedValue(new Error("A note cannot be empty"));
    const user = userEvent.setup();
    renderWithApp(<NotesTab applicationId="7" />);
    const box = await screen.findByLabelText("Add a note");
    await user.type(box, "Draft");
    await user.click(screen.getByRole("button", { name: "Add note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A note cannot be empty");
    expect(box).toHaveValue("Draft");
  });

  it("offers edit and delete only where the server allows them", async () => {
    vi.spyOn(api, "notes").mockResolvedValue([
      note(1, "Mine"),
      note(2, "Someone else's", { can_edit: false, can_delete: false, author_name: "Ira Interviewer" }),
    ] as never);
    renderWithApp(<NotesTab applicationId="7" />);
    const mine = await screen.findByTestId("note-1");
    expect(within(mine).getByRole("button", { name: "Edit" })).toBeInTheDocument();
    const theirs = screen.getByTestId("note-2");
    expect(within(theirs).queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(within(theirs).queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("edits a note and asks before deleting one", async () => {
    vi.spyOn(api, "notes").mockResolvedValue([note(1, "Mine")] as never);
    vi.spyOn(api, "editNote").mockResolvedValue({} as never);
    vi.spyOn(api, "deleteNote").mockResolvedValue({} as never);
    const user = userEvent.setup();
    renderWithApp(<NotesTab applicationId="7" />);
    const item = await screen.findByTestId("note-1");
    await user.click(within(item).getByRole("button", { name: "Edit" }));
    const editBox = within(item).getByLabelText("Edit note");
    await user.clear(editBox);
    await user.type(editBox, "Mine, edited");
    await user.click(within(item).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(api.editNote).toHaveBeenCalledWith("7", 1, "Mine, edited"));

    await user.click(await within(screen.getByTestId("note-1")).findByRole("button", { name: "Delete" }));
    expect(api.deleteNote).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));
    await waitFor(() => expect(api.deleteNote).toHaveBeenCalledWith("7", 1));
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "notes").mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    renderWithApp(<NotesTab applicationId="7" />);
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockResolvedValue([] as never);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No notes yet")).toBeInTheDocument();
  });
});
