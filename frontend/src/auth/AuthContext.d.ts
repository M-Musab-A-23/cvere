import type { ReactNode } from "react";

export type AuthUser = {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  must_change_password: boolean;
};

export const STAFF: string[];
export function homeFor(user: AuthUser | null | undefined): string;
export function useAuth(): {
  user: AuthUser | null;
  loading: boolean;
  expired: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
};
export function AuthProvider(props: { children?: ReactNode }): JSX.Element;
export function RequireAuth(props: { roles?: string[]; children?: ReactNode }): JSX.Element;
