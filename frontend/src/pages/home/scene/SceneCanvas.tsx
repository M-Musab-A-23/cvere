// The 3D scene. This file and everything it imports from three.js is loaded with a dynamic
// import, so it lives in its own chunk and the main bundle never contains it. The rest of the page
// only imports types from here, and the pure data in poses.ts and track.ts.
//
// How it is drawn: one camera, two layers.
//  - WebGL (canvas, behind): the evidence discs, the connectors, the score bars and the rings.
//  - CSS 3D (above): the CV, the claim cards, the lens and the labels, which are real HTML
//    (SceneSlots.tsx) positioned by the same camera, so their text stays sharp and in the design
//    system's fonts. Their poses are in scene units; the CSS layer works in pixels, so positions are
//    multiplied by PX_PER_UNIT and its camera is a copy of the WebGL camera at that scale.
//
// Performance rules (the Phase 4 budget):
//  - pixel ratio capped at 1.5
//  - the render loop stops when the holder is off screen or the tab is hidden
//  - the story variant also stops once it has settled, and wakes on the next scroll or pointer move
//  - no textures and no model files: every shape is basic geometry
//  - everything is removed and disposed when the component unmounts or the context is lost
//
// Framing: the holder is allowed to be larger than the column it sits in. The camera is fitted so
// that every object, in every pose, at the extremes of the float and parallax, stays inside it;
// `data-fit` on the holder says whether that held (the end-to-end suite checks it).
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  BufferAttribute,
  BufferGeometry,
  CircleGeometry,
  Color,
  Group,
  LineBasicMaterial,
  LineSegments,
  Mesh,
  MeshBasicMaterial,
  Object3D,
  PerspectiveCamera,
  PlaneGeometry,
  RingGeometry,
  Scene,
  TorusGeometry,
  Vector3,
  WebGLRenderer,
} from "three";
import { CSS3DObject, CSS3DRenderer } from "three/examples/jsm/renderers/CSS3DRenderer.js";
import {
  BANDS,
  CLAIM_COUNT,
  EVIDENCE,
  EVIDENCE_CLAIM,
  PX_PER_UNIT,
  RING_RADII,
  WIDTHS,
  bandFrames,
  bandHero,
  claimFrames,
  claimHero,
  cvFrames,
  cvHero,
  lensFrames,
  lensHero,
  orbFrames,
  orbHero,
  pillFrames,
  pillHero,
  reviewFrames,
  reviewHero,
} from "./poses";
import { SLOT_IDS, Slot, slotWidth } from "./SceneSlots";
import { type Pose, STEP_COUNT, clamp, samplePose } from "./track";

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

// Design-system colours (tokens.css).
const ACCENT = new Color("#38bdf8");
const ACCENT_SOFT = new Color("#7dd3fc");
const NEUTRAL = new Color("#94a3b8");
const NEUTRAL_SOFT = new Color("#cbd5e1");
const RAIL = 0x5f78a8;

/** Never more than 1.5, whatever the display reports. */
export const MAX_DPR = 1.5;
export function cappedPixelRatio(devicePixelRatio: number): number {
  return Math.min(devicePixelRatio || 1, MAX_DPR);
}

/** What the camera must be able to see, in scene units, with a little air around it. */
const FRAME = { hero: { w: 6.3, h: 5.0 }, story: { w: 8.2, h: 6.3 } } as const;
/** How far the camera drifts: pointer parallax (units) and the idle float (units). */
const PARALLAX = { x: 0.3, y: 0.2 } as const;
const FLOAT = { x: 0.1, y: 0.07 } as const;

type Placed = { frames: Pose[]; hero: Pose };

/** One object in the scene: a WebGL group or a CSS 3D element, and its poses. */
type Entry = Placed & {
  obj: Object3D;
  css?: { el: HTMLElement; id: string };
  /** WebGL materials that fade with the pose, with their full opacity. */
  fades: { m: MeshBasicMaterial | LineBasicMaterial; base: number }[];
  /** Materials recoloured by the pose's tone. */
  tinted: { m: MeshBasicMaterial; accent: Color; neutral: Color }[];
  /** Last values written to the element, so it is only touched when something changed. */
  last?: string;
};

