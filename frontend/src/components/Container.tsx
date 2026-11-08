import type { ReactNode } from "react";
import { cn } from "../utils/cn";

/** The 1200px content column of the public site, with a side gutter on narrow screens. */
export function Container({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-[1200px] px-ds-md sm:px-6 xl:px-0", className)}>{children}</div>;
}
