import { Link, useParams } from "react-router-dom";
import { api } from "../../../../api.js";
import { PageError } from "../../../../components/app/PageError";
import { PageHeader } from "../../../../components/app/PageHeader";
import { ButtonLink } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Icon } from "../../../../components/ui/Icon";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { useToast } from "../../../../components/ui/Toast";
import { formatRange } from "../../../../utils/time.js";
import useLoad from "../../../../utils/useLoad.js";
import { Card } from "../../candidate/Card";
import { KitView } from "../shared/KitView";
import { ScorecardForm } from "../shared/ScorecardForm";
import type { Kit, KitDimension, SavedScorecard, ScorecardDimension } from "../shared/types";
import { OtherScorecards } from "./OtherScorecards";

type InterviewData = {
  label: string;
  job_title: string;
  time_zone: string;
  booking: { id: number; starts_at: string; ends_at: string };
  stage: { name: string; duration_minutes: number };
  kit: Kit | null;
  kit_status?: string | null;
  dimensions: ScorecardDimension[];
  on_panel: boolean;
  scorecard: SavedScorecard | null;
  others_visible: boolean;
};

/** /app/interviews/:bookingId: one interview with its kit and the interviewer's own scorecard. The
 *  others' scorecards stay hidden until this one is submitted. */
export default function InterviewPage() {
  const { bookingId = "" } = useParams();
  const { data, error, loading, reload, retry } = useLoad<InterviewData>(() => api.interview(bookingId) as Promise<InterviewData>, [bookingId]);
  const toast = useToast();
  const back = (
    <Link to="/app/interviews" className="focus-ring inline-flex w-fit items-center gap-1 rounded-sm text-label-m text-ink-secondary hover:text-ink">
      <Icon name="arrow-left" size={16} />
      My interviews
    </Link>
  );
  if (loading && !data) {
    return (
      <div role="status" aria-label="Loading the interview" className="flex flex-col gap-ds-md">
        <Skeleton className="h-16 w-2/3" />
        <div className="grid gap-ds-md xl:grid-cols-2">
          <Skeleton className="h-80 w-full" />
          <Skeleton className="h-80 w-full" />
        </div>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="flex min-w-0 flex-col gap-ds-md">
        <PageHeader before={back} overline="Interviews" title="Interview not available" />
        <PageError title="The interview could not be loaded" message={error?.message} onRetry={retry} />
      </div>
    );
  }
  const { booking, stage, kit, dimensions } = data;
  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        before={back}
        overline="Interviews"
        title={
          <>
            <span className="font-mono">{data.label}</span> · {stage.name}
          </>
        }
        description={`${data.job_title} · ${formatRange(booking.starts_at, booking.ends_at, data.time_zone)} · ${stage.duration_minutes} minutes`}
        actions={
          <ButtonLink to={api.bookingIcsUrl(booking.id)} variant="secondary" icon="calendar" reloadDocument download>
            Calendar file
          </ButtonLink>
        }
      />
      <Callout tone="fairness" title="Blind interview">
        The candidate appears by code only. Their identity and CV are not shown to interviewers.
      </Callout>
      <div className="grid min-w-0 items-start gap-ds-md xl:grid-cols-2">
        <Card title="Interview kit">
          {kit ? (
            <KitView kit={kit} onSave={data.on_panel ? (dims: KitDimension[]) => api.saveKit(kit.id, dims).then(reload) : undefined} />
          ) : (
            <p className="m-0 text-body-s text-ink-muted">{data.kit_status === "generating" ? "The kit is being prepared." : "No kit for this interview yet."}</p>
          )}
        </Card>
        <div className="flex min-w-0 flex-col gap-ds-md">
          {data.on_panel ? (
            <section className="glass-card p-ds-lg">
              <ScorecardForm
                key={data.scorecard?.status ?? "new"}
                bookingId={booking.id}
                dimensions={dimensions}
                saved={data.scorecard}
                kitId={kit?.id}
                onSubmitted={() => {
                  toast.show({ message: "Scorecard submitted" });
                  reload();
                }}
              />
            </section>
          ) : (
            <Callout tone="info" title="No scorecard for you">
              You are not on this interview&apos;s panel, so there is no scorecard for you.
            </Callout>
          )}
          <OtherScorecards bookingId={booking.id} dimensions={dimensions} visible={data.others_visible} refreshKey={data.scorecard?.status} />
        </div>
      </div>
    </div>
  );
}
