import type { ReactNode } from "react";

type Props = {
  /** The area the page belongs to, shown above the title in mono capitals. */
  overline: string;
  title: ReactNode;
  /** One line under the title. */
  description?: ReactNode;
  /** The page's actions; at most one of them primary. */
  actions?: ReactNode;
  /** Content above the overline, such as a back link. */
  before?: ReactNode;
};

/** The head of a workspace page: overline, the one h1 of the page (styled H2), a line of
 *  description and the actions at the right, which wrap under the title on narrow screens. */
export function PageHeader({ overline, title, description, actions, before }: Props) {
  return (
    <header className="flex flex-col gap-ds-sm">
      {before}
      <div className="flex flex-wrap items-end justify-between gap-ds-md">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="m-0 font-mono text-overline uppercase text-ink-muted">{overline}</p>
          <h1 className="m-0 min-w-0 break-words text-h2 text-ink">{title}</h1>
          {description && <p className="m-0 text-body-s text-ink-muted">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-ds-sm">{actions}</div>}
      </div>
    </header>
  );
}
