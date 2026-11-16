import { Icon } from "../../../components/ui/Icon";
import type { Identity } from "./types";

type Props = {
  label: string;
  identity: Identity | null;
  busy: boolean;
  onReveal: () => void;
  onHide: () => void;
};

const LINK = "focus-ring rounded-sm font-semibold text-accent hover:text-accent-hover disabled:opacity-50 max-sm:inline-flex max-sm:min-h-10 max-sm:items-center";

/** "Identity hidden . Show identity" under the heading. Showing it asks the server, which records
 *  who looked; hiding it again only covers the name on this page. */
export function IdentityControl({ label, identity, busy, onReveal, onHide }: Props) {
  if (!identity) {
    return (
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-label-m text-ink-muted">
        <Icon name="eye-off" size={16} />
        <span>Identity hidden</span>
        <span aria-hidden="true">·</span>
        <button type="button" className={LINK} disabled={busy} aria-busy={busy || undefined} onClick={onReveal}>
          Show identity
        </button>
      </p>
    );
  }
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-label-m text-ink-muted">
      <Icon name="eye" size={16} />
      <span className="font-mono text-mono-s">{label}</span>
      <span aria-hidden="true">·</span>
      <span className="break-all">{identity.email}</span>
      {identity.phone && (
        <>
          <span aria-hidden="true">·</span>
          <span>{identity.phone}</span>
        </>
      )}
      <span aria-hidden="true">·</span>
      <button type="button" className={LINK} onClick={onHide}>
        Hide identity
      </button>
    </p>
  );
}
