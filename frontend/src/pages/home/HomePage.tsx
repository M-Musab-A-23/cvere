import { type ReactNode, useCallback, useState } from "react";
import { Glow } from "../../components/art";
import { Container } from "../../components/Container";
import { Badge, ButtonLink, Icon, type IconName } from "../../components/ui";
import { DEMO_HREF, DOCS } from "../../site";
import { cn } from "../../utils/cn";
import { AssessVisual, BlindVisual, DecideVisual, ParseVisual, RankVisual, VerifyVisual, VisualFrame } from "./BeatVisuals";
import { HeroVisual } from "./HeroVisual";
import { BeatCopy, ScrollStory, type StoryBeat, useStoryEnabled } from "./ScrollStory";

function Overline({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn("text-overline text-accent", className)}>{children}</p>;
}

function Hero() {
  return (
    // From laptop size up, in a window at least 720px tall, the section fills the space below the
    // floating nav (24px above it and 64px tall: 88px) and centres its content in it, so the gap
    // under the nav and the gap above the window's bottom edge match. On shorter windows it is its
    // natural height with a fixed padding. The 3D scene is out of the flow and centred on the
    // text, so its height never decides the layout.
    <section className="flex flex-col justify-center py-12 lg:py-14 lg:[@media(min-height:720px)]:min-h-[calc(100svh-88px)]">
      <Container className="grid items-center gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,380px)] lg:gap-8 xl:grid-cols-[minmax(0,1fr)_440px]">
      <div data-hero-content className="flex flex-col items-start gap-7">
        <p className="inline-flex items-center gap-[10px] rounded-full border border-line-subtle bg-glass px-3 py-[7px] text-label-s text-ink-secondary backdrop-blur-md">
          <Badge tone="accent" className="hidden sm:inline-flex">New</Badge>
          <Icon name="shield-check" size={16} className="text-accent sm:hidden" />
          <span className="hidden sm:inline">Evidence-based screening that runs on your own servers</span>
          <span className="sm:hidden">Evidence-based screening on your own servers</span>
        </p>
        {/* Two lines from tablet up: the break is explicit, and the type size is the largest that
            lets the longer line fit its column. Phones let it wrap. */}
        <h1 className="text-h1 text-ink sm:text-display-l xl:text-display-xl">
          Hire on <span className="text-accent">evidence</span>,<br className="hidden sm:inline" /> not on keywords.
        </h1>
        <p className="max-w-[540px] text-body-m text-ink-muted lg:text-body-l">
          CVere’s AI agents read every CV like a careful reviewer: they break it into claims, check each one against
          public evidence, and explain every score. Names never reach the model, and a person makes every decision.
        </p>
        <div className="flex w-full flex-col gap-[14px] sm:w-auto sm:flex-row">
          <ButtonLink to={DEMO_HREF} size="L">
            Book a demo
          </ButtonLink>
          <ButtonLink to="/#how-it-works" size="L" variant="secondary">
            See how it works
          </ButtonLink>
        </div>
        <ul className="m-0 flex list-none flex-wrap gap-x-6 gap-y-2 p-0 text-label-s text-ink-muted">
          {(
            [
              ["cpu", "No external AI APIs"],
              ["eye-off", "Blind by design"],
              ["users", "Human in the loop"],
            ] as [IconName, string][]
          ).map(([icon, text]) => (
            <li key={text} className="flex items-center gap-2">
              <Icon name="check-circle" size={16} className="hidden text-accent md:block" />
              <Icon name={icon} size={16} className="md:hidden" />
              {text}
            </li>
          ))}
        </ul>
      </div>
      <div className="relative">
        <div className="lg:absolute lg:inset-x-0 lg:top-1/2 lg:-translate-y-1/2">
          <HeroVisual />
        </div>
      </div>
      </Container>
    </section>
  );
}

