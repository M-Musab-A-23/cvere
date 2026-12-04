import type { CvPassage, VerifiedClaim } from "../types";

type Props = {
  claim: Pick<VerifiedClaim, "claim_id" | "text"> & Partial<Pick<VerifiedClaim, "page">>;
  /** The CV text the claim was read from; only passed once the identity has been shown. */
  passage?: CvPassage;
  /** Where the original CV opens, for a link to the passage's page (PDF only). */
  pageUrl?: string;
};

/** One claim from the CV: its ID in mono and its text, and, once the identity has been shown, the
 *  passage of the CV it was read from, highlighted in the text around it. */
export function ClaimRow({ claim, passage, pageUrl }: Props) {
  const page = passage?.page ?? claim.page ?? null;
  return (
    <li data-claim className="flex flex-col gap-1">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-mono text-mono-s text-ink-muted">{claim.claim_id.toUpperCase()}</span>
        <span className="min-w-0 flex-1 text-body-s text-ink">{claim.text}</span>
        {page != null && <span className="text-label-s text-ink-muted">Page {page}</span>}
      </div>
      {passage && (
        <details className="group ml-ds-lg">
          <summary className="focus-ring w-fit cursor-pointer rounded text-label-s text-ink-secondary hover:text-ink">
            Show in CV
          </summary>
          <blockquote className="m-0 mt-1 whitespace-pre-line border-l-2 border-line pl-ds-sm text-body-s text-ink-secondary">
            {passage.before && <span>{trimStart(passage.before)}</span>}
            <mark className="rounded bg-accent-soft px-0.5 text-ink">{passage.text}</mark>
            {passage.after && <span>{trimEnd(passage.after)}</span>}
          </blockquote>
          {pageUrl && page != null && (
            <a className="focus-ring mt-1 inline-block rounded text-label-s text-accent underline" href={`${pageUrl}#page=${page}`} target="_blank" rel="noreferrer">
              Open page {page} of the CV
            </a>
          )}
        </details>
      )}
    </li>
  );
}

/** Context starts and ends at a word, with an ellipsis where it was cut. */
function trimStart(text: string) {
  const cut = text.search(/\s/);
  return cut > 0 && cut < text.length - 1 ? `… ${text.slice(cut + 1)}` : text;
}

function trimEnd(text: string) {
  const cut = text.search(/\s\S*$/);
  return cut > 0 ? `${text.slice(0, cut)} …` : text;
}
