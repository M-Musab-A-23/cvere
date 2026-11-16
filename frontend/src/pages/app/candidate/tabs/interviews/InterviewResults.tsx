import { Badge } from "../../../../../components/ui/Badge";
import { Callout } from "../../../../../components/ui/Callout";
import { Table, TableBody, TableCell, TableHeadCell, TableHeader, TableRow } from "../../../../../components/ui/Table";
import { RECOMMENDATION_LABELS, RECOMMENDATION_TONES } from "../../../interviews/shared/constants";
import type { InterviewResultsData } from "../../../interviews/shared/types";

const who = (r: { interviewer: string; stage: string }) => `${r.interviewer} (${r.stage})`;

/** The dimensions where the interviewers' levels are far apart. The server sets the flag; this only
 *  shows it. Nothing here changes the assessment. */
export function DisagreementCallout({ results }: { results: InterviewResultsData }) {
  const names = results.dimensions.filter((d) => d.disagree).map((d) => d.name);
  if (names.length === 0) return null;
  return (
    <Callout tone="warning" title="Interviewers disagree" role="note">
      The interviewers&apos; levels are far apart on {names.join(", ")}. Talk it through before a decision.
    </Callout>
  );
}

/** Interview levels beside the CV-based level, per dimension, and each recommendation. */
export function InterviewResults({ results }: { results: InterviewResultsData | null }) {
  if (!results) return null;
  const people = [...new Set(results.recommendations.map(who))];
  return (
    <section className="glass-card flex min-w-0 flex-col gap-ds-sm p-ds-lg" aria-labelledby="results-heading">
      <h3 id="results-heading" className="text-h4 text-ink">
        Interview results
      </h3>
      <p className="m-0 text-body-s text-ink-muted">{results.note}</p>
      <DisagreementCallout results={results} />
      {results.dimensions.length === 0 ? (
        <p className="m-0 text-body-s text-ink-muted">No scorecard has been submitted yet.</p>
      ) : (
        <Table caption="Interview levels by dimension" className="!shadow-none">
          <TableHeader>
            <TableHeadCell>Dimension</TableHeadCell>
            <TableHeadCell>CV-based level</TableHeadCell>
            {people.map((p) => (
              <TableHeadCell key={p}>{p}</TableHeadCell>
            ))}
            <TableHeadCell className="text-right">Interview mean</TableHeadCell>
            <TableHeadCell className="text-right">Spread</TableHeadCell>
          </TableHeader>
          <TableBody>
            {results.dimensions.map((d) => {
              const byPerson = Object.fromEntries([...d.interview, ...d.not_assessed].map((i) => [who(i), i]));
              return (
                <TableRow key={d.key}>
                  <TableCell className="font-medium text-ink">{d.name}</TableCell>
                  <TableCell>{d.cv_level ?? "No evidence"}</TableCell>
                  {people.map((p) => (
                    <TableCell key={p} title={byPerson[p]?.notes || undefined}>
                      {byPerson[p] ? (byPerson[p].level ?? "Not assessed") : "-"}
                    </TableCell>
                  ))}
                  <TableCell className="text-right tabular-nums">{d.mean ?? "-"}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {d.spread} {d.disagree && <Badge tone="warning">Disagree</Badge>}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
      {results.recommendations.length > 0 && (
        <div className="flex flex-col gap-ds-xs">
          <h4 className="text-label-m text-ink">Recommendations</h4>
          <ul className="m-0 flex list-none flex-col gap-ds-xs p-0">
            {results.recommendations.map((r) => (
              <li key={r.scorecard_id} className="flex flex-col gap-1">
                <p className="m-0 flex flex-wrap items-center gap-2 text-body-s text-ink">
                  <strong>{r.interviewer}</strong>
                  <span className="text-ink-muted">
                    ({r.stage}, kit v{r.kit_version ?? "-"})
                  </span>
                  <Badge tone={RECOMMENDATION_TONES[r.recommendation]}>{RECOMMENDATION_LABELS[r.recommendation]}</Badge>
                  {r.lint_warnings && r.lint_warnings.length > 0 && <Badge tone="warning">Submitted despite a bias-check warning</Badge>}
                </p>
                {r.summary && <p className="m-0 text-body-s text-ink-secondary">{r.summary}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {results.pending.length > 0 && (
        <p className="m-0 text-body-s text-ink-muted">Waiting for: {results.pending.map(who).join(", ")}</p>
      )}
    </section>
  );
}