function build() {
  const disposables: { dispose: () => void }[] = [];
  const track = <T extends { dispose: () => void }>(d: T): T => (disposables.push(d), d);

  const scene = new Scene();
  const cssScene = new Scene();
  const entries: Entry[] = [];
  const els = new Map<string, HTMLElement>();

  const flat = (color: Color | number, opacity: number) => track(new MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }));
  const fade = (m: MeshBasicMaterial | LineBasicMaterial) => ({ m, base: m.opacity });
  const plane = track(new PlaneGeometry(1, 1));

  const addGl = (group: Group, placed: Placed, fades: Entry["fades"], tinted: Entry["tinted"] = []) => {
    scene.add(group);
    const e: Entry = { ...placed, obj: group, fades, tinted };
    entries.push(e);
    return e;
  };
  const addCss = (id: string, placed: Placed) => {
    const el = document.createElement("div");
    el.dataset.sceneEl = id;
    el.style.cssText = `width:${id.startsWith("pill") ? "max-content" : `${slotWidth(id)}px`};pointer-events:none;will-change:transform,opacity`;
    els.set(id, el);
    const obj = new CSS3DObject(el);
    cssScene.add(obj);
    const e: Entry = { ...placed, obj, css: { el, id }, fades: [], tinted: [] };
    entries.push(e);
    return e;
  };

  // --- CSS 3D layer: CV, claims, lens, labels, approval marker.
  addCss("cv", { frames: cvFrames, hero: cvHero });
  const claims: Entry[] = [];
  for (let i = 0; i < CLAIM_COUNT; i++) claims.push(addCss(`claim${i}`, { frames: claimFrames(i), hero: claimHero(i) }));
  addCss("lens", { frames: lensFrames, hero: lensHero });
  EVIDENCE.forEach((_, i) => addCss(`pill${i}`, { frames: pillFrames(i), hero: pillHero(i) }));
  addCss("review", { frames: reviewFrames, hero: reviewHero });

  // --- WebGL: evidence discs (solid sky blue with a thin ring).
  const orbs: Entry[] = [];
  const discGeo = track(new CircleGeometry(0.2, 40));
  const ringGeo = track(new RingGeometry(0.27, 0.295, 48));
  const haloGeo = track(new CircleGeometry(0.4, 40));
  EVIDENCE.forEach((_, i) => {
    const g = new Group();
    const disc = flat(ACCENT, 1);
    const ring = flat(ACCENT_SOFT, 0.95);
    const halo = flat(ACCENT, 0.16);
    const haloMesh = new Mesh(haloGeo, halo);
    haloMesh.position.z = -0.01;
    const ringMesh = new Mesh(ringGeo, ring);
    ringMesh.position.z = 0.01;
    g.add(haloMesh, new Mesh(discGeo, disc), ringMesh);
    orbs.push(
      addGl(
        g,
        { frames: orbFrames(i), hero: orbHero(i) },
        [fade(disc), fade(ring), fade(halo)],
        [
          { m: disc, accent: ACCENT, neutral: NEUTRAL },
          { m: ring, accent: ACCENT_SOFT, neutral: NEUTRAL_SOFT },
          { m: halo, accent: ACCENT, neutral: NEUTRAL },
        ]
      )
    );
  });

  // --- WebGL: thin connectors from each claim to its evidence disc.
  const links = new BufferGeometry();
  links.setAttribute("position", new BufferAttribute(new Float32Array(3 * 2 * EVIDENCE.length), 3));
  links.setAttribute("color", new BufferAttribute(new Float32Array(3 * 2 * EVIDENCE.length), 3));
  track(links);
  const linkMaterial = track(new LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0 }));
  const linkLines = new LineSegments(links, linkMaterial);
  linkLines.frustumCulled = false;
  scene.add(linkLines);

  // --- WebGL: score bars with uncertainty bands, for Rank.
  const RAIL_W = 1.7;
  for (let i = 0; i < CLAIM_COUNT; i++) {
    const g = new Group();
    const rail = flat(RAIL, 0.9);
    const band = flat(ACCENT_SOFT, 0.45);
    const bar = flat(ACCENT, 1);
    const tick = flat(0xffffff, 1);
    const { centre, half } = BANDS[i];
    const railMesh = new Mesh(plane, rail);
    railMesh.scale.set(RAIL_W, 0.05, 1);
    const bandMesh = new Mesh(plane, band);
    bandMesh.scale.set(half * 2 * RAIL_W, 0.34, 1);
    bandMesh.position.set((centre - 0.5) * RAIL_W, 0, 0.01);
    const barMesh = new Mesh(plane, bar);
    barMesh.scale.set(centre * RAIL_W, 0.14, 1);
    barMesh.position.set(-RAIL_W / 2 + (centre * RAIL_W) / 2, 0, 0.02);
    const tickMesh = new Mesh(plane, tick);
    tickMesh.scale.set(0.04, 0.34, 1);
    tickMesh.position.set((centre - 0.5) * RAIL_W, 0, 0.03);
    g.add(railMesh, bandMesh, barMesh, tickMesh);
    addGl(g, { frames: bandFrames(i), hero: bandHero() }, [fade(rail), fade(band), fade(bar), fade(tick)]);
  }

  // --- WebGL: slow orbit rings behind everything.
  const rings = new Group();
  const ringMat = flat(ACCENT, 0.22);
  for (const r of RING_RADII) {
    const m = new Mesh(track(new TorusGeometry(r, 0.014, 6, 120)), ringMat);
    m.rotation.x = 1.15;
    rings.add(m);
  }
  rings.position.set(0.3, 0, -1.4);
  scene.add(rings);

  // --- Applying a pose. `progress` null is the hero.
  const tmp = new Color();
  const pose = (e: Placed, progress: number | null) => (progress === null ? e.hero : samplePose(e.frames, progress));
  const apply = (progress: number | null, time: number) => {
    for (const e of entries) {
      const p = pose(e, progress);
      const show = p.o > 0.01;
      e.obj.visible = show;
      if (!show) continue;
      e.obj.rotation.set(...p.r);
      e.obj.scale.setScalar(Math.max(p.s, 0.001));
      if (e.css) {
        // CSS layer: pixels.
        const k = PX_PER_UNIT;
        e.obj.position.set(p.p[0] * k, p.p[1] * k, p.p[2] * k);
        const key = `${p.o.toFixed(3)}|${p.v[0].toFixed(3)}|${p.v[1].toFixed(3)}|${p.v[2].toFixed(3)}`;
        if (key !== e.last) {
          e.last = key;
          const s = e.css.el.style;
          s.opacity = String(Math.min(1, p.o));
          s.setProperty("--detail", p.v[0].toFixed(3));
          s.setProperty("--verdict", p.v[1].toFixed(3));
          s.setProperty("--rubric", p.v[2].toFixed(3));
          s.setProperty("--blind", p.v[0].toFixed(3));
        }
      } else {
        e.obj.position.set(...p.p);
        for (const f of e.fades) f.m.opacity = f.base * p.o;
        for (const t of e.tinted) t.m.color.copy(tmp.copy(t.accent).lerp(t.neutral, p.tone));
      }
    }
    // Connectors: claim edge to its evidence disc, in the accent colour (grey for the unverifiable).
    const pos = links.getAttribute("position") as BufferAttribute;
    const col = links.getAttribute("color") as BufferAttribute;
    EVIDENCE_CLAIM.forEach((ci, i) => {
      const cp = pose(claims[ci], progress);
      const op = pose(orbs[i], progress);
      const half = (WIDTHS.claim / PX_PER_UNIT / 2) * cp.s;
      pos.setXYZ(i * 2, cp.p[0] + half, cp.p[1], cp.p[2]);
      pos.setXYZ(i * 2 + 1, op.p[0], op.p[1], op.p[2]);
      tmp.copy(ACCENT).lerp(NEUTRAL, op.tone);
      col.setXYZ(i * 2, tmp.r, tmp.g, tmp.b);
      col.setXYZ(i * 2 + 1, tmp.r, tmp.g, tmp.b);
    });
    pos.needsUpdate = true;
    col.needsUpdate = true;
    linkMaterial.opacity = clamp((pose(orbs[0], progress).o - 0.4) * 1.7, 0, 0.9);
    linkLines.visible = linkMaterial.opacity > 0.01;
    rings.rotation.z = time * 0.05;
  };

  /** Largest absolute screen position (1 is the holder's edge) any visible object reaches in the
   *  current pose, for the cameras where they are. CSS elements are measured by their box. */
  const corner = new Vector3();
  const extent = (camera: PerspectiveCamera, cssCamera: PerspectiveCamera) => {
    let worst = 0;
    cssScene.updateMatrixWorld(true);
    scene.updateMatrixWorld(true);
    for (const e of entries) {
      if (!e.obj.visible) continue;
      if (e.css) {
        const w = e.css.el.offsetWidth;
        const h = e.css.el.offsetHeight;
        for (const sx of [-0.5, 0.5]) {
          for (const sy of [-0.5, 0.5]) {
            corner.set(sx * w, -sy * h, 0).applyMatrix4(e.obj.matrixWorld).project(cssCamera);
            worst = Math.max(worst, Math.abs(corner.x), Math.abs(corner.y));
          }
        }
      } else if (e.fades.length) {
        // Discs (about 0.4 across with the halo) and bars (about 1.8 by 0.4).
        const rx = (e.tinted.length ? 0.42 : 0.9) * e.obj.scale.x;
        const ry = (e.tinted.length ? 0.42 : 0.2) * e.obj.scale.x;
        for (const sx of [-1, 1]) {
          for (const sy of [-1, 1]) {
            corner.set(sx * rx, sy * ry, 0).applyMatrix4(e.obj.matrixWorld).project(camera);
            worst = Math.max(worst, Math.abs(corner.x), Math.abs(corner.y));
          }
        }
      }
    }
    return worst;
  };

  return {
    scene,
    cssScene,
    els,
    apply,
    extent,
    dispose: () => {
      scene.traverse((o) => (o as Mesh).geometry?.dispose());
      for (const d of disposables) d.dispose();
      for (const el of els.values()) el.remove();
    },
  };
}

