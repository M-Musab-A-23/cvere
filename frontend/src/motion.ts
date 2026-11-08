// The motion spec in one place (Figma collection "Motion"). Durations are in seconds because that
// is what the Motion library takes; src/styles/tokens.css holds the same values in milliseconds.

export const duration = {
  fast: 0.16,
  base: 0.24,
  enter: 0.42,
  page: 0.6,
  stagger: 0.06,
} as const;

export const ease = {
  out: [0.22, 1, 0.36, 1],
  inOut: [0.65, 0, 0.35, 1],
  exit: [0.4, 0, 1, 1],
} as const;

/** Active nav item and tab pill share a layoutId and move with this spring. */
export const pillSpring = { type: "spring", stiffness: 420, damping: 34 } as const;

/** Hover lift for cards and rows. */
export const hoverLift = { y: -4, transition: { duration: duration.fast, ease: ease.out } } as const;

/** Page exit: fade and blur out. */
export const pageExit = {
  opacity: 0,
  filter: "blur(12px)",
  transition: { duration: duration.base, ease: ease.exit },
} as const;

/** Page enter: children rise in one after another. Put `pageEnter.container` on the parent and
 *  `pageEnter.item` on each card. */
export const pageEnter = {
  container: {
    hidden: {},
    show: { transition: { staggerChildren: duration.stagger } },
  },
  item: {
    hidden: { opacity: 0, y: 16, filter: "blur(8px)" },
    show: {
      opacity: 1,
      y: 0,
      filter: "blur(0px)",
      transition: { duration: duration.enter, ease: ease.out },
    },
  },
} as const;

/** What prefers-reduced-motion users get instead: opacity only, no movement or blur. */
export const reduced = {
  hidden: { opacity: 0 },
  show: { opacity: 1, transition: { duration: duration.base } },
} as const;
