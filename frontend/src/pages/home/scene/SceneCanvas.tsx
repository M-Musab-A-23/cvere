// The 3D scene. This file and everything it imports from three.js is loaded with a dynamic
// import, so it lives in its own chunk and the main bundle never contains it. The rest of the page
// only imports types from here, and the pure data in poses.ts and track.ts.
//
// Performance rules (the Phase 4 budget):
//  - pixel ratio capped at 1.5
//  - the render loop stops when the canvas is off screen or the tab is hidden
//  - the story variant also stops once it has settled, and wakes on the next scroll
//  - no textures and no model files: every shape is built from basic geometry
//  - everything is disposed when the component unmounts or the context is lost
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import {
  AmbientLight,
  BufferAttribute,
  BufferGeometry,
  Color,
  DirectionalLight,
  ExtrudeGeometry,
  Group,
  LineBasicMaterial,
  LineSegments,
  Material,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  PerspectiveCamera,
  PlaneGeometry,
  Scene,
  Shape,
  SphereGeometry,
  TorusGeometry,
  WebGLRenderer,
} from "three";
import { BAND_WIDTHS, CLAIM_COUNT, HERO_STEP, bandFrames, claimFrames, cvFrames, lensFrames, namePlateFrames, orbFrames, reviewFrames } from "./poses";
import { type Pose, samplePose } from "./track";

export type SceneVariant = "hero" | "story";

export type SceneHandle = {
  /** Set the scroll position, 0 (Parse) to 5 (Decide). Only the story variant follows it. */
  setProgress: (progress: number) => void;
};

type Props = {
  variant: SceneVariant;
  /** Called after the first frame is on screen. */
  onReady?: () => void;
  /** Called when WebGL cannot start or the context is lost; the page falls back to the static art. */
  onFail?: () => void;
  className?: string;
};

// Design-system colours (tokens.css), as numbers.
const ACCENT = new Color("#38bdf8");
const NEUTRAL = new Color("#8fa3c7");
const CARD = 0x0e2247;
const LINE = 0x3a5688;

/** Never more than 1.5, whatever the display reports. */
export const MAX_DPR = 1.5;
export function cappedPixelRatio(devicePixelRatio: number): number {
  return Math.min(devicePixelRatio || 1, MAX_DPR);
}

function roundedRect(w: number, h: number, r: number): Shape {
  const s = new Shape();
  const x = -w / 2;
  const y = -h / 2;
  s.moveTo(x + r, y);
  s.lineTo(x + w - r, y);
  s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + h - r);
  s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  s.lineTo(x + r, y + h);
  s.quadraticCurveTo(x, y + h, x, y + h - r);
  s.lineTo(x, y + r);
  s.quadraticCurveTo(x, y, x + r, y);
  return s;
}

type Fade = { material: Material & { opacity: number }; base: number };
type Entry = { group: Group; frames: Pose[]; fades: Fade[]; tinted: MeshBasicMaterial[] };

