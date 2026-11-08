// What each 3D card shows. These are ordinary React components rendered, through portals, into
// elements that the scene places in 3D (CSS3DRenderer), so the text is real browser text: sharp
// at any scale, in the design system's fonts and tokens, and hidden from assistive technology
// along with the rest of the illustration (the copy beside it says the same thing).
import { DocLines } from "../../../components/art";
import { Badge, Icon, VerdictBadge } from "../../../components/ui";
import { CLAIMS, EVIDENCE, WIDTHS } from "./poses";
import "./scene.css";

export const SLOT_IDS = [
  "cv",
  ...CLAIMS.map((_, i) => `claim${i}`),
  "lens",
  ...EVIDENCE.map((_, i) => `pill${i}`),
  "review",
] as const;

/** Width in CSS pixels of an element, by slot id. */
export function slotWidth(id: string): number {
  if (id === "cv") return WIDTHS.cv;
  if (id.startsWith("claim")) return WIDTHS.claim;
  if (id === "lens") return WIDTHS.lens;
  if (id.startsWith("pill")) return WIDTHS.pill;
  return WIDTHS.review;
}

function Cv() {
  return (
    <div className="glass-card scene-card sc-cv">
      <p className="font-mono text-overline text-accent">Candidate #0142</p>
      <div className="sc-name">
        <span className="sc-avatar" />
        <span className="flex min-w-0 flex-col">
          <span className="text-label-m whitespace-nowrap text-ink">Aisha Rahman</span>
          <span className="text-label-s whitespace-nowrap text-ink-muted">aisha.r@mail.com</span>
        </span>
        <span className="sc-cover">
          <Icon name="eye-off" size={16} />
          Name hidden
        </span>
      </div>
      <DocLines rows={[100, 78, 92, 62, 96, 70, 86]} gap={16} thickness={7} className="text-line-strong" />
    </div>
  );
}

function Claim({ index }: { index: number }) {
  const c = CLAIMS[index];
  return (
    <article className="glass-card scene-card sc-claim">
      <header className="flex items-center justify-between gap-2">
        <span className="font-mono text-overline text-ink-subtle">{c.id}</span>
        <span className="sc-badges">
          <Badge tone="neutral" noDot className="sc-pending">
            Checking
          </Badge>
          <VerdictBadge verdict={c.verdict} className="sc-verdict" />
        </span>
      </header>
      <p className="sc-text text-body-s text-ink-secondary">{c.text}</p>
      <p className="sc-rubric text-label-s text-ink-muted">
        <span>Rubric level {c.level}</span>
        <span className="sc-pips">
          {[1, 2, 3, 4].map((n) => (
            <span key={n} data-on={n <= c.level} />
          ))}
        </span>
      </p>
    </article>
  );
}

function Lens() {
  return (
    <div className="sc-lens">
      <span className="sc-lens-ring" />
      <span className="sc-lens-label">API agent</span>
    </div>
  );
}

function Pill({ index }: { index: number }) {
  return (
    <span className="glass-card scene-card sc-pill" data-neutral={index === 2}>
      <span className="sc-dot" />
      {EVIDENCE[index]}
    </span>
  );
}

function Review() {
  return (
    <div className="glass-card scene-card sc-review">
      <span className="sc-people">
        <span>
          <Icon name="user" size={16} />
        </span>
        <span>
          <Icon name="user" size={16} />
        </span>
      </span>
      <span className="flex flex-col">
        <span className="text-label-m text-ink">Approved by two people</span>
        <span className="text-label-s text-ink-muted">A person decides</span>
      </span>
      <Icon name="check-circle" size={20} className="shrink-0 text-status-success" />
    </div>
  );
}

export function Slot({ id }: { id: string }) {
  if (id === "cv") return <Cv />;
  if (id.startsWith("claim")) return <Claim index={Number(id.slice(5))} />;
  if (id === "lens") return <Lens />;
  if (id.startsWith("pill")) return <Pill index={Number(id.slice(4))} />;
  return <Review />;
}
