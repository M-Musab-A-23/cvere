// Client-side checks for the two auth forms. The server stays the authority: a sign-in is only
// ever answered with one fixed message, so these checks never say whether an account exists.

export const MAX_EMAIL = 320;
export const MAX_PASSWORD = 1000;
export const MAX_NAME = 200;

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function isValidEmail(value: string): boolean {
  return EMAIL_RE.test(value.trim());
}

export type FieldErrors<K extends string> = Partial<Record<K, string>>;

function emailError(value: string): string | undefined {
  const email = value.trim();
  if (!email) return "Enter your work email.";
  if (email.length > MAX_EMAIL) return "That email address is too long.";
  if (!isValidEmail(email)) return "Enter a valid email address.";
  return undefined;
}

export function validateSignIn(values: { email: string; password: string }): FieldErrors<"email" | "password"> {
  const errors: FieldErrors<"email" | "password"> = {};
  const email = emailError(values.email);
  if (email) errors.email = email;
  if (!values.password) errors.password = "Enter your password.";
  else if (values.password.length > MAX_PASSWORD) errors.password = "That password is too long.";
  return errors;
}

export function validateAccessRequest(values: { name: string; email: string }): FieldErrors<"name" | "email"> {
  const errors: FieldErrors<"name" | "email"> = {};
  const name = values.name.trim();
  if (!name) errors.name = "Enter your full name.";
  else if (name.length > MAX_NAME) errors.name = "That name is too long.";
  const email = emailError(values.email);
  if (email) errors.email = email;
  return errors;
}
