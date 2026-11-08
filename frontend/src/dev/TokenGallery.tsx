// Developer-only page (route /dev/tokens, not built into production) for checking the tokens,
// text styles and glass surfaces against the Figma Design System page.

const colors = [
  "bg-canvas", "bg-surface", "bg-raised", "bg-overlay",
  "text-primary", "text-secondary", "text-muted", "text-subtle",
  "action-primary", "accent-default", "accent-hover", "nav-active",
  "status-success", "status-info", "status-warning", "status-danger",
  "border-subtle", "border-strong", "focus-ring",
];

const textStyles: [string, string][] = [
  ["text-display-xl", "Display XL"],
  ["text-display-l", "Display L"],
  ["text-h1", "Heading H1"],
  ["text-h2", "Heading H2"],
  ["text-h3", "Heading H3"],
  ["text-h4", "Heading H4"],
  ["text-body-l", "Body L, the quick brown fox"],
  ["text-body-m", "Body M, the quick brown fox"],
  ["text-body-s", "Body S, the quick brown fox"],
  ["text-label-m", "Label M"],
  ["text-label-s", "Label S"],
  ["text-mono-s", "CV-1042 · Mono S"],
  ["text-overline", "Overline"],
];

function Swatches() {
  return (
    <div className="grid grid-cols-2 gap-ds-sm sm:grid-cols-4">
      {colors.map((name) => (
        <div key={name} className="flex items-center gap-ds-xs">
          <span
            className="h-8 w-8 shrink-0 rounded-lg border border-line-strong"
            style={{ background: `var(--color-${name})` }}
          />
          <span className="text-mono-s text-ink-secondary">{name}</span>
        </div>
      ))}
    </div>
  );
}

export default function TokenGallery() {
  return (
    <div className="bg-page px-ds-lg py-12 font-body">
      <div className="mx-auto flex max-w-5xl flex-col gap-ds-lg">
        <p className="text-overline text-accent">Design tokens</p>
        <h1 className="text-h1">Tokens and surfaces</h1>

        <section className="glass-panel flex flex-col gap-ds-md p-ds-lg">
          <h2 className="text-h3">Colour · on dark</h2>
          <Swatches />
          <p className="text-body-s text-ink-muted">Muted text on the panel.</p>
          <a className="focus-ring w-fit rounded-full no-underline bg-nav-active px-4 py-2 text-label-m text-ink-on-accent" href="#nav">
            Active nav item
          </a>
        </section>

        <section className="glass-card flex flex-col gap-ds-md p-ds-lg">
          <h2 className="text-h3">Colour · on glass card</h2>
          <Swatches />
          <p className="text-body-s text-ink-muted">Muted text on the card.</p>
          <div className="flex gap-ds-xs text-label-s">
            <span className="text-status-success">Supported</span>
            <span className="text-status-info">Partly supported</span>
            <span className="text-status-warning">Gap</span>
            <span className="text-status-danger">Contradicted</span>
            <span className="text-ink-muted">Unverifiable</span>
          </div>
        </section>

        <section className="glass-panel flex flex-col gap-ds-sm p-ds-lg">
          <h2 className="text-h3">Text styles</h2>
          {textStyles.map(([cls, sample]) => (
            <div key={cls} className="flex flex-col gap-1 border-b border-line-subtle pb-ds-sm">
              <span className="text-mono-s text-ink-subtle">{cls}</span>
              <span className={`${cls} text-ink`}>{sample}</span>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
