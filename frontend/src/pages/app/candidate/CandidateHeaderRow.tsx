import type { ReactNode } from "react";

type Props = {
  /** The title, its badges and the identity control. */
  title: ReactNode;
  /** The stage actions, with the previous and next links above them. */
  actions: ReactNode;
};

/** The title row of the candidate page: the actions sit at the right of the title on desktop and
 *  wrap under it below 1024px. */
export function CandidateHeaderRow({ title, actions }: Props) {
  return (
    <div data-testid="candidate-header-row" className="flex flex-col gap-ds-md lg:flex-row lg:items-start lg:justify-between">
      <div className="flex min-w-0 flex-col gap-2">{title}</div>
      <div className="flex min-w-0 flex-col gap-ds-sm lg:items-end">{actions}</div>
    </div>
  );
}
