import { forwardRef, lazy, Suspense, type ComponentProps } from "react";

// The only place the 3D code is imported, and only through import(), so Vite puts SceneCanvas and
// three.js in their own chunk. Nothing in the main bundle imports three.js or
// ./scene/SceneCanvas, except as types.
const SceneCanvas = lazy(() => import("./scene/SceneCanvas"));

export type { SceneHandle } from "./scene/SceneCanvas";
type Props = ComponentProps<typeof SceneCanvas>;

export const LazySceneCanvas = forwardRef<import("./scene/SceneCanvas").SceneHandle, Props>(function LazySceneCanvas(props, ref) {
  return (
    <Suspense fallback={null}>
      <SceneCanvas ref={ref} {...props} />
    </Suspense>
  );
});
