import { type ReactNode, useCallback, useLayoutEffect, useRef, useState } from "react";
import { cn } from "../../utils/cn";
import { DocLines, Glow, LensRing, Orbits } from "../../components/art";
import { Badge, ClaimCard, VerdictBadge } from "../../components/ui";
import { LazySceneCanvas } from "./LazyScene";
import { MIN_WIDTH } from "./scene/capability";
import { useAfterIdle, useSceneEnabled } from "./useSceneEnabled";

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

const SCENE_W = 640;
const SCENE_H = 620;

/** The wide scene: a CV card, three claim cards, an agent lens and the evidence it checks. This is
 *  the static version of the hero. It is the fallback whenever the 3D scene is not shown, and the
 *  placeholder while the 3D code loads. It is drawn at 640 by 620 and scaled to the column. */
function Scene() {
  return (
    <div className="relative h-[620px] w-[640px]" aria-hidden="true">
      <Glow className="absolute left-[70px] top-[50px] h-[520px] w-[520px] text-accent" strength={0.35} />
      <Glow className="absolute left-[330px] top-[330px] h-[300px] w-[300px] text-accent" strength={0.2} />
      <Orbits className="absolute left-[40px] top-[30px] text-accent" />

      <div className="glass-card absolute left-[50px] top-[170px] h-[247px] w-[268px] p-[23px] [transform:rotate(7deg)]">
        <p className="font-mono text-overline text-accent">Candidate #0142</p>
        <DocLines rows={[100, 77, 92, 62, 97, 72, 87]} className="mt-3 text-line-strong" />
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

      <span className="absolute left-[470px] top-[230px] h-[150px] w-[150px] overflow-hidden rounded-full backdrop-blur-[3px]">
        <LensRing className="h-full w-full text-accent" />
      </span>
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

/** The scene frame: as wide as its column (never wider than the drawing), with the aspect ratio of
 *  the drawing. The static scene is scaled to fit; the 3D canvas, when shown, fills the same box. */
function SceneFrame() {
  const box = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  const measure = useCallback(() => {
    const w = box.current?.clientWidth;
    if (w) setScale(Math.min(1, w / SCENE_W));
  }, []);
  useLayoutEffect(() => {
    measure();
    if (typeof ResizeObserver === "undefined" || !box.current) return;
    const ro = new ResizeObserver(measure);
    ro.observe(box.current);
    return () => ro.disconnect();
  }, [measure]);

  const capable = useSceneEnabled(MIN_WIDTH.hero);
  const idle = useAfterIdle(capable);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const live = capable && idle && !failed;

  return (
    <div ref={box} className="relative mx-auto hidden w-full max-w-[640px] lg:block" style={{ height: SCENE_H * scale }} aria-hidden="true">
      <div
        className={cn("origin-top-left transition-opacity duration-base ease-out", ready && "opacity-0")}
        style={{ width: SCENE_W, height: SCENE_H, transform: `scale(${scale})` }}
      >
        <Scene />
      </div>
      {live && (
        // The 3D holder is bigger than the column: it bleeds past it (by the page gutter at the
        // sides, a little more above and below) so that nothing is cut at its edge. The camera is
        // fitted to this box, and the box ignores the pointer.
        <div className={cn("pointer-events-none absolute -inset-x-6 -inset-y-10 transition-opacity duration-base ease-out xl:-inset-x-10", ready ? "opacity-100" : "opacity-0")}>
          <Glow className="absolute inset-0 text-accent" strength={0.28} />
          <LazySceneCanvas
            variant="hero"
            className="absolute inset-0"
            onReady={() => setReady(true)}
            onFail={() => {
              setFailed(true);
              setReady(false);
            }}
          />
        </div>
      )}
    </div>
  );
}

/** The narrow version: one panel with the CV and its claims, and the evidence checks beneath. */
function Compact() {
  return (
    <div className="glass-panel relative overflow-hidden !rounded-[28px] p-5 lg:hidden" aria-hidden="true">
      <Glow className="absolute left-1/2 top-1/3 h-[260px] w-[260px] -translate-x-1/2 text-accent" strength={0.25} />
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
      <SceneFrame />
      <Compact />
    </>
  );
}