function build(variant: SceneVariant) {
  const disposables: { dispose: () => void }[] = [];
  const track = <T extends { dispose: () => void }>(d: T): T => (disposables.push(d), d);

  const scene = new Scene();
  scene.add(new AmbientLight(0xffffff, 1.6));
  const key = new DirectionalLight(0xbfe6ff, 2.2);
  key.position.set(-3, 4, 6);
  scene.add(key);

  const root = new Group();
  scene.add(root);
  const entries: Entry[] = [];

  const solid = (color: number, opacity: number) =>
    track(new MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.1, transparent: true, opacity }));
  const flat = (color: Color | number, opacity: number) => track(new MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }));

  const entry = (group: Group, frames: Pose[], fades: Fade[], tinted: MeshBasicMaterial[] = []): Entry => {
    const e = { group, frames, fades, tinted };
    root.add(group);
    entries.push(e);
    return e;
  };
  const fade = (material: Material & { opacity: number }): Fade => ({ material, base: material.opacity });

  const cardGeo = (w: number, h: number, r: number, depth: number) =>
    track(new ExtrudeGeometry(roundedRect(w, h, r), { depth, bevelEnabled: false, curveSegments: 6 }));
  const barGeo = track(new PlaneGeometry(1, 1));

  // A card with an accent edge and a few ruled lines, for a claim.
  const claimCard = () => {
    const g = new Group();
    const body = solid(CARD, 0.94);
    g.add(new Mesh(cardGeo(2.3, 0.5, 0.1, 0.05), body));
    const edge = flat(ACCENT, 1);
    const edgeMesh = new Mesh(barGeo, edge);
    edgeMesh.scale.set(0.06, 0.34, 1);
    edgeMesh.position.set(-1.0, 0, 0.06);
    g.add(edgeMesh);
    const lines = flat(LINE, 0.9);
    for (const [w, y] of [
      [1.45, 0.07],
      [0.95, -0.08],
    ] as const) {
      const l = new Mesh(barGeo, lines);
      l.scale.set(w, 0.07, 1);
      l.position.set(-0.28 + (w - 1.45) / 2, y, 0.06);
      g.add(l);
    }
    return { group: g, fades: [fade(body), fade(edge), fade(lines)], tinted: [edge] };
  };

  // CV page.
  {
    const g = new Group();
    const body = solid(CARD, 0.96);
    g.add(new Mesh(cardGeo(1.7, 2.3, 0.12, 0.06), body));
    const lines = flat(LINE, 0.9);
    [1, 0.78, 0.92, 0.62, 0.96, 0.7, 0.85].forEach((w, i) => {
      const l = new Mesh(barGeo, lines);
      l.scale.set(1.3 * w, 0.07, 1);
      l.position.set(-0.65 + (1.3 * w) / 2, 0.3 - i * 0.21, 0.07);
      g.add(l);
    });
    entry(g, cvFrames, [fade(body), fade(lines)]);
  }

  // The name block that Blind removes.
  {
    const g = new Group();
    const plate = flat(ACCENT, 0.9);
    const photo = new Mesh(track(new SphereGeometry(0.17, 20, 14)), plate);
    photo.position.set(-0.55, 0, 0.1);
    const name = new Mesh(barGeo, plate);
    name.scale.set(0.8, 0.1, 1);
    name.position.set(0.1, 0.04, 0.08);
    g.add(photo, name);
    entry(g, namePlateFrames, [fade(plate)], [plate]);
  }

  // Claims.
  const claims: Entry[] = [];
  for (let i = 0; i < CLAIM_COUNT; i++) {
    const c = claimCard();
    claims.push(entry(c.group, claimFrames(i), c.fades, c.tinted));
  }

  // The lens.
  {
    const g = new Group();
    const ring = flat(ACCENT, 1);
    g.add(new Mesh(track(new TorusGeometry(0.55, 0.045, 12, 48)), ring));
    const glass = flat(ACCENT, 0.12);
    g.add(new Mesh(track(new SphereGeometry(0.54, 24, 16)), glass).translateZ(-0.05));
    entry(g, lensFrames, [fade(ring), fade(glass)]);
  }

  // Evidence nodes and the lines that tie them to claims 0, 2 and 4.
  const orbs: Entry[] = [];
  const orbGeo = track(new SphereGeometry(0.17, 20, 14));
  for (let i = 0; i < 3; i++) {
    const g = new Group();
    const m = flat(ACCENT, 1);
    g.add(new Mesh(orbGeo, m));
    const halo = flat(ACCENT, 0.18);
    const haloMesh = new Mesh(orbGeo, halo);
    haloMesh.scale.setScalar(1.9);
    haloMesh.position.z = -0.01;
    g.add(haloMesh);
    orbs.push(entry(g, orbFrames(i), [fade(m), fade(halo)], [m, halo]));
  }
  const links = new BufferGeometry();
  links.setAttribute("position", new BufferAttribute(new Float32Array(3 * 2 * 3), 3));
  track(links);
  const linkMaterial = track(new LineBasicMaterial({ color: ACCENT, transparent: true, opacity: 0 }));
  const linkLines = new LineSegments(links, linkMaterial);
  linkLines.frustumCulled = false;
  root.add(linkLines);

  // Uncertainty bands.
  for (let i = 0; i < CLAIM_COUNT; i++) {
    const g = new Group();
    const rail = flat(LINE, 0.55);
    const w = BAND_WIDTHS[i];
    const base = new Mesh(barGeo, rail);
    base.scale.set(1.4, 0.05, 1);
    const band = flat(ACCENT, 0.8);
    const bar = new Mesh(barGeo, band);
    bar.scale.set(w, 0.16, 1);
    bar.position.z = 0.02;
    g.add(base, bar);
    entry(g, bandFrames(i), [fade(rail), fade(band)], [band]);
  }

  // The second reviewer.
  {
    const g = new Group();
    const m = flat(ACCENT, 1);
    g.add(new Mesh(track(new TorusGeometry(0.62, 0.04, 12, 48)), m));
    const disc = track(new SphereGeometry(0.2, 20, 14));
    const a = new Mesh(disc, m).translateX(-0.26);
    const b = new Mesh(disc, m).translateX(0.26);
    g.add(a, b);
    entry(g, reviewFrames, [fade(m)]);
  }

  // Slow orbit rings behind everything.
  const rings = new Group();
  const ringMat = flat(ACCENT, 0.16);
  for (const [r, tilt] of [
    [3.1, 1.15],
    [2.3, 1.15],
  ] as const) {
    const m = new Mesh(track(new TorusGeometry(r, 0.012, 6, 96)), ringMat);
    m.rotation.x = tilt;
    rings.add(m);
  }
  rings.position.set(0.3, 0, -1.2);
  root.add(rings);

  const tmp = new Color();
  const apply = (progress: number, time: number) => {
    for (const e of entries) {
      const p = samplePose(e.frames, progress);
      e.group.position.set(...p.p);
      e.group.rotation.set(...p.r);
      e.group.scale.setScalar(Math.max(p.s, 0.001));
      e.group.visible = p.o > 0.01;
      for (const f of e.fades) f.material.opacity = f.base * p.o;
      if (e.tinted.length) {
        tmp.copy(ACCENT).lerp(NEUTRAL, p.tone);
        for (const t of e.tinted) t.color.copy(tmp);
      }
    }
    // Ties from the evidence nodes to the claims they check, fading in with the nodes.
    const attr = links.getAttribute("position") as BufferAttribute;
    [0, 2, 4].forEach((claimIndex, i) => {
      const from = claims[claimIndex].group.position;
      const to = orbs[i].group.position;
      attr.setXYZ(i * 2, from.x + 1.15, from.y, from.z);
      attr.setXYZ(i * 2 + 1, to.x, to.y, to.z);
    });
    attr.needsUpdate = true;
    const orbOpacity = samplePose(orbs[0].frames, progress).o;
    linkMaterial.opacity = Math.max(0, orbOpacity - 0.5) * 1.4;
    linkLines.visible = linkMaterial.opacity > 0.01;

    rings.rotation.z = time * 0.05;
    // The hero drifts a little. The story holds still so it can stop rendering when settled.
    root.rotation.y = variant === "hero" ? Math.sin(time * 0.35) * 0.1 : 0;
    root.position.y = variant === "hero" ? Math.sin(time * 0.5) * 0.06 : 0;
  };

  return {
    scene,
    apply,
    dispose: () => {
      scene.traverse((o) => {
        const mesh = o as Mesh;
        if (mesh.geometry) mesh.geometry.dispose();
      });
      for (const d of disposables) d.dispose();
    },
  };
}

