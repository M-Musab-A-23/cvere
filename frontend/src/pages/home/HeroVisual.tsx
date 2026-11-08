import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { Badge, ClaimCard, VerdictBadge } from "../../components/ui";

/** A small dark pill naming a source that is being checked. */
function EvidenceNode({ children, tone = "accent", className }: { children: ReactNode; tone?: "accent" | "neutral"; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 whitespace-nowrap rounded-full border bg-[#08193acc] px-[11px] py-[7px] font-mono text-mono-s text-ink backdrop-blur-md",
        tone === "accent" ? "border-accent" : "border-line-strong text-ink-muted",
        className
      )}
    >
      <span aria-hidden="true" className={cn("h-[6px] w-[6px] rounded-full", tone === "accent" ? "bg-accent" : "bg-ink-subtle")} />
      {children}
    </span>
  );
}

function CvLines({ rows }: { rows: number[] }) {
  return (
    <div className="mt-3 flex flex-col gap-[10px]">
      {rows.map((w, i) => (
        <span key={i} className="block h-[9px] rounded-full bg-line-strong" style={{ width: `${w}%` }} />
      ))}
    </div>
  );
}

/** The wide scene: a CV card, three claim cards, an agent lens and the evidence it checks. This is
 *  the static version of the hero. It stays as the fallback when the 3D scene is not shown. */
function Scene() {
  return (
    <div className="relative mx-auto hidden h-[620px] w-[640px] lg:block" aria-hidden="true">
      <span className="absolute left-[70px] top-[50px] h-[520px] w-[520px] rounded-full bg-[radial-gradient(circle,#38bdf859_0%,transparent_70%)]" />
      <span className="absolute left-[330px] top-[330px] h-[300px] w-[300px] rounded-full bg-[radial-gradient(circle,#5b8def40_0%,transparent_70%)]" />
      <svg className="absolute left-[40px] top-[30px]" width="560" height="560" viewBox="0 0 560 560" fill="none">
        <ellipse cx="280" cy="280" rx="270" ry="120" stroke="#38bdf8" strokeOpacity="0.18" strokeDasharray="2 6" transform="rotate(-8 280 280)" />
        <ellipse cx="280" cy="280" rx="200" ry="270" stroke="#38bdf8" strokeOpacity="0.14" strokeDasharray="2 6" transform="rotate(14 280 280)" />
      </svg>

      <div className="glass-card absolute left-[50px] top-[170px] h-[247px] w-[268px] p-[23px] [transform:rotate(7deg)]">
        <p className="font-mono text-overline text-accent">Candidate #0142</p>
        <CvLines rows={[100, 77, 92, 62, 97, 72, 87]} />
      </div>

      <div className="absolute left-[290px] top-[60px] w-[300px] [transform:rotate(-5deg)]">
        <ClaimCard claimId="SKILL-PYTHON" verdict="supported" claim="Python, used in 2 shipped projects and 3 years of work." />
      </div>
      <div className="absolute left-[320px] top-[270px] w-[300px] [transform:rotate(3deg)]">
        <ClaimCard claimId="PROJ-1" verdict="partly_supported" claim="Built an async booking API with PostgreSQL and 140 tests." />
      </div>
      <div className="absolute left-[230px] top-[455px] w-[300px] [transform:rotate(-3deg)]">
        <ClaimCard claimId="CERT-0" verdict="unverifiable" claim="AWS Cloud Practitioner certificate." />
      </div>

      <span className="absolute left-[470px] top-[230px] h-[150px] w-[150px] rounded-full border-2 border-accent bg-[#38bdf81a] backdrop-blur-[3px]" />
      <span className="absolute left-[490px] top-[392px] text-label-s text-accent">API agent · level 4</span>

      <EvidenceNode className="absolute left-[420px] top-[20px]">github.com/…/booking-api</EvidenceNode>
      <EvidenceNode className="absolute left-[520px] top-[200px]">doi.org/10.…</EvidenceNode>
      <EvidenceNode tone="neutral" className="absolute left-[470px] top-[575px]">credly.com/…</EvidenceNode>
      <Badge tone="accent" className="absolute left-[10px] top-[600px]">
        Strong match · tied 2–3
      </Badge>
    </div>
  );
}

/** The narrow version: one panel with the CV and its claims, and the evidence checks beneath. */
function Compact() {
  return (
    <div className="glass-panel relative overflow-hidden !rounded-[28px] p-5 lg:hidden" aria-hidden="true">
      <span className="absolute left-1/2 top-1/3 h-[260px] w-[260px] -translate-x-1/2 rounded-full bg-[radial-gradient(circle,#38bdf840_0%,transparent_70%)]" />
      <div className="glass-card relative w-[88%] p-5 [transform:rotate(-4deg)]">
        <p className="font-mono text-overline text-ink-subtle">Candidate #0142</p>
        <dl className="mt-3 flex flex-col gap-2">
          {[
            ["EXP-0", "Backend intern, Python"],
            ["PROJ-1", "Booking API, FastAPI"],
            ["LINK-GITHUB", "github.com/aisha-r"],
          ].map(([id, text]) => (
            <div key={id}>
              <dt className="font-mono text-overline text-accent">{id}</dt>
              <dd className="m-0 text-body-s text-ink">{text}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="relative -mt-2 flex flex-col items-end gap-2">
        {[
          ["github.com/…", "supported"],
          ["doi.org/10.…", "supported"],
          ["credly.com/…", "unverifiable"],
        ].map(([source, verdict]) => (
          <span
            key={source}
            className="inline-flex items-center gap-3 rounded-full border border-line-strong bg-[#08193acc] py-[7px] pl-4 pr-2 font-mono text-mono-s text-ink-secondary backdrop-blur-md"
          >
            {source}
            <VerdictBadge verdict={verdict as "supported" | "unverifiable"} />
          </span>
        ))}
      </div>
    </div>
  );
}

export function HeroVisual() {
  return (
    <>
      <Scene />
      <Compact />
    </>
  );
}
