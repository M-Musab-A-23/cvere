import { Badge } from "../../../../../components/ui/Badge";
import { level } from "./helpers";
import type { Packet } from "./types";
import { ScrollArea } from "../../../../../components/ui/ScrollArea";

const TH = "px-ds-sm py-[10px] text-left text-label-s font-medium text-ink-muted";
const TD = "px-ds-sm py-ds-sm align-top text-body-s text-ink-secondary";
const NUM = "text-right tabular-nums";

/** CV level, each interviewer's level and the combined level of every dimension, side by side. */
export function PacketTable({ packet }: { packet: Packet }) {
  return (
    <ScrollArea label="CV and interview levels, scrolls sideways" className="rounded-lg border border-line-subtle">
      <table aria-label="CV and interview levels" className="w-full min-w-[640px] border-collapse text-left">
        <thead>
          <tr className="border-b border-line-subtle bg-overlay">
            <th scope="col" className={TH}>Dimension</th>
            <th scope="col" className={`${TH} ${NUM}`}>CV level</th>
            <th scope="col" className={TH}>Interviews</th>
            <th scope="col" className={`${TH} ${NUM}`}>Interview mean</th>
            <th scope="col" className={`${TH} ${NUM}`}>Combined</th>
          </tr>
        </thead>
        <tbody>
          {packet.dimensions.map((d) => (
            <tr key={d.key} className="border-b border-line-subtle last:border-b-0">
              <th scope="row" className={`${TD} font-medium text-ink`}>
                <span className="flex flex-wrap items-center gap-2">
                  {d.name}
                  {d.must_have && <Badge tone="info" noDot>must-have</Badge>}
                </span>
              </th>
              <td className={`${TD} ${NUM}`}>
                {level(d.cv_level)}
                {d.cv_confidence != null && <span className="block text-label-s text-ink-muted">({Math.round(d.cv_confidence * 100)}% confident)</span>}
              </td>
              <td className={TD}>
                {d.interview.length === 0 ? (
                  <span className="text-ink-muted">No interview rating</span>
                ) : (
                  <ul className="m-0 list-none p-0">
                    {d.interview.map((i) => (
                      <li key={i.scorecard_id}>
                        {i.interviewer}: <strong className="text-ink">{i.level}</strong>
                      </li>
                    ))}
                  </ul>
                )}
                {d.disagree && (
                  <Badge tone="warning" className="mt-1">
                    Interviewers disagree
                  </Badge>
                )}
              </td>
              <td className={`${TD} ${NUM}`}>{level(d.interview_mean)}</td>
              <td className={`${TD} ${NUM}`}>
                <strong className="text-ink">{level(d.combined_level)}</strong>
                {d.combined_source && <span className="block text-label-s text-ink-muted">({d.combined_source})</span>}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-line-strong">
            <th scope="row" className={`${TD} font-medium text-ink`}>
              Fit (0–100)
            </th>
            <td className={`${TD} ${NUM}`}>{level(packet.cv_fit)}</td>
            <td className={TD} />
            <td className={TD} />
            <td className={`${TD} ${NUM}`}>
              <strong className="text-ink">{level(packet.combined_fit)}</strong>
            </td>
          </tr>
        </tfoot>
      </table>
    </ScrollArea>
  );
}