const beats: StoryBeat[] = [
  {
    n: "01",
    icon: "file-text",
    label: "Parse",
    title: "Every CV becomes a set of checkable claims.",
    body: "The parser reads the PDF on your own server and turns it into short, specific claims, each with an ID you can trace back to the original text.",
    bullets: [
      "Education, experience, projects, skills and links",
      "Empty and duplicate entries removed",
      "Scanned PDFs flagged instead of guessed",
    ],
    visual: <ParseVisual />,
  },
  {
    n: "02",
    icon: "cpu",
    label: "Assess",
    title: "Specialist agents score each section against your rubric.",
    body: "Separate agents read education, experience, projects, skills and credentials. Each one answers yes or no questions for every rubric level, and every score cites the claims behind it.",
    bullets: [
      "No score without cited evidence",
      "“Insufficient evidence” is shown, never a silent 1",
      "Must-have gaps flagged for a person to review",
    ],
    visual: <AssessVisual />,
  },
  {
    n: "03",
    icon: "shield-check",
    label: "Verify",
    title: "Claims are checked against the evidence candidates link.",
    body: "CVere follows only the links a candidate provides: GitHub repositories, certificate pages and DOIs. A failed check means unverifiable, never false, and a mismatch becomes a question for the interview.",
    bullets: [
      "GitHub ownership and commit history",
      "Certificate pages and publication records",
      "Every request logged; works offline when switched off",
    ],
    visual: <VerifyVisual />,
  },
  {
    n: "04",
    icon: "eye-off",
    label: "Blind",
    id: "fairness",
    title: "Names never reach the model.",
    body: "Before any claim is scored, CVere removes names, contact details, pronouns, photos and nationality. Swapping a candidate’s name changes nothing the model sees.",
    bullets: [
      "Tested on 168 name and pronoun swaps: 100% identical prompts",
      "Identity revealed only when a recruiter asks, and logged",
      "Prestige of a university is never a scoring signal",
    ],
    visual: <BlindVisual />,
  },
  {
    n: "05",
    icon: "bar-chart",
    label: "Rank",
    title: "Ranked with honest uncertainty.",
    body: "Candidates are grouped into tiers with an uncertainty band. When two candidates’ bands overlap, CVere shows them as tied instead of pretending one point matters.",
    bullets: [
      "Strong, possible, insufficient evidence or unlikely",
      "Weight-sensitivity check on every ranking",
      "Coverage shown next to every score",
    ],
    visual: <RankVisual />,
  },
  {
    n: "06",
    icon: "scale",
    label: "Decide",
    title: "A person makes every decision.",
    body: "CVere prepares the decision packet: CV evidence and interview scores side by side, open questions and the panel’s view. Offers need a second reviewer, and candidates can ask for a human review.",
    bullets: [
      "Four-eyes approval for every offer",
      "Decisions against the panel need a stated reason",
      "Feedback and review requests for every candidate",
    ],
    visual: <DecideVisual />,
  },
];

// The stacked cards shown below the xl breakpoint, where the wide illustrations do not fit. The
// same six steps as the illustrated version, with no pinning or scroll effects.
const compactSteps: { n: string; label: string; icon: IconName; text: string }[] = [
  { n: "01", label: "Parse", icon: "file-text", text: "Every CV becomes a set of checkable claims, read on your own server." },
  { n: "02", label: "Assess", icon: "cpu", text: "Specialist agents score each rubric dimension and cite the claims behind every level." },
  { n: "03", label: "Verify", icon: "shield-check", text: "Links are checked against GitHub, Crossref and Credly. Unreachable is never treated as negative." },
  { n: "04", label: "Blind", icon: "eye-off", text: "Names, contact details and pronouns are removed before any claim is scored." },
  { n: "05", label: "Rank", icon: "bar-chart", text: "Candidates are grouped into tiers with an uncertainty band, and ties are shown as ties." },
  { n: "06", label: "Decide", icon: "scale", text: "Recruiters see ranked, blind shortlists with reasons, and every decision needs a person." },
];

function HowItWorks() {
  // The pinned 3D story needs a capable device and a wide window. Everywhere else (phones, tablets,
  // low-end devices, reduced motion, no WebGL) the six steps are the stacked cards below xl and the
  // static illustrated rows at xl, with no pinning and no scroll effects.
  const storyCapable = useStoryEnabled();
  const [storyFailed, setStoryFailed] = useState(false);
  const onStoryFail = useCallback(() => setStoryFailed(true), []);
  const pinned = storyCapable && !storyFailed;
  return (
    <section id="how-it-works" aria-labelledby="how-title" className="scroll-mt-6 py-16 xl:py-24">
      <Container>
        <div className="mx-auto flex max-w-[760px] flex-col gap-4 xl:items-center xl:text-center">
          <Overline>How CVere works</Overline>
          <h2 id="how-title" className="text-h2 text-ink sm:text-h1">
            From CV to decision, every step shows its working.
          </h2>
          <p className="hidden max-w-[640px] text-body-m text-ink-muted xl:block">
            {pinned
              ? "Scroll through the pipeline. Each stage is a step the 3D scene animates, and each one leaves a record a recruiter can open."
              : "Six stages from upload to decision, and each one leaves a record a recruiter can open."}
          </p>
        </div>

        <ol className="m-0 mt-10 grid list-none gap-4 p-0 md:grid-cols-2 xl:hidden">
          {compactSteps.map((s) => (
            <li key={s.n} className="glass-panel flex gap-4 !rounded-card p-5">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[12px] bg-tint-accent-bg text-accent">
                <Icon name={s.icon} size={20} />
              </span>
              <div className="flex flex-col gap-1">
                <p className="text-h4 text-ink">
                  <span className="mr-2 font-mono text-mono-s text-ink-subtle">{s.n}</span>
                  {s.label}
                </p>
                <p className="text-body-s text-ink-muted">{s.text}</p>
              </div>
            </li>
          ))}
        </ol>

        {pinned && <ScrollStory beats={beats} onFail={onStoryFail} />}

        {!pinned && (
          <div className="mt-20 hidden flex-col gap-[120px] xl:flex">
            {beats.map((b, i) => (
              <div
                key={b.n}
                id={b.id}
                className={cn("grid items-center justify-between", i % 2 === 1 ? "grid-cols-[600px_480px]" : "grid-cols-[480px_600px]", b.id && "scroll-mt-6")}
              >
                <div className={cn(i % 2 === 1 && "order-2")}>
                  <BeatCopy beat={b} />
                </div>
                <div className={cn(i % 2 === 1 && "order-1")}>
                  <VisualFrame>{b.visual}</VisualFrame>
                </div>
              </div>
            ))}
          </div>
        )}
      </Container>
    </section>
  );
}

