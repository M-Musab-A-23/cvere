import { Link } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";
import { Icon } from "../../components/ui/Icon";
import type { DashboardAttention } from "../../types/api";
import { attentionItems, type AttentionItem } from "./attention";

type Props = {
  attention: DashboardAttention;
  isAdmin: boolean;
  onRetry: (jobId: number) => void;
  /** The id of the job being run again, to show it busy. */
  retrying: number | null;
  retryError: string | null;
};

const row = "flex items-center gap-3 px-1 py-[10px]";

function Content({ item }: { item: AttentionItem }) {
  return (
    <>
      <span className="flex shrink-0 flex-wrap gap-1">
        {item.badges.map((b) => (
          <Badge key={b.label} tone={b.tone}>
            {b.label}
          </Badge>
        ))}
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-label-m text-ink">{item.title}</span>
        <span className="text-label-s text-ink-muted">{item.detail}</span>
      </span>
    </>
  );
}

function Row({ item, isAdmin, onRetry, retrying }: { item: AttentionItem } & Pick<Props, "isAdmin" | "onRetry" | "retrying">) {
  if (item.retryJobId !== undefined) {
    return (
      <li className={row}>
        {item.to ? (
          <Link to={item.to} className="focus-ring flex min-w-0 flex-1 items-center gap-3 rounded-sm no-underline">
            <Content item={item} />
          </Link>
        ) : (
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <Content item={item} />
          </div>
        )}
        {isAdmin ? (
          <Button variant="secondary" loading={retrying === item.retryJobId} onClick={() => onRetry(item.retryJobId as number)}>
            Retry
          </Button>
        ) : (
          <span className="text-label-s text-ink-muted">(an admin can retry it)</span>
        )}
      </li>
    );
  }
  return (
    <li>
      <Link to={item.to ?? "/app"} className={`${row} focus-ring rounded-[12px] no-underline hover:bg-overlay`}>
        <Content item={item} />
        <Icon name="chevron-right" size={16} className="shrink-0 text-ink-muted" />
      </Link>
    </li>
  );
}

/** Everything that wants a person, one row each. Every row opens the page where it is handled. */
export function AttentionList({ attention, isAdmin, onRetry, retrying, retryError }: Props) {
  const items = attentionItems(attention);
  return (
    <section id="attention" aria-labelledby="attention-heading" className="glass-card flex flex-col gap-ds-sm p-5">
      <h2 id="attention-heading" className="text-h4 text-ink">
        Needs attention
      </h2>
      {retryError && (
        <Callout tone="danger" title="The job could not be run again" role="alert">
          {retryError}
        </Callout>
      )}
      {items.length === 0 ? (
        <p className="text-body-s text-ink-muted">Nothing needs attention.</p>
      ) : (
        <ul className="flex flex-col divide-y divide-line-subtle">
          {items.map((item) => (
            <Row key={item.key} item={item} isAdmin={isAdmin} onRetry={onRetry} retrying={retrying} />
          ))}
        </ul>
      )}
    </section>
  );
}
