import { EvidenceItem } from "../../../components/ui/EvidenceItem";
import { formatDateTime } from "../../../utils/format.js";
import type { VerificationResult } from "./types";
import { verifierIcon, verifierLabel } from "./verifiers";

const isWeb = (url: string) => /^https?:\/\//i.test(url);

/** The line of detail under a source: what the check is, what it found, and when it ran. */
export function resultDetail(result: VerificationResult): string {
  const first = result.evidence?.find((e) => e.snippet);
  const parts = [`${verifierLabel(result.verifier)}: ${result.reason}`];
  if (first?.snippet) parts.push(first.snippet);
  if (result.verdict === "supported" && result.needs_network) parts.push("Confirmed by an outside source");
  const when = formatDateTime(result.checked_at);
  if (when) parts.push(`Checked ${when}`);
  return parts.join(" · ");
}

/** One verifier result as an evidence item (Figma "Evidence item"): the page that was checked as a
 *  link, what the check found and when, and the verdict. Any further pages it looked at are linked
 *  under it. A check that named no page shows the check itself as the source. */
export function ClaimResult({ result }: { result: VerificationResult }) {
  const urls = (result.evidence ?? []).map((e) => e.url).filter(Boolean);
  const [first, ...more] = urls;
  return (
    <div className="flex flex-col gap-1">
      <EvidenceItem
        wrap
        source={first ? first.replace(/^https?:\/\//i, "").replace(/\/$/, "") : verifierLabel(result.verifier)}
        href={first && isWeb(first) ? first : undefined}
        detail={resultDetail(result)}
        verdict={result.verdict}
        icon={verifierIcon(result.verifier)}
        className="!shadow-none"
      />
      {more.length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-1 p-0 pl-5 text-label-s text-ink-muted" aria-label="More sources">
          {more.filter(isWeb).map((url) => (
            <li key={url} className="break-all">
              <a href={url} target="_blank" rel="noopener noreferrer" className="focus-ring rounded-sm text-accent">
                {url}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
