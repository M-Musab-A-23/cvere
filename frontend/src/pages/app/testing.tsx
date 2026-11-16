// Test helpers for the workspace pages: a signed-in user of a role, a router at a path and the
// toast provider, as AppLayout gives them in the app.
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { vi } from "vitest";
import * as auth from "../../auth/AuthContext.jsx";
import { ToastProvider } from "../../components/ui/Toast";

export type Role = "admin" | "recruiter" | "interviewer";

export function signInAs(role: Role, extra: Partial<{ id: number; full_name: string }> = {}) {
  vi.spyOn(auth, "useAuth").mockReturnValue({
    user: { id: extra.id ?? 1, email: `${role}@example.com`, full_name: extra.full_name ?? "Sam Staff", role, is_active: true, must_change_password: false },
    loading: false,
    expired: false,
    login: vi.fn(),
    logout: vi.fn(),
    refresh: vi.fn(),
  } as ReturnType<typeof auth.useAuth>);
}

/** Shows the current address, so a test can read the URL the page set. */
export function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{`${pathname}${search}`}</output>;
}

/** Renders a page at a path, with `pattern` as its route. */
export function renderPage(ui: ReactElement, { path, pattern = path }: { path: string; pattern?: string }) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes>
          <Route
            path={pattern}
            element={
              <>
                {ui}
                <Where />
              </>
            }
          />
          <Route path="*" element={<Where />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>
  );
}
