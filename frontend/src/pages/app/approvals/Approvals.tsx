import { useState } from "react";
import { api } from "../../../api.js";
import { useAuth } from "../../../auth/AuthContext.jsx";
import { useRefreshCounts } from "../../../components/app/DashboardData";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useToast } from "../../../components/ui/Toast";
import useLoad from "../../../utils/useLoad.js";
import { ApprovalCard, type PendingOffer } from "./ApprovalCard";
import { ApprovalDialog, type ApprovalAction } from "./ApprovalDialog";

/** /app/approvals (admins): offers waiting for an admin other than the one who proposed them. */
export default function Approvals() {
  const { user } = useAuth();
  const { data, error, loading, reload, retry } = useLoad<PendingOffer[]>(() => api.pendingDecisions() as Promise<PendingOffer[]>, []);
  const [acting, setActing] = useState<{ item: PendingOffer; action: ApprovalAction } | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const toast = useToast();
  const refreshCounts = useRefreshCounts();

  async function confirm(note: string) {
    if (!acting) return;
    setBusy(true);
    setActionError(null);
    try {
      if (acting.action === "approve") await api.approveDecision(acting.item.id, note);
      else await api.returnDecision(acting.item.id, note);
      toast.show({ message: acting.action === "approve" ? `Offer for ${acting.item.label} approved` : `Offer for ${acting.item.label} returned` });
      setActing(null);
      reload();
      refreshCounts();
    } catch (err) {
      setActionError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  let body;
  if (loading && !data) {
    body = (
      <div role="status" aria-label="Loading approvals" className="flex flex-col gap-ds-md">
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  } else if (!data) {
    body = <PageError title="The approvals could not be loaded" message={error?.message} onRetry={retry} />;
  } else if (data.length === 0) {
    body = (
      <EmptyState title="No offers are waiting" icon="check-circle">
        Offers proposed by a recruiter or an admin appear here for a second admin to approve.
      </EmptyState>
    );
  } else {
    body = (
      <div className="flex min-w-0 flex-col gap-ds-md">
        {data.map((item) => (
          <ApprovalCard
            key={item.id}
            item={item}
            ownId={user?.id}
            onAct={(action) => {
              setActionError(null);
              setActing({ item, action });
            }}
          />
        ))}
      </div>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        overline="Decisions"
        title="Approvals"
        description="Every offer needs a second admin. The person who proposed an offer cannot approve it."
      />
      {body}
      <ApprovalDialog
        action={acting?.action ?? null}
        label={acting?.item.label ?? ""}
        busy={busy}
        error={actionError}
        onCancel={() => setActing(null)}
        onConfirm={confirm}
      />
    </div>
  );
}
