import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import { useIdentity } from "./useIdentity";

afterEach(() => vi.restoreAllMocks());

const JANE = { name: "Jane Doe", email: "jane@example.com", phone: null };

describe("useIdentity", () => {
  it("starts blind and does not call the server", () => {
    const reveal = vi.spyOn(api, "revealIdentity");
    const { result } = renderHook(() => useIdentity("7"));
    expect(result.current.identity).toBeNull();
    expect(reveal).not.toHaveBeenCalled();
  });

  it("reveals through the server, which records the request, then hides again", async () => {
    const reveal = vi.spyOn(api, "revealIdentity").mockResolvedValue(JANE);
    const { result } = renderHook(() => useIdentity("7"));
    await act(() => result.current.reveal());
    expect(reveal).toHaveBeenCalledWith("7");
    expect(result.current.identity).toEqual(JANE);
    act(() => result.current.hide());
    expect(result.current.identity).toBeNull();
  });

  it("is busy while the request runs", async () => {
    let finish: (value: typeof JANE) => void = () => undefined;
    vi.spyOn(api, "revealIdentity").mockReturnValue(new Promise((resolve) => (finish = resolve)));
    const { result } = renderHook(() => useIdentity("7"));
    act(() => void result.current.reveal());
    await waitFor(() => expect(result.current.busy).toBe(true));
    await act(async () => finish(JANE));
    expect(result.current.busy).toBe(false);
  });

  it("keeps the person blind and reports the server's message when the request fails", async () => {
    vi.spyOn(api, "revealIdentity").mockRejectedValue(new ApiError("Forbidden", 403));
    const { result } = renderHook(() => useIdentity("7"));
    await act(() => result.current.reveal());
    expect(result.current.identity).toBeNull();
    expect(result.current.error).toBe("Forbidden");
    expect(result.current.busy).toBe(false);
  });

  it("goes back to blind when the page moves to another candidate", async () => {
    vi.spyOn(api, "revealIdentity").mockResolvedValue(JANE);
    const { result, rerender } = renderHook(({ id }) => useIdentity(id), { initialProps: { id: "7" } });
    await act(() => result.current.reveal());
    expect(result.current.identity).toEqual(JANE);
    rerender({ id: "8" });
    expect(result.current.identity).toBeNull();
  });
});
