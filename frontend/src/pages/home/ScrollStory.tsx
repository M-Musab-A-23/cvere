import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Glow } from "../../components/art";
import { Icon, type IconName } from "../../components/ui";
import { cn } from "../../utils/cn";
import { LazySceneCanvas, type SceneHandle } from "./LazyScene";
import { MIN_WIDTH } from "./scene/capability";
import { STEP_COUNT, progressFromScroll, scrollOffsetForStep, stepAt } from "./scene/track";
import { useAfterIdle, useSceneEnabled } from "./useSceneEnabled";

export type StoryBeat = {
  n: string;
  label: string;
  title: string;
  body: string;
  bullets: string[];
  icon: IconName;
  visual: ReactNode;
  id?: string;
};

export function BeatCopy({ beat }: { beat: Pick<StoryBeat, "n" | "label" | "title" | "body" | "bullets"> }) {
  return (
    <div className="flex max-w-[480px] flex-col gap-5">
      <p className="flex items-center gap-3 font-mono text-overline text-ink-muted">
        <span className="text-accent">{beat.n}</span>
        <span aria-hidden="true" className="h-px w-10 bg-line-strong" />
        {beat.label}
      </p>
      <h3 className="text-h2 text-ink">{beat.title}</h3>
      <p className="text-body-m text-ink-muted">{beat.body}</p>
      <ul className="m-0 flex list-none flex-col gap-[10px] p-0 text-body-s text-ink-secondary">
        {beat.bullets.map((b) => (
          <li key={b} className="flex items-start gap-[10px]">
            <span aria-hidden="true" className="mt-[9px] h-[6px] w-[6px] shrink-0 rounded-full bg-accent" />
            {b}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Screen heights of scrolling given to each step. */
const VH_PER_STEP = 0.9;

/** The six steps as a pinned scroll story: the section is tall, its content sticks to the top of
 *  the screen, and scrolling through the extra height moves the 3D scene from Parse to Decide while
 *  the copy beside it changes. Only mounted when the device can show the 3D scene (the parent
 *  checks); otherwise the page shows the static layout instead. */
export function ScrollStory({ beats, onFail }: { beats: StoryBeat[]; onFail: () => void }) {
  const section = useRef<HTMLDivElement>(null);
  const scene = useRef<SceneHandle>(null);
  const progress = useRef(0);
  const [active, setActive] = useState(0);
  const [ready, setReady] = useState(false);
  const idle = useAfterIdle(true);

  const measure = useCallback(() => {
    const el = section.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const p = progressFromScroll(rect.top, rect.height - window.innerHeight);
    progress.current = p;
    scene.current?.setProgress(p);
    setActive(stepAt(p));
  }, []);

  useEffect(() => {
    let frame = 0;
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(() => ((frame = 0), measure()));
    };
    measure();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [measure]);

  const goTo = (step: number) => {
    const el = section.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top + window.scrollY;
    window.scrollTo({ top: top + scrollOffsetForStep(step, el.offsetHeight - window.innerHeight), behavior: "smooth" });
  };

  // An element at each step's scroll position, so a link such as /#fairness lands on the step.
  const scrollable = `calc(${STEP_COUNT * VH_PER_STEP * 100}vh - 100vh)`;

  return (
    <div ref={section} data-scroll-story="" className="relative mt-12" style={{ height: `${STEP_COUNT * VH_PER_STEP * 100}vh` }}>
      {beats.map((b, i) =>
        b.id ? (
          <span key={b.id} id={b.id} aria-hidden="true" className="pointer-events-none absolute left-0 h-px w-px" style={{ top: `calc(${scrollable} * ${i / (STEP_COUNT - 1)} + 1px)` }} />
        ) : null
      )}
      <div className="sticky top-0 grid h-screen grid-cols-[480px_600px] items-center justify-between gap-8 py-10">
        <div className="relative flex flex-col gap-8">
          <ol aria-label="Steps" className="m-0 flex list-none gap-2 p-0">
            {beats.map((b, i) => (
              <li key={b.n}>
                <button
                  type="button"
                  onClick={() => goTo(i)}
                  aria-label={`Step ${i + 1}: ${b.label}`}
                  aria-current={i === active ? "step" : undefined}
                  className={cn(
                    "focus-ring flex h-10 items-center gap-2 rounded-full border px-3 text-label-s transition-colors duration-fast ease-out",
                    i === active ? "border-accent bg-tint-accent-bg text-ink" : "border-line-subtle text-ink-muted hover:text-ink"
                  )}
                >
                  <Icon name={b.icon} size={16} className={i === active ? "text-accent" : undefined} />
                  {i === active ? b.label : <span className="font-mono text-mono-s">{b.n}</span>}
                </button>
              </li>
            ))}
          </ol>
          <div className="grid">
            {beats.map((b, i) => (
              <div
                key={b.n}
                data-step={i}
                aria-hidden={i === active ? undefined : true}
                {...(i === active ? {} : ({ inert: "" } as object))}
                className={cn(
                  "col-start-1 row-start-1 transition-[opacity,transform,filter] duration-enter ease-out motion-reduce:transition-none",
                  i === active ? "translate-y-0 opacity-100 blur-0" : i < active ? "-translate-y-4 opacity-0 blur-sm" : "translate-y-4 opacity-0 blur-sm"
                )}
              >
                <BeatCopy beat={b} />
              </div>
            ))}
          </div>
        </div>

        <div aria-hidden="true" className="glass-panel relative h-[520px] overflow-hidden !rounded-[32px] !bg-[#06122e]/90">
          <Glow className="absolute left-1/2 top-1/2 h-[480px] w-[480px] -translate-x-1/2 -translate-y-1/2 text-accent" strength={0.2} />
          {/* The static illustration of the current step shows until the 3D scene has drawn. */}
          <div className={cn("absolute inset-0 flex items-center justify-center transition-opacity duration-base ease-out", ready && "opacity-0")}>
            {beats.map((b, i) => (
              <div key={b.n} className={cn("absolute", i !== active && "hidden")}>
                {b.visual}
              </div>
            ))}
          </div>
          {idle && (
            <div className={cn("absolute inset-0 transition-opacity duration-base ease-out", ready ? "opacity-100" : "opacity-0")}>
              <LazySceneCanvas
                ref={scene}
                variant="story"
                className="block h-full w-full"
                onReady={() => {
                  setReady(true);
                  scene.current?.setProgress(progress.current);
                }}
                onFail={() => {
                  setReady(false);
                  onFail();
                }}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/** Whether the page should use the pinned story: a device that can show the scene, in a window
 *  wide enough for two columns. */
export function useStoryEnabled(): boolean {
  return useSceneEnabled(MIN_WIDTH.story);
}
