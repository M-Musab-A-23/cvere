import plugin from "tailwindcss/plugin";

const v = (name) => `var(--${name})`;

// Figma letter spacing is a percentage of the font size, written here in em.
const textStyles = {
  ".text-display-xl": { fontFamily: v("font-heading"), fontWeight: "500", fontSize: "80px", lineHeight: "1.02", letterSpacing: "-0.03em" },
  ".text-display-l": { fontFamily: v("font-heading"), fontWeight: "500", fontSize: "60px", lineHeight: "1.05", letterSpacing: "-0.025em" },
  ".text-h1": { fontFamily: v("font-heading"), fontWeight: "500", fontSize: "44px", lineHeight: "1.1", letterSpacing: "-0.02em" },
  ".text-h2": { fontFamily: v("font-heading"), fontWeight: "500", fontSize: "32px", lineHeight: "1.15", letterSpacing: "-0.015em" },
  ".text-h3": { fontFamily: v("font-heading"), fontWeight: "500", fontSize: "24px", lineHeight: "1.25", letterSpacing: "-0.01em" },
  ".text-h4": { fontFamily: v("font-heading"), fontWeight: "500", fontSize: "18px", lineHeight: "1.3", letterSpacing: "-0.005em" },
  ".text-body-l": { fontFamily: v("font-body"), fontWeight: "400", fontSize: "18px", lineHeight: "1.6" },
  ".text-body-m": { fontFamily: v("font-body"), fontWeight: "400", fontSize: "16px", lineHeight: "1.55" },
  ".text-body-s": { fontFamily: v("font-body"), fontWeight: "400", fontSize: "14px", lineHeight: "1.5" },
  ".text-label-m": { fontFamily: v("font-body"), fontWeight: "600", fontSize: "14px", lineHeight: "1.3" },
  ".text-label-s": { fontFamily: v("font-body"), fontWeight: "500", fontSize: "12px", lineHeight: "1.3" },
  ".text-mono-s": { fontFamily: v("font-mono"), fontWeight: "400", fontSize: "13px", lineHeight: "1.5" },
  ".text-overline": {
    fontFamily: v("font-mono"),
    fontWeight: "500",
    fontSize: "12px",
    lineHeight: "1.3",
    letterSpacing: "0.08em",
    textTransform: "uppercase",
  },
};

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  // The legacy pages still rely on the old stylesheets. Turn preflight back on in the change
  // that deletes the last of them.
  corePlugins: { preflight: false },
  theme: {
    extend: {
      colors: {
        canvas: v("color-bg-canvas"),
        surface: v("color-bg-surface"),
        raised: v("color-bg-raised"),
        overlay: v("color-bg-overlay"),
        glass: v("color-surface-glass"),
        ink: {
          DEFAULT: v("color-text-primary"),
          secondary: v("color-text-secondary"),
          muted: v("color-text-muted"),
          subtle: v("color-text-subtle"),
          "on-action": v("color-text-on-action"),
          "on-accent": v("color-text-on-accent"),
        },
        action: { DEFAULT: v("color-action-primary"), hover: v("color-action-primary-hover") },
        accent: {
          DEFAULT: v("color-accent-default"),
          hover: v("color-accent-hover"),
          soft: v("color-accent-soft"),
        },
        "nav-active": v("color-nav-active"),
        status: {
          success: v("color-status-success"),
          info: v("color-status-info"),
          warning: v("color-status-warning"),
          danger: v("color-status-danger"),
        },
        tint: {
          "success-bg": v("color-tint-success-bg"),
          "success-border": v("color-tint-success-border"),
          "info-bg": v("color-tint-info-bg"),
          "info-border": v("color-tint-info-border"),
          "neutral-bg": v("color-tint-neutral-bg"),
          "neutral-border": v("color-tint-neutral-border"),
          "warning-bg": v("color-tint-warning-bg"),
          "warning-border": v("color-tint-warning-border"),
          "danger-bg": v("color-tint-danger-bg"),
          "danger-border": v("color-tint-danger-border"),
          "accent-bg": v("color-tint-accent-bg"),
          "accent-border": v("color-tint-accent-border"),
        },
        line: { subtle: v("color-border-subtle"), strong: v("color-border-strong") },
        focus: v("color-focus-ring"),
      },
      spacing: {
        "ds-xs": v("spacing-xs"),
        "ds-sm": v("spacing-sm"),
        "ds-md": v("spacing-md"),
        "ds-lg": v("spacing-lg"),
      },
      borderRadius: {
        lg: v("radius-lg"),
        card: v("radius-card"),
        panel: v("radius-panel"),
        full: v("radius-full"),
      },
      boxShadow: {
        card: v("shadow-card"),
        "card-hover": v("shadow-card-hover"),
        panel: v("shadow-panel"),
      },
      backdropBlur: { card: v("blur-card"), panel: v("blur-panel") },
      fontFamily: {
        heading: v("font-heading"),
        body: v("font-body"),
        mono: v("font-mono"),
      },
      transitionTimingFunction: {
        out: v("motion-ease-out"),
        "in-out": v("motion-ease-in-out"),
        exit: v("motion-ease-exit"),
      },
      transitionDuration: {
        fast: v("motion-duration-fast"),
        base: v("motion-duration-base"),
        enter: v("motion-duration-enter"),
        page: v("motion-duration-page"),
      },
    },
  },
  plugins: [plugin(({ addComponents }) => addComponents(textStyles))],
};
