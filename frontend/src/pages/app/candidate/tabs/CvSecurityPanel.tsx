import { Badge } from "../../../../components/ui/Badge";
import {
  blockedLinks,
  parseActionLabel,
  parseFlagLabel,
  severityLabel,
  severityTone,
  sortParseFlags,
  type ParseFlag,
} from "../../../../utils/parseFlags";
import { Card } from "../Card";

type Props = {
  flags: readonly ParseFlag[] | undefined;
  profile: unknown;
};

/** What the security checks found while reading the CV: hidden text, instructions aimed at the
 *  screener, invisible characters and unsafe links. Every snippet and link is the candidate's own
 *  text, so it is shown as plain text only, and a blocked link is never a link. */
export function CvSecurityPanel({ flags, profile }: Props) {
  const list = sortParseFlags(flags ?? []);
  const blocked = blockedLinks(profile);
  const quiet = list.length === 0 && blocked.length === 0;
  return (
    <Card title="CV security" subtitle="Checks run while the CV was read. A flag is for you to look at; it never rejects a candidate.">
      {quiet ? (
        <p className="m-0 text-body-s text-ink-muted">No hidden text or unsafe links found.</p>
      ) : (
        <>
          {list.length > 0 && (
            <ul className="m-0 flex list-none flex-col gap-ds-sm p-0" aria-label="Security flags">
              {list.map((flag, i) => (
                <li key={`${flag.type}-${i}`} className="flex min-w-0 flex-col gap-1 border-b border-line-subtle pb-ds-sm last:border-b-0 last:pb-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={severityTone(flag.severity)}>{severityLabel(flag.severity)}</Badge>
                    <span className="text-label-m text-ink">{parseFlagLabel(flag)}</span>
                  </div>
                  {flag.snippet && (
                    <p data-testid="flag-snippet" className="m-0 whitespace-pre-wrap break-all rounded-sm bg-tint-neutral-bg px-2 py-1 font-mono text-mono-s text-ink">
                      {flag.snippet}
                    </p>
                  )}
                  <p className="m-0 text-label-s text-ink-muted">
                    {flag.page != null ? `Page ${flag.page}` : "Page not known"} · {parseActionLabel(flag.action_taken)}
                  </p>
                </li>
              ))}
            </ul>
          )}
          {blocked.length > 0 && (
            <div className="flex flex-col gap-1">
              <h3 className="m-0 text-label-m text-ink">Blocked links</h3>
              <ul className="m-0 flex list-none flex-col gap-1 p-0" aria-label="Blocked links">
                {blocked.map((link, i) => (
                  <li key={`${link.url}-${i}`} className="flex min-w-0 flex-wrap items-center gap-2">
                    <span className="min-w-0 break-all font-mono text-mono-s text-ink">{link.url ?? link.anchor ?? "Address not read"}</span>
                    <Badge tone="danger">Blocked</Badge>
                  </li>
                ))}
              </ul>
              <p className="m-0 text-label-s text-ink-muted">Blocked links were not opened and are not checked.</p>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
