import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { useCandidateTab } from "./useCandidateTab";

function setup(staff: boolean, entry: string) {
  let at = "";
  const Where = () => {
    const l = useLocation();
    at = l.pathname + l.search;
    return null;
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <MemoryRouter initialEntries={[entry]}>
      <Where />
      {children}
    </MemoryRouter>
  );
  return { hook: renderHook(() => useCandidateTab(staff), { wrapper }), at: () => at };
}

describe("useCandidateTab", () => {
  it("reads the tab from the address", () => {
    expect(setup(true, "/app/candidates/7?tab=verification").hook.result.current.tab).toBe("verification");
  });

  it("falls back to the first tab of the role", () => {
    expect(setup(true, "/app/candidates/7").hook.result.current.tab).toBe("overview");
    expect(setup(true, "/app/candidates/7?tab=zzz").hook.result.current.tab).toBe("overview");
    expect(setup(false, "/app/candidates/7").hook.result.current.tab).toBe("assessment");
  });

  it("gives an interviewer the first tab when the address names a staff tab", () => {
    expect(setup(false, "/app/candidates/7?tab=decision").hook.result.current.tab).toBe("assessment");
  });

  it("writes the choice to the address, and leaves it out for the first tab", () => {
    const { hook, at } = setup(true, "/app/candidates/7");
    act(() => hook.result.current.select("notes"));
    expect(at()).toBe("/app/candidates/7?tab=notes");
    act(() => hook.result.current.select("overview"));
    expect(at()).toBe("/app/candidates/7");
  });

  it("keeps the raw value so J and K can carry it to the next candidate", () => {
    expect(setup(true, "/app/candidates/7?tab=notes").hook.result.current.raw).toBe("notes");
    expect(setup(true, "/app/candidates/7").hook.result.current.raw).toBeNull();
  });
});
