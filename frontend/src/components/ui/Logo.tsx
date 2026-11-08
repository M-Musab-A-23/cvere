import mark from "../../assets/logo-mark.svg";
import { cn } from "../../utils/cn";

type Size = "sm" | "md" | "lg";

// Mark size and wordmark size in px, from the Figma Logo frame.
const sizes: Record<Size, { mark: number; text: number }> = {
  sm: { mark: 27.2, text: 20.4 },
  md: { mark: 32, text: 24 },
  lg: { mark: 51.2, text: 38.4 },
};

type Props = {
  size?: Size;
  /** "on-white" sets the CV part in dark ink, for documents and email. */
  tone?: "default" | "on-white";
  /** Show only the mark. */
  markOnly?: boolean;
  className?: string;
};

/** The CVere logo: the sky mark with the C and the tick, then the wordmark. "CV" takes the primary
 *  text colour of wherever it sits and "ere" the accent. Use tone "on-white" for a white page. */
export function Logo({ size = "md", tone = "default", markOnly = false, className }: Props) {
  const s = sizes[size];
  return (
    <span
      role="img"
      aria-label="CVere"
      className={cn("inline-flex items-center", className)}
      style={{ gap: s.mark * 0.3125 }}
    >
      <img src={mark} alt="" width={s.mark} height={s.mark} className="block shrink-0" />
      {!markOnly && (
        <span
          aria-hidden="true"
          className="whitespace-nowrap font-heading font-bold"
          style={{ fontSize: s.text, letterSpacing: "-0.03em", lineHeight: 1 }}
        >
          <span style={{ color: tone === "on-white" ? "#08193a" : "var(--color-text-primary)" }}>CV</span>
          <span style={{ color: "#38bdf8" }}>ere</span>
        </span>
      )}
    </span>
  );
}
