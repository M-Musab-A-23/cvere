import { useLocation } from "react-router-dom";
import { PageHeader } from "../../components/app/PageHeader";
import { ButtonLink } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";

/** An address under /app that is not a page, shown inside the workspace so the person keeps the
 *  sidebar and can go back to work. A public address that does not exist still goes to the careers
 *  page. */
export default function NotFound() {
  const { pathname } = useLocation();
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader overline="Workspace" title="Page not found" />
      <EmptyState
        title="There is no page at this address"
        icon="search"
        action={
          <ButtonLink to="/app" icon="arrow-left">
            Back to the Dashboard
          </ButtonLink>
        }
      >
        <span className="break-all font-mono text-mono-s">{pathname}</span> may have moved, or the link may be mistyped.
      </EmptyState>
    </div>
  );
}
