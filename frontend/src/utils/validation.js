// Mirrors the server's rules for the application form.
export const MAX_CV_BYTES = 5 * 1024 * 1024;

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const URL_RE = /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(:\d+)?(\/\S*)?$/i;
// The kinds of CV the upload box and the server accept (backend/app/routers/applications.py).
const CV_NAME_RE = /\.(pdf|docx|png|jpe?g)$/i;
const CV_TYPES = [
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "image/png",
  "image/jpeg",
];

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
  if (!cv) errors.cv = "Attach your CV as a PDF, Word file or image.";
  else if (!CV_NAME_RE.test(cv.name) && !CV_TYPES.includes(cv.type))
    errors.cv = "Only PDF, Word (.docx) and image (PNG, JPEG) files are accepted.";
  else if (cv.size > MAX_CV_BYTES) errors.cv = "Your CV must be 5 MB or smaller.";

  if (!values.consent) errors.consent = "You need to agree before you can apply.";
  return errors;
}
