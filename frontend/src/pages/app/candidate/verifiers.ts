import type { IconName } from "../../../components/ui/Icon";

const VERIFIER_LABELS: Record<string, string> = {
  date_consistency: "Date check",
  linkedin: "LinkedIn",
  github_profile: "GitHub profile",
  github_repo: "GitHub repository",
  skill_from_code: "Skill from code",
  link_liveness: "Link check",
  certificate: "Certificate",
  publication: "Publication",
};

/** The name a person reads for a verifier, for example "GitHub repository". */
export function verifierLabel(name: string): string {
  return VERIFIER_LABELS[name] ?? name;
}

const VERIFIER_ICONS: Record<string, IconName> = {
  date_consistency: "clock",
  linkedin: "link",
  github_profile: "code",
  github_repo: "git-branch",
  skill_from_code: "code",
  link_liveness: "link",
  certificate: "award",
  publication: "book-open",
};

export function verifierIcon(name: string): IconName {
  return VERIFIER_ICONS[name] ?? "shield-check";
}
