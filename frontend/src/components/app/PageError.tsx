import { Button } from "../ui/Button";
import { Callout } from "../ui/Callout";

type Props = { title: string; message?: string; onRetry: () => void };

/** A load that failed: what failed, the server's message and a retry that shows the loading
 *  state again at once. */
export function PageError({ title, message, onRetry }: Props) {
  return (
    <Callout tone="danger" title={title} role="alert">
      {message && <p className="m-0">{message}</p>}
      <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={onRetry}>
        Try again
      </Button>
    </Callout>
  );
}
