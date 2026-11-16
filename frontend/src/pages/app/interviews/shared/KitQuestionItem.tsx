import { Badge } from "../../../../components/ui/Badge";
import { PURPOSE_TONES } from "./constants";
import type { KitQuestion } from "./types";

/** One interview question with its purpose, the claim it targets and what a strong answer shows. */
export function KitQuestionItem({ question: q }: { question: KitQuestion }) {
  return (
    <li className="flex flex-col gap-1">
      <p className="m-0 text-body-s font-medium text-ink">{q.text}</p>
      <p className="m-0 flex flex-wrap items-center gap-2 text-label-s text-ink-muted">
        <Badge tone={PURPOSE_TONES[q.purpose] ?? "info"} noDot>
          {q.purpose}
        </Badge>
        {q.claim_id && (
          <span>
            Targets claim <span className="font-mono text-mono-s">{q.claim_id}</span>
            {q.claim_text ? `: "${q.claim_text}"` : ""}
          </span>
        )}
        {q.source === "edited" && <Badge noDot>edited</Badge>}
      </p>
      {q.strong_answer && (
        <p className="m-0 text-body-s text-ink-secondary">
          <span className="text-ink-muted">A strong answer shows:</span> {q.strong_answer}
        </p>
      )}
    </li>
  );
}
