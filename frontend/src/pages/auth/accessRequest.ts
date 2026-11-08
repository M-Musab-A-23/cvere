// Request access has no backend endpoint: an admin creates the account. The form opens a prepared
// email instead, and nothing is stored or sent anywhere else.

export const DEFAULT_ACCESS_EMAIL = "mmusab.bese23seecs@seecs.edu.pk";
export const ACCESS_EMAIL: string = import.meta.env.VITE_ACCESS_EMAIL || DEFAULT_ACCESS_EMAIL;
export const ACCESS_SUBJECT = "CVere access request";

/** The mailto: address for a request. Subject and body are percent-encoded; lines are CRLF. */
export function buildAccessMailto(
  request: { name: string; email: string },
  to: string = ACCESS_EMAIL
): string {
  const body = [
    "Please create a CVere account for me.",
    "",
    `Name: ${request.name.trim()}`,
    `Email: ${request.email.trim()}`,
  ].join("\r\n");
  return `mailto:${to}?subject=${encodeURIComponent(ACCESS_SUBJECT)}&body=${encodeURIComponent(body)}`;
}
