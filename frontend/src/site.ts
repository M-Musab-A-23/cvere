import type { SiteLink } from "./components/ui";

// Where the project's documents live. The footer and the "Read the evaluation" button link here.
const REPO = "https://github.com/M-Musab-A-23/cvere";
export const DOCS = {
  repo: REPO,
  docs: `${REPO}/blob/main/docs/README.md`,
  privacy: `${REPO}/blob/main/docs/privacy.md`,
  fairness: `${REPO}/blob/main/docs/fairness.md`,
  security: `${REPO}/blob/main/docs/security.md`,
  evaluation: `${REPO}/blob/main/evaluation/README.md`,
} as const;

// "Book a demo" has no booking system behind it. Set VITE_DEMO_URL (a web address or a mailto:
// link) to point it somewhere; until then it opens the open roles.
export const DEMO_HREF: string = import.meta.env.VITE_DEMO_URL || "/careers";

export const SITE_LINKS: SiteLink[] = [
  { to: "/", label: "Product" },
  { to: "/#how-it-works", label: "How it works" },
  { to: "/#fairness", label: "Fairness" },
  { to: "/careers", label: "Careers" },
  { to: DOCS.docs, label: "Docs" },
];
