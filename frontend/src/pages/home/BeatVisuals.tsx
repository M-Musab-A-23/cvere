import type { ReactNode } from "react";
import { Badge, ClaimCard, buttonClasses, type BadgeTone } from "../../components/ui";
import { cn } from "../../utils/cn";

/** The dark glass panel each "how it works" step shows its illustration in. Purely visual: the
 *  copy beside it says the same thing, so it is hidden from assistive technology. */
export function VisualFrame({ children }: { children: ReactNode }) {
  return (
    <div
      aria-hidden="true"
      className="glass-panel relative flex h-[400px] items-center justify-center overflow-hidden !rounded-[32px]"
    >
      <span className="absolute left-1/2 top-1/2 h-[420px] w-[420px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(circle,#38bdf833_0%,transparent_70%)]" />
      <div className="relative">{children}</div>
    </div>
  );
}

function Pips({ level }: { level: number }) {
  return (
    <span className="flex gap-[5px]">
      {[1, 2, 3, 4, 5].map((n) => (
        <span key={n} className={cn("h-2 w-[22px] rounded-[4px]", n <= level ? "bg-accent" : "bg-line-strong")} />
      ))}
    </span>
  );
}

const mono = "font-mono text-mono-s";

export function ParseVisual() {
  const claims: [string, string][] = [
    ["EDU-0", "BSc Computer Science, 2021–2025"],
    ["EXP-0", "Backend intern, 8 months, Python"],
    ["PROJ-1", "Booking API with FastAPI"],
    ["SKILL-DOCKER", "Docker"],
    ["LINK-GITHUB", "github.com/aisha-r"],
  ];
  return (
    <div className="flex w-[560px] items-center gap-6">
      <div className="glass-card h-[190px] w-[170px] shrink-0 p-[19px]">
        <p className={cn(mono, "text-ink-subtle")}>CV.PDF</p>
        <div className="mt-3 flex flex-col gap-[10px]">
          {[130, 100, 120, 80, 125, 90, 110, 70].map((w, i) => (
            <span key={i} className="block h-[7px] rounded-full bg-line-strong" style={{ width: w }} />
          ))}
        </div>
      </div>
      <svg width="28" height="14" viewBox="0 0 28 14" fill="none" className="shrink-0 text-[#5b8def]">
        <path d="M0 7h26M20 1l6 6-6 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <ul className="m-0 flex list-none flex-col gap-[10px] p-0">
        {claims.map(([id, text]) => (
          <li
            key={id}
            className="glass-card flex w-fit items-center gap-[10px] whitespace-nowrap !rounded-[12px] px-[15px] py-[10px] text-body-s text-ink"
          >
            <span className={cn(mono, "text-accent")}>{id}</span>
            {text}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AssessVisual() {
  const rows: [string, string, number | null][] = [
    ["Python proficiency", "Experience agent · cites EXP-0, PROJ-1", 4],
    ["API experience", "Projects agent · cites PROJ-1", 4],
    ["PostgreSQL", "Projects agent · cites PROJ-1", 3],
    ["Docker", "Skills agent · only listed as a skill", 2],
    ["Cloud experience", "Credentials agent · insufficient evidence", null],
  ];
  return (
    <div className="glass-card flex w-[500px] flex-col gap-[14px] p-[23px]">
      {rows.map(([name, by, level]) => (
        <div key={name} className="flex items-center justify-between gap-4">
          <div className="flex min-w-0 flex-col gap-[2px]">
            <span className="text-label-m text-ink">{name}</span>
            <span className="text-label-s text-ink-muted">{by}</span>
          </div>
          {level === null ? <Badge tone="neutral">Insufficient evidence</Badge> : <Pips level={level} />}
        </div>
      ))}
    </div>
  );
}

function Source({ source, detail, className }: { source: string; detail: string; className?: string }) {
  return (
    <div className={cn("glass-card absolute !rounded-[12px] border-accent px-[15px] py-[11px]", className)}>
      <p className={cn(mono, "text-ink")}>{source}</p>
      <p className="text-label-s text-ink-muted">{detail}</p>
    </div>
  );
}

export function VerifyVisual() {
  return (
    <div className="relative h-[400px] w-[600px]">
      <svg className="absolute inset-0" width="600" height="400" viewBox="0 0 600 400" fill="none">
        <path d="M180 92 C 220 120, 280 120, 300 150" stroke="#5b8def" strokeWidth="1.5" />
        <path d="M490 122 C 520 170, 480 190, 450 200" stroke="#5b8def" strokeWidth="1.5" />
        <path d="M300 262 C 330 290, 390 300, 420 330" stroke="#8b9ab4" strokeWidth="1.5" strokeDasharray="4 4" />
      </svg>
      <Source source="github.com/aisha-r/booking-api" detail="owner · 214 commits" className="left-[40px] top-[30px]" />
      <Source source="api.crossref.org" detail="title and author match" className="left-[420px] top-[60px]" />
      <div className="absolute left-[150px] top-[150px] w-[300px]">
        <ClaimCard claimId="PROJ-1" verdict="supported" claim="Built an async booking API with PostgreSQL and 140 tests." />
      </div>
      <Source
        source="credly.com/badges/…"
        detail="page not reachable → unverifiable"
        className="left-[330px] top-[320px] !border-line-strong"
      />
    </div>
  );
}

export function BlindVisual() {
  return (
    <div className="flex w-[540px] flex-col items-center gap-8">
      <div className="flex items-center gap-[10px]">
        <div className="glass-card h-[168px] w-[230px] p-[21px]">
          <p className="font-mono text-overline text-ink-subtle">As submitted</p>
          <p className="mt-3 font-heading text-h4 text-ink">Ayesha Rahman</p>
          <p className="mt-2 text-body-s text-ink-muted">
            ayesha.r@mail.com · +92 3xx
            <br />
            “She built the booking API…”
          </p>
        </div>
        <svg width="36" height="14" viewBox="0 0 36 14" fill="none" className="shrink-0 text-[#5b8def]">
          <path d="M0 7h34M28 1l6 6-6 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <div className="glass-card h-[168px] w-[250px] border-accent p-[21px]">
          <p className="font-mono text-overline text-accent">What the model sees</p>
          <p className="mt-3 font-heading text-h4 text-ink">Candidate #0142</p>
          <p className="mt-2 text-body-s text-ink-secondary">
            [contact removed]
            <br />
            “The candidate built the booking API…”
          </p>
        </div>
      </div>
      <span className="inline-flex items-center gap-[6px] rounded-full border border-tint-success-border bg-tint-success-bg px-[10px] py-1 text-label-s text-status-success">
        <span className="h-[6px] w-[6px] rounded-full bg-current" />
        168 / 168 prompts identical
      </span>
    </div>
  );
}

export function RankVisual() {
  const rows: { id: string; from: number; to: number; tone: BadgeTone; label: string; note?: string; bar: string }[] = [
    { id: "#0142", from: 72, to: 90, tone: "accent", label: "Strong match", bar: "bg-accent" },
    { id: "#0087", from: 58, to: 76, tone: "info", label: "Possible", note: "tied 2–3", bar: "bg-status-info" },
    { id: "#0113", from: 55, to: 73, tone: "info", label: "Possible", note: "tied 2–3", bar: "bg-status-info" },
    { id: "#0021", from: 30, to: 54, tone: "neutral", label: "Insufficient evidence", bar: "bg-ink-subtle" },
    { id: "#0164", from: 10, to: 22, tone: "danger", label: "Unlikely", bar: "bg-status-danger" },
  ];
  return (
    <div className="glass-card flex w-[520px] flex-col gap-3 p-[21px]">
      {rows.map((r) => (
        <div key={r.id} className="flex items-center gap-4">
          <span className={cn(mono, "w-[130px] shrink-0 text-ink")}>Candidate {r.id}</span>
          <span className="relative h-2 w-[170px] shrink-0 rounded-full bg-line-strong">
            <span className={cn("absolute top-0 h-2 rounded-full", r.bar)} style={{ left: `${r.from}%`, width: `${r.to - r.from}%` }} />
          </span>
          <Badge tone={r.tone}>{r.label}</Badge>
          {r.note && <span className="text-label-s text-ink-muted">{r.note}</span>}
        </div>
      ))}
    </div>
  );
}

export function DecideVisual() {
  return (
    <div className="glass-card flex w-[380px] flex-col gap-3 p-[21px]">
      <p className="font-mono text-overline text-ink-subtle">Decision packet · Candidate #0142</p>
      <div className="flex gap-6">
        {[
          ["73", "CV fit"],
          ["4.2 / 5", "Interview"],
          ["77", "Combined"],
        ].map(([v, l]) => (
          <div key={l}>
            <p className="font-heading text-h2 leading-none text-ink">{v}</p>
            <p className="mt-1 text-label-s text-ink-muted">{l}</p>
          </div>
        ))}
      </div>
      <div>
        <Badge tone="warning">Interviewers disagree: Python</Badge>
      </div>
      <div className="flex gap-[10px]">
        <span className={buttonClasses("primary", "M")}>Propose offer</span>
        <span className={buttonClasses("secondary", "M", "!bg-white !text-[#0b1324]")}>Reject with feedback</span>
      </div>
      <p className="text-label-s text-ink-muted">Needs approval from a second admin</p>
    </div>
  );
}
