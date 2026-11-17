import { Link } from "react-router-dom";
import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { Badge } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { cn } from "../../../../utils/cn";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import { TIERS } from "./rankingHelpers";
import { ScrollArea } from "../../../../components/ui/ScrollArea";
import { formatWeight } from "../../../../utils/weights";

type CompareValue = { application_id: number; level: number | null; confidence: number | null; evidence_count: number };

export type CompareData = {
  candidates: Array<{ application_id: number; label: string; name?: string | null; rank: number | null; tier: string | null }>;
  dimensions: Array<{
    dimension_key: string;
    name: string;
    weight: number;
    must_have: boolean;
    differs: boolean;
    highest: number[];
    values: CompareValue[];
  }>;
};

function Cell({ value, highest }: { value: CompareValue; highest: boolean }) {
  if (value.level == null) return <span className="text-ink-muted">No evidence</span>;
  const confidence = value.confidence == null ? "" : `${Math.round(value.confidence * 100)}% confident`;
  return (
    <>
      <strong className={cn("tabular-nums", highest ? "text-status-success" : "text-ink")}>
        Level {value.level}
        {highest && <span className="sr-only"> (highest)</span>}
      </strong>
      <span className="block text-label-s text-ink-muted">
        {confidence}
        {confidence && " · "}
        {value.evidence_count} cited
      </span>
    </>
  );
}

const TH = "px-ds-sm py-[10px] text-left align-bottom text-label-s font-medium text-ink-muted";
const TD = "px-ds-sm py-ds-sm align-top text-body-s text-ink-secondary";

type Props = { jobId: number; ids: number[]; reveal: boolean; onClose: () => void };

/** Side-by-side levels for 2 to 4 candidates. Rows where the candidates differ are marked with a
 *  badge as well as a tint, so colour is never the only signal. */
export function ComparePanel({ jobId, ids, reveal, onClose }: Props) {
  const { data, error, loading, retry } = useLoad<CompareData>(
    () => api.compare(jobId, ids, reveal) as Promise<CompareData>,
    [jobId, ids.join(","), reveal]
  );
  return (
    <Card
      title="Compare candidates"
      aside={
        <Button variant="ghost" icon="x" onClick={onClose}>
          Close comparison
        </Button>
      }
    >
      {loading && !data && <Skeleton className="h-40 w-full" />}
      {!loading && !data && <PageError title="The comparison could not be loaded" message={error?.message} onRetry={retry} />}
      {data && (
        <ScrollArea label="Comparison, scrolls sideways" className="rounded-lg border border-line-subtle">
          <table className="w-full min-w-[560px] border-collapse text-left">
            <caption className="sr-only">Dimension levels side by side</caption>
            <thead>
              <tr className="border-b border-line-subtle bg-overlay">
                <th scope="col" className={TH}>
                  Dimension
                </th>
                {data.candidates.map((c) => (
                  <th scope="col" key={c.application_id} className={TH}>
                    <Link to={`/app/candidates/${c.application_id}`} className="focus-ring rounded-sm font-mono text-mono-s text-ink underline-offset-2 hover:underline">
                      {c.name ?? c.label}
                    </Link>
                    <span className="block">
                      {c.rank != null && `Rank ${c.rank}`}
                      {c.tier && ` · ${TIERS[c.tier] ?? c.tier}`}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.dimensions.map((d) => (
                <tr key={d.dimension_key} data-differs={d.differs || undefined} className={cn("border-b border-line-subtle last:border-b-0", d.differs && "bg-tint-info-bg")}>
                  <th scope="row" className={`${TD} font-medium text-ink`}>
                    {d.name}
                    <span className="mt-1 flex flex-wrap items-center gap-1 text-label-s font-normal text-ink-muted">
                      weight {formatWeight(d.weight)}{d.must_have && " · must-have"}
                      {d.differs && <Badge tone="info" noDot>differs</Badge>}
                    </span>
                  </th>
                  {d.values.map((v) => (
                    <td key={v.application_id} className={TD}>
                      <Cell value={v} highest={d.differs && d.highest.includes(v.application_id)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      )}
    </Card>
  );
}
