import { Link } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Badge, type BadgeTone } from "./Badge";
import { Icon, type IconName } from "./Icon";

type Props = {
  value: string;
  label: string;
  helper?: string;
  icon?: IconName;
  /** A small change badge such as +12%. */
  delta?: { text: string; tone?: BadgeTone };
  /** Makes the whole card a link to the page where the number can be acted on. */
  to?: string;
  className?: string;
};

/** A dashboard number with its label and a line of context. */
export function StatCard({ value, label, helper, icon = "users", delta, to, className }: Props) {
  const classes = cn("glass-card flex flex-col gap-ds-sm p-5", to && "focus-ring no-underline", className);
  const body = (
    <>
      <div className="flex items-center justify-between gap-ds-xs">
        <span className="flex rounded-full bg-overlay p-2 text-ink-secondary">
          <Icon name={icon} size={16} />
        </span>
        {delta && (
          <Badge tone={delta.tone ?? "success"} noDot>
            {delta.text}
          </Badge>
        )}
      </div>
      <p className="text-h2 text-ink">{value}</p>
      <p className="text-label-m text-ink">{label}</p>
      {helper && <p className="text-label-s text-ink-muted">{helper}</p>}
    </>
  );
  return to ? (
    <Link to={to} className={classes}>
      {body}
    </Link>
  ) : (
    <section className={classes}>{body}</section>
  );
}
