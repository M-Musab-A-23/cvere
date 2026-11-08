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

// "Book a demo" has no booking system behind it, so it opens an email to the project owner. Set
// VITE_DEMO_URL (a web address or another mailto: link) to point it somewhere else.
export const DEMO_HREF: string = import.meta.env.VITE_DEMO_URL || "mailto:mmusab.bese23seecs@seecs.edu.pk";

export const SITE_LINKS: SiteLink[] = [
  { to: "/", label: "Product" },
  { to: "/#how-it-works", label: "How it works" },
  { to: "/#fairness", label: "Fairness" },
  { to: "/careers", label: "Careers" },
  { to: DOCS.docs, label: "Docs" },
];
