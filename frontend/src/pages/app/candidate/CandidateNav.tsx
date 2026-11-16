import { Link } from "react-router-dom";
import { Icon } from "../../../components/ui/Icon";

type Props = {
  previousHref: string | null;
  nextHref: string | null;
};

const BOX = "inline-flex h-7 min-w-7 items-center justify-center rounded-md border border-line-strong bg-glass px-1 font-mono text-mono-s text-ink-secondary";
const BUTTON =
  "focus-ring inline-flex h-10 w-10 items-center justify-center rounded-[12px] border border-line-strong bg-glass text-ink no-underline transition-colors duration-fast ease-out hover:bg-overlay";
const OFF = "pointer-events-none opacity-50";

/** The J and K hints with a previous and a next button for the mouse. Both go to the neighbour in
 *  the job's ranking; at either end the button is disabled. */
export function CandidateNav({ previousHref, nextHref }: Props) {
  return (
    <div className="flex items-center gap-ds-xs">
      <p className="flex items-center gap-1 text-label-s text-ink-muted" aria-hidden="true">
        <kbd className={BOX}>J</kbd>
        <kbd className={BOX}>K</kbd>
        <span className="ml-1">next / previous</span>
      </p>
      <div className="flex items-center gap-1">
        <NavLink href={previousHref} label="Previous candidate" icon="chevron-left" />
        <NavLink href={nextHref} label="Next candidate" icon="chevron-right" />
      </div>
    </div>
  );
}

function NavLink({ href, label, icon }: { href: string | null; label: string; icon: "chevron-left" | "chevron-right" }) {
  if (!href) {
    return (
      <span role="link" aria-disabled="true" aria-label={label} className={`${BUTTON} ${OFF}`}>
        <Icon name={icon} size={20} />
      </span>
    );
  }
  return (
    <Link to={href} aria-label={label} className={BUTTON}>
      <Icon name={icon} size={20} />
    </Link>
  );
}