// Only what evaluation/README.md states, in its own words.
const metrics = [
  { value: "0.94", label: "pairwise ordering accuracy", note: "Hybrid run with qwen2.5:3b on 12 labelled CVs" },
  { value: "0.88", label: "Kendall tau", note: "Hybrid run with qwen2.5:3b on 12 labelled CVs" },
  { value: "5/5", label: "acceptance targets met", note: "Hybrid run, 2 dimensions per call" },
  { value: "100%", label: "variants with byte-identical prompts", note: "168 of 168 name and pronoun variants" },
];

function Proof() {
  return (
    <section aria-labelledby="proof-title" className="py-12 xl:py-16">
      <Container className="flex flex-col gap-8">
        <div className="flex max-w-[720px] flex-col gap-3">
          <Overline>Measured, not claimed</Overline>
          <h2 id="proof-title" className="text-h3 text-ink sm:text-h2">
            Numbers from our own evaluation, with the method published.
          </h2>
        </div>
        <ul className="m-0 grid list-none grid-cols-1 gap-5 p-0 sm:grid-cols-2 lg:grid-cols-4">
          {metrics.map((m) => (
            <li key={m.label} className="glass-card flex flex-col gap-2 p-6">
              <p className="font-heading text-[56px] font-medium leading-none tracking-[-0.03em] text-accent">{m.value}</p>
              <p className="text-label-m text-ink">{m.label}</p>
              <p className="text-label-s text-ink-muted">{m.note}</p>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}

const stages = [
  ["01", "Post", "Rubric drafted from the job, approved by you"],
  ["02", "Apply", "Careers page shows what is assessed"],
  ["03", "Screen", "Claims, evidence and section scores"],
  ["04", "Shortlist", "Tiers, ties and reasons for overrides"],
  ["05", "Schedule", "Candidates book their own slot"],
  ["06", "Interview", "Tailored kits and independent scorecards"],
  ["07", "Decide", "Packet, approval, offer and feedback"],
];

function Pipeline() {
  return (
    <section aria-labelledby="pipeline-title" className="py-12 xl:py-16">
      <Container className="flex flex-col gap-8">
        <div className="flex max-w-[720px] flex-col gap-3">
          <Overline>One workspace</Overline>
          <h2 id="pipeline-title" className="text-h3 text-ink sm:text-h2">
            The whole hiring pipeline, end to end.
          </h2>
        </div>
        <ol className="m-0 grid list-none grid-cols-2 gap-3 p-0 sm:grid-cols-4 lg:grid-cols-7">
          {stages.map(([n, name, text]) => (
            <li key={n} className="glass-card flex flex-col gap-2 !rounded-lg p-[19px]">
              <span className="font-mono text-mono-s text-ink-subtle">{n}</span>
              <span className="font-heading text-h4 text-ink">{name}</span>
              <span className="text-label-s text-ink-muted">{text}</span>
            </li>
          ))}
        </ol>
      </Container>
    </section>
  );
}

function Cta() {
  return (
    <section aria-labelledby="cta-title" className="py-12 xl:py-16">
      <Container>
        <div className="glass-panel relative hidden overflow-hidden !rounded-[32px] px-8 py-[72px] text-center md:block">
          <Glow className="absolute left-1/2 top-1/2 h-[300px] w-[700px] -translate-x-1/2 -translate-y-1/2 text-accent" strength={0.4} />
          <div className="relative mx-auto flex max-w-[760px] flex-col items-center gap-5">
            <h2 id="cta-title" className="text-h1 text-ink">
              See your next hire’s evidence, not just their keywords.
            </h2>
            <p className="max-w-[560px] text-body-m text-ink-muted">
              Run CVere on your own job posting with sample CVs, on your own machine.
            </p>
            <div className="mt-2 flex gap-[14px]">
              <ButtonLink to={DEMO_HREF} size="L">
                Book a demo
              </ButtonLink>
              <ButtonLink to={DOCS.evaluation} size="L" variant="secondary">
                Read the evaluation
              </ButtonLink>
            </div>
          </div>
        </div>
        <div className="glass-card flex flex-col gap-4 !rounded-[28px] p-6 md:hidden">
          <h2 className="text-h3 text-ink">See a ranked shortlist in ten minutes.</h2>
          <p className="text-body-s text-ink-muted">Upload a job description and five CVs. Nothing leaves your server.</p>
          <ButtonLink to={DEMO_HREF} size="L">
            Book a demo
          </ButtonLink>
        </div>
      </Container>
    </section>
  );
}

export default function HomePage() {
  return (
    <>
      <Hero />
      <HowItWorks />
      <Proof />
      <Pipeline />
      <Cta />
    </>
  );
}