// The hero crops in a little tighter than the story, because its column is narrow.
const SCENE_WIDTH = { hero: 6.4, story: 7.6 } as const;
const SCENE_HEIGHT = 5.6;

const SceneCanvas = forwardRef<SceneHandle, Props>(function SceneCanvas({ variant, onReady, onFail, className }, ref) {
  const holderRef = useRef<HTMLDivElement>(null);
  const target = useRef(variant === "hero" ? HERO_STEP : 0);
  const wake = useRef<() => void>(() => {});
  const callbacks = useRef({ onReady, onFail });
  callbacks.current = { onReady, onFail };

  useImperativeHandle(
    ref,
    () => ({
      setProgress(progress) {
        if (variant === "story") {
          target.current = progress;
          wake.current();
        }
      },
    }),
    [variant]
  );

  useEffect(() => {
    const holder = holderRef.current;
    if (!holder) return;
    // The canvas is made here, not in JSX: a lost context cannot be revived on the same element,
    // and React's StrictMode runs this effect twice in development.
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-hidden", "true");
    canvas.style.cssText = "display:block;width:100%;height:100%";
    holder.appendChild(canvas);

    let renderer: WebGLRenderer;
    try {
      renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
    } catch {
      canvas.remove();
      callbacks.current.onFail?.();
      return;
    }
    renderer.setClearColor(0x000000, 0);
    const built = build(variant);
    const camera = new PerspectiveCamera(32, 1, 0.1, 60);

    let current = target.current;
    let raf = 0;
    let last = 0;
    let onScreen = true;
    let reported = false;
    let disposed = false;

    const resize = () => {
      const w = Math.max(1, holder.clientWidth);
      const h = Math.max(1, holder.clientHeight);
      const ratio = cappedPixelRatio(window.devicePixelRatio);
      renderer.setPixelRatio(ratio);
      holder.dataset.pixelRatio = String(ratio);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      const half = Math.tan((camera.fov * Math.PI) / 360);
      camera.position.set(0, 0, Math.max(SCENE_HEIGHT / 2 / half, SCENE_WIDTH[variant] / 2 / camera.aspect / half));
      camera.updateProjectionMatrix();
    };

    const draw = (time: number) => {
      built.apply(current, time);
      renderer.render(built.scene, camera);
      if (!reported) {
        reported = true;
        callbacks.current.onReady?.();
      }
    };

    const frame = (now: number) => {
      raf = 0;
      if (disposed) return;
      const dt = last ? Math.min((now - last) / 1000, 0.05) : 0.016;
      last = now;
      const gap = target.current - current;
      current = Math.abs(gap) < 0.002 ? target.current : current + gap * (1 - Math.exp(-dt * 7));
      draw(now / 1000);
      // The hero keeps drifting; the story stops once it has caught up with the scroll position.
      if (variant === "hero" || current !== target.current) raf = requestAnimationFrame(frame);
      else last = 0;
      holder.dataset.rendering = String(!!raf);
    };

    const shouldRun = () => onScreen && !document.hidden;
    // data-rendering says whether the loop is running; the end-to-end suite checks that it stops
    // off screen and in a hidden tab.
    const start = () => {
      if (!raf && shouldRun()) raf = requestAnimationFrame(frame);
      holder.dataset.rendering = String(!!raf);
    };
    const stop = () => {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      last = 0;
      holder.dataset.rendering = "false";
    };
    wake.current = start;

    const observer = new IntersectionObserver(
      ([entry]) => {
        onScreen = entry.isIntersecting;
        if (onScreen) start();
        else stop();
      },
      { rootMargin: "80px" }
    );
    observer.observe(holder);
    const onVisibility = () => (document.hidden ? stop() : start());
    document.addEventListener("visibilitychange", onVisibility);
    const sizeObserver = new ResizeObserver(() => {
      resize();
      if (!raf) draw(performance.now() / 1000);
    });
    sizeObserver.observe(holder);
    const onLost = (event: Event) => {
      event.preventDefault();
      stop();
      callbacks.current.onFail?.();
    };
    canvas.addEventListener("webglcontextlost", onLost);

    resize();
    draw(0);
    start();

    return () => {
      disposed = true;
      stop();
      wake.current = () => {};
      observer.disconnect();
      sizeObserver.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("webglcontextlost", onLost);
      built.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    };
  }, [variant]);

  return <div ref={holderRef} aria-hidden="true" className={className} />;
});

export default SceneCanvas;
