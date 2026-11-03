// Mirrors the server's rules for the application form.
export const MAX_CV_BYTES = 5 * 1024 * 1024;

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const URL_RE = /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(:\d+)?(\/\S*)?$/i;

export function isValidUrl(value) {
  return URL_RE.test(value.trim());
}

export function validateApplication(values) {
  const errors = {};
  if (!values.fullName.trim()) errors.fullName = "Enter your full name.";
  if (!values.email.trim()) errors.email = "Enter your email address.";
  else if (!EMAIL_RE.test(values.email.trim())) errors.email = "Enter a valid email address.";

  for (const [field, label] of [
    ["linkedin", "LinkedIn"],
    ["github", "GitHub"],
    ["portfolio", "portfolio"],
  ]) {
    const value = values[field].trim();
    if (value && !isValidUrl(value)) errors[field] = `Enter a valid ${label} web address.`;
  }

  const cv = values.cv;
  if (!cv) errors.cv = "Attach your CV as a PDF.";
  else if (!/\.pdf$/i.test(cv.name) && cv.type !== "application/pdf")
    errors.cv = "Your CV must be a PDF file.";
  else if (cv.size > MAX_CV_BYTES) errors.cv = "Your CV must be 5 MB or smaller.";

  if (!values.consent) errors.consent = "You need to agree before you can apply.";
  return errors;
}
