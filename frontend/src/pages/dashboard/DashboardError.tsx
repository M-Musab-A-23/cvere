import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";

/** Shown when the dashboard could not be loaded, with a way to ask again. */
export function DashboardError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <Callout tone="danger" title="The dashboard could not be loaded" role="alert">
      <p>{message}</p>
      <Button variant="secondary" icon="refresh" onClick={onRetry} className="mt-ds-xs">
        Try again
      </Button>
    </Callout>
  );
}