const SceneCanvas = forwardRef<SceneHandle, Props>(function SceneCanvas({ variant, onReady, onFail, className }, ref) {
  const holderRef = useRef<HTMLDivElement>(null);
  const target = useRef(0);
  const wake = useRef<() => void>(() => {});
  const callbacks = useRef({ onReady, onFail });
  callbacks.current = { onReady, onFail };
  const [slots, setSlots] = useState<Map<string, HTMLElement> | null>(null);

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
    canvas.style.cssText = "position:absolute;inset:0;display:block;width:100%;height:100%";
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
    const built = build();
    const cssRenderer = new CSS3DRenderer();
    const cssDom = cssRenderer.domElement;
    cssDom.style.position = "absolute";
    cssDom.style.inset = "0";
    cssDom.style.pointerEvents = "none";
    holder.appendChild(cssDom);

    const camera = new PerspectiveCamera(32, 1, 0.1, 80);
    const cssCamera = new PerspectiveCamera(32, 1, 1, 8000);
    const frame3 = FRAME[variant];
    let cameraZ = 20;
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

    const pointer = { x: 0, y: 0, cx: 0, cy: 0 };
    let current = target.current;
    let raf = 0;
    let last = 0;
    let onScreen = true;
    let reported = false;
    let disposed = false;

    const place = (offX: number, offY: number) => {
      camera.position.set(offX, offY, cameraZ);
      camera.lookAt(0, 0, 0);
      cssCamera.position.copy(camera.position).multiplyScalar(PX_PER_UNIT);
      cssCamera.quaternion.copy(camera.quaternion);
      camera.updateMatrixWorld();
      cssCamera.updateMatrixWorld();
    };

    const resize = () => {
      const w = Math.max(1, holder.clientWidth);
      const h = Math.max(1, holder.clientHeight);
      const ratio = cappedPixelRatio(window.devicePixelRatio);
      renderer.setPixelRatio(ratio);
      holder.dataset.pixelRatio = String(ratio);
      renderer.setSize(w, h, false);
      cssRenderer.setSize(w, h);
      camera.aspect = cssCamera.aspect = w / h;
      const half = Math.tan((camera.fov * Math.PI) / 360);
      cameraZ = Math.max(frame3.h / 2 / half, frame3.w / 2 / camera.aspect / half);
      camera.updateProjectionMatrix();
      cssCamera.updateProjectionMatrix();
      place(pointer.cx, pointer.cy);
    };

    /** Checks that nothing is ever cut off: every pose (all six steps, or the hero), with the
     *  camera at each extreme of the float and the parallax. Reported as data-fit. */
    const checkFit = () => {
      const poses = variant === "hero" ? [null] : Array.from({ length: STEP_COUNT }, (_, i) => i);
      let worst = 0;
      for (const p of poses) {
        built.apply(p, 0);
        for (const sx of [-1, 1]) {
          for (const sy of [-1, 1]) {
            place(sx * (PARALLAX.x + FLOAT.x), sy * (PARALLAX.y + FLOAT.y));
            worst = Math.max(worst, built.extent(camera, cssCamera));
          }
        }
      }
      holder.dataset.fit = worst <= 1 ? "ok" : "clipped";
      holder.dataset.fitExtent = worst.toFixed(3);
      place(pointer.cx, pointer.cy);
    };

    const draw = (time: number) => {
      // Idle float: the camera drifts a little. Not for reduced motion.
      const bob = reduceMotion ? 0 : 1;
      place(pointer.cx + Math.sin(time * 0.35) * FLOAT.x * bob, pointer.cy + Math.sin(time * 0.5) * FLOAT.y * bob);
      built.apply(variant === "hero" ? null : current, time);
      renderer.render(built.scene, camera);
      cssRenderer.render(built.cssScene, cssCamera);
      if (!reported) {
        reported = true;
        // Wait for React to fill the 3D elements, then check the framing and say we are ready.
        requestAnimationFrame(() => {
          if (disposed) return;
          checkFit();
          callbacks.current.onReady?.();
        });
      }
    };

    const frame = (now: number) => {
      raf = 0;
      if (disposed) return;
      const dt = last ? Math.min((now - last) / 1000, 0.05) : 0.016;
      last = now;
      const gap = target.current - current;
      current = variant === "story" ? (Math.abs(gap) < 0.002 ? target.current : current + gap * (1 - Math.exp(-dt * 7))) : 0;
      // Parallax follows the pointer, eased.
      const k = 1 - Math.exp(-dt * 4);
      pointer.cx += (pointer.x * PARALLAX.x - pointer.cx) * k;
      pointer.cy += (pointer.y * PARALLAX.y - pointer.cy) * k;
      draw(now / 1000);
      const moving = Math.abs(pointer.x * PARALLAX.x - pointer.cx) > 0.002 || Math.abs(pointer.y * PARALLAX.y - pointer.cy) > 0.002;
      // The hero keeps floating; the story stops once it has caught up with the scroll and the pointer.
      if ((variant === "hero" && !reduceMotion) || current !== target.current || moving) raf = requestAnimationFrame(frame);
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

    // Small pointer parallax on the camera; none for people who ask for less motion.
    const onPointer = (event: PointerEvent) => {
      if (reduceMotion || event.pointerType === "touch") return;
      pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
      pointer.y = -((event.clientY / window.innerHeight) * 2 - 1);
      start();
    };
    if (!reduceMotion) window.addEventListener("pointermove", onPointer, { passive: true });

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
    let fitTimer = 0;
    const sizeObserver = new ResizeObserver(() => {
      resize();
      if (!raf) draw(performance.now() / 1000);
      if (reported) {
        window.clearTimeout(fitTimer);
        fitTimer = window.setTimeout(() => !disposed && checkFit(), 120);
      }
    });
    sizeObserver.observe(holder);
    const onLost = (event: Event) => {
      event.preventDefault();
      stop();
      callbacks.current.onFail?.();
    };
    canvas.addEventListener("webglcontextlost", onLost);

    setSlots(built.els);
    resize();
    draw(0);
    start();

    return () => {
      disposed = true;
      stop();
      window.clearTimeout(fitTimer);
      wake.current = () => {};
      observer.disconnect();
      sizeObserver.disconnect();
      window.removeEventListener("pointermove", onPointer);
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("webglcontextlost", onLost);
      setSlots(null);
      built.dispose();
      cssDom.remove();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    };
  }, [variant]);

  return (
    <div ref={holderRef} aria-hidden="true" className={className}>
      {slots && SLOT_IDS.map((id) => (slots.get(id) ? createPortal(<Slot id={id} />, slots.get(id)!, id) : null))}
    </div>
  );
});

export default SceneCanvas;
