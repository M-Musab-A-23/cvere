import { useReducedMotion } from "motion/react";
import { pillSpring } from "../../motion";

/** The spring the active pill uses to slide between items, or no movement when the user prefers
 *  reduced motion. */
export function usePillTransition() {
  const reduce = useReducedMotion();
  return reduce ? ({ duration: 0 } as const) : pillSpring;
}
