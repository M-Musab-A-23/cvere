import { api } from "../../../../api.js";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { EmptyState } from "../../../../components/ui/EmptyState";
import { Skeleton } from "../../../../components/ui/Skeleton";
import useLoad from "../../../../utils/useLoad.js";
import type { Application, VerificationData } from "../types";
import { CvPdf } from "./CvPdf";
import { CvSections } from "./CvSections";
import { CvSecurityPanel } from "./CvSecurityPanel";

type Props = {
  applicationId: string;
  application: Application | null | undefined;
  identity: unknown;
  onShowIdentity: () => void;
  busy: boolean;
};

/** The CV tab: what the security checks found, the parsed claims in a card per section, and the
 *  original PDF once the identity has been shown. A CV that could not be read in full gets a warning, not a guess. */
export function CvTab({ applicationId, application, identity, onShowIdentity, busy }: Props) {
  const { data, error, loading, retry } = useLoad<VerificationData>(
    () => api.verification(applicationId) as Promise<VerificationData>,
    [applicationId]
  );
  const unreadable = application && (application.parse_status === "partial" || application.parse_status === "failed");
  const claims = data?.claims ?? [];
  // The security checks run as the CV is read, so there is nothing to show before that or after a failure.
  const read = application && (application.parse_status === "parsed" || application.parse_status === "partial");

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      {unreadable && (
        <Callout tone="warning" title="Some of this CV could not be read" role="note">
          {application.parse_error ?? "The file may be a scanned image or damaged. What was read is shown below."}
        </Callout>
      )}
      {read && <CvSecurityPanel flags={application.parse_flags} profile={application.profile} />}
      <Body loading={loading && !data} error={error?.message ?? null} onRetry={retry} claims={claims} />
      <CvPdf applicationId={applicationId} revealed={Boolean(identity)} busy={busy} onShowIdentity={onShowIdentity} />
    </div>
  );
}

function Body({
  loading,
  error,
  onRetry,
  claims,
}: {
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  claims: VerificationData["claims"];
}) {
  if (loading) return <Skeleton className="h-40 w-full" />;
  if (error) {
    return (
      <Callout tone="danger" title="The CV could not be loaded" role="alert">
        <p className="m-0">{error}</p>
        <Button className="mt-ds-xs" variant="secondary" icon="refresh" onClick={onRetry}>
          Try again
        </Button>
      </Callout>
    );
  }
  if (claims.length === 0) {
    return (
      <EmptyState title="No claims yet" icon="file-text">
        The claims appear here once the CV has been read and checked.
      </EmptyState>
    );
  }
  return <CvSections claims={claims} />;
}
