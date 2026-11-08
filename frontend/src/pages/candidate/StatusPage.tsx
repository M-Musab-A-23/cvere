import { useState } from "react";
import { useParams } from "react-router-dom";
import { Container } from "../../components/Container";
import { Callout, Icon, SectionCard, Skeleton, TextLink } from "../../components/ui";
import { api } from "../../api.js";
import type { ApplicationStatus } from "../../types/api";
import { cn } from "../../utils/cn";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";
import BookInterview from "./BookInterview";
import DataRightsCard from "./DataRightsCard";
import { FeedbackCard, ReviewCard } from "./DecisionCards";
import OfferCard from "./OfferCard";
import SelfIdCard from "./SelfIdCard";

// The last step is the outcome, the answer to an offer. It is shown only when there is an offer, so
// a candidate who was not selected sees the path end at "Decision".
const STEPS = ["Received", "Under review", "Interview", "Decision", "Outcome"];
const STEP_OF_LABEL: Record<string, number> = {
  Received: 0,
  "Under review": 1,
  Interview: 2,
  "Decision made": 3,
  "Offer made": 3,
  "Offer accepted": 4,
  "Offer declined": 4,
};

function Progress({ current, withOutcome }: { current: number; withOutcome: boolean }) {
  const steps = withOutcome ? STEPS : STEPS.slice(0, 4);
  return (
    <ol aria-label="Progress" className="glass-panel m-0 flex list-none items-start gap-0 !rounded-[28px] p-6 sm:px-7">
      {steps.map((step, i) => {
        const state = i < current ? "done" : i === current ? "current" : "todo";
        const last = i === steps.length - 1;
        return (
          <li
            key={step}
            data-state={state}
            aria-current={i === current ? "step" : undefined}
            className={cn("flex flex-col gap-2", last ? "flex-none items-end" : "flex-1")}
          >
            <span className="flex w-full items-center gap-2">
              <span
                aria-hidden="true"
                className={cn(
                  "flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-label-s",
                  i < current
                    ? "bg-[#4ade9b] text-[#0b1324]"
                    : i === current
                      ? "bg-nav-active text-ink-on-accent"
                      : "bg-overlay text-ink-muted"
                )}
              >
                {i < current ? <Icon name="check" size={16} strokeWidth={3} /> : i + 1}
              </span>
              {!last && (
                <span
                  aria-hidden="true"
                  className={cn("h-[2px] flex-1 rounded-full", i < current ? "bg-[#4ade9b]" : "bg-line-strong")}
                />
              )}
            </span>
            <span className={cn("text-label-m", i <= current ? "text-ink" : "text-ink-muted")}>
              {step}
              {i < current && <span className="sr-only"> (done)</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export default function StatusPage() {
  const { token = "" } = useParams();
  const { data, error, loading, reload } = useLoad<ApplicationStatus>(() => api.applicationStatus(token), [token]);
  const [deleted, setDeleted] = useState<{ message: string } | null>(null);

  // Once deleted the link no longer works, so the page shows only the confirmation.
  if (deleted)
    return (
      <Container className="flex max-w-[760px] flex-col gap-6 pb-8 pt-12">
        <p className="text-overline text-accent">Your application</p>
        <h1 className="text-h1 text-ink">Application status</h1>
        <SectionCard title="Application deleted" tone="light" icon="check">
          <Callout tone="success" title={deleted.message} role="status" />
          <p className="text-body-s text-ink-muted">This status link no longer works.</p>
        </SectionCard>
        <TextLink to="/careers">Open positions</TextLink>
      </Container>
    );

  if (loading && !data)
    return (
      <Container className="flex max-w-[960px] flex-col gap-6 pb-8 pt-12">
        <div role="status" aria-label="Loading your application" className="flex flex-col gap-6">
          <Skeleton className="h-12 w-2/3" />
          <Skeleton className="h-28 w-full !rounded-[28px]" />
          <Skeleton className="h-52 w-full !rounded-[32px]" />
        </div>
      </Container>
    );

  if (!data)
    return (
      <Container className="flex max-w-[760px] flex-col gap-6 pb-8 pt-12">
        <p className="text-overline text-accent">Your application</p>
        <h1 className="text-h1 text-ink">Application status</h1>
        <Callout tone="danger" title="We could not show your application" role="alert">
          {error?.status === 404
            ? "We could not find an application for this link. Check that you copied the whole link."
            : error?.message}
        </Callout>
        <TextLink to="/careers">Open positions</TextLink>
      </Container>
    );

  const current = STEP_OF_LABEL[data.stage_label] ?? -1;
  const offered = ["Offer made", "Offer accepted", "Offer declined"].includes(data.stage_label) || Boolean(data.offer);
  return (
    <Container className="flex max-w-[960px] flex-col gap-6 pb-8 pt-12">
      <header className="flex flex-col gap-3">
        <p className="text-overline text-accent">Your application</p>
        <h1 className="text-h1 text-ink">{data.job_title}</h1>
        <p className="text-body-m text-ink-muted">
          Submitted {formatDate(data.submitted_at)} · Current stage:{" "}
          <strong className="font-semibold text-ink">{data.stage_label}</strong>
        </p>
      </header>
      <Progress current={current} withOutcome={offered} />
      <p className="text-body-s text-ink-muted">
        People make every decision about your application. Once a decision has been made, you can ask for a person to
        review it.
      </p>
      {offered && <OfferCard token={token} offer={data.offer} onChanged={reload} />}
      <FeedbackCard feedback={data.feedback} />
      <BookInterview token={token} interviews={data.interviews} onChanged={reload} />
      <div className="grid gap-6 md:grid-cols-2 md:[&>*:only-child]:col-span-2">
        <ReviewCard token={token} review={data.review} onChanged={reload} />
        <SelfIdCard token={token} />
        <DataRightsCard token={token} retention={data.retention} onDeleted={setDeleted} />
      </div>
    </Container>
  );
}
