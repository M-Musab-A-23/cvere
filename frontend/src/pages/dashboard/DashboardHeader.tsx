import { ButtonLink } from "../../components/ui/Button";
import { firstName, greeting, longDate } from "./helpers";

type Props = {
  fullName: string;
  /** The number on the "Needs attention" list, or null while it is not known. */
  attention: number | null;
  /** For tests: the moment to greet at. */
  now?: Date;
};

/** The greeting, today's date and the main actions. */
export function DashboardHeader({ fullName, attention, now = new Date() }: Props) {
  const name = firstName(fullName);
  const detail =
    attention === null
      ? longDate(now)
      : `${longDate(now)} · ${attention === 0 ? "nothing needs your attention" : `${attention} ${attention === 1 ? "thing needs" : "things need"} your attention`}`;
  return (
    <header className="flex flex-wrap items-center justify-between gap-ds-sm">
      <div className="flex flex-col gap-1">
        <h1 className="text-h2 text-ink">{name ? `${greeting(now)}, ${name}` : greeting(now)}</h1>
        <p className="text-body-s text-ink-muted">{detail}</p>
      </div>
      <div className="flex items-center gap-ds-sm">
        <ButtonLink to="/app/activity" variant="secondary">
          Activity log
        </ButtonLink>
        <ButtonLink to="/app/jobs/new" icon="plus">
          New job
        </ButtonLink>
      </div>
    </header>
  );
}
