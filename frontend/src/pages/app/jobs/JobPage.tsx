import { useCallback, useId, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../../../api.js";
import { STAFF, useAuth } from "../../../auth/AuthContext.jsx";
import { PageError } from "../../../components/app/PageError";
import { PageHeader } from "../../../components/app/PageHeader";
import { Badge } from "../../../components/ui/Badge";
import { Button, ButtonLink } from "../../../components/ui/Button";
import { Callout } from "../../../components/ui/Callout";
import { Icon } from "../../../components/ui/Icon";
import { Modal } from "../../../components/ui/Modal";
import { Skeleton } from "../../../components/ui/Skeleton";
import { TabPanel, Tabs } from "../../../components/ui/Tabs";
import { useToast } from "../../../components/ui/Toast";
import { EMPLOYMENT_TYPES } from "../../../utils/format.js";
import useLoad from "../../../utils/useLoad.js";
import { JobInterviewsTab } from "../interviews/plan/JobInterviewsTab";
import { ApplicationsList } from "./applications/ApplicationsList";
import { JobOverview } from "./JobOverview";
import { jobTabsFor, resolveJobTab, type JobTab } from "./jobTabs";
import { JOB_STATUS_LABELS, JOB_STATUS_TONES } from "./jobsFilter";
import { RankingTab } from "./ranking/RankingTab";
import { RubricPanel } from "./rubric/RubricPanel";
import type { RubricSummary } from "./rubric/rubricRows";
import type { Job } from "./types";

function JobSkeleton() {
  return (
    <div role="status" aria-label="Loading the job" className="flex flex-col gap-ds-md">
      <Skeleton className="h-16 w-2/3" />
      <Skeleton className="h-11 w-full max-w-xl" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

/** /app/jobs/:jobId: one job with its details, rubric, applications, ranking and interview plan in
 *  tabs. Publishing waits for an approved rubric, and a person presses every button. */
export default function JobPage() {
  const { jobId = "" } = useParams();
  const { user } = useAuth();
  const staff = STAFF.includes(user?.role ?? "");
  const tabs = jobTabsFor(staff);
  const [params, setParams] = useSearchParams();
  const tab = resolveJobTab(tabs, params.get("tab"));
  const idBase = useId();
  const toast = useToast();

  const { data: job, error, loading, reload, retry } = useLoad<Job>(() => api.job(jobId) as Promise<Job>, [jobId]);
  const { data: initialVersions } = useLoad<RubricSummary[] | null>(
    () => (staff ? (api.rubrics(jobId) as Promise<RubricSummary[]>) : Promise.resolve(null)),
    [jobId, staff]
  );
  const [versions, setVersions] = useState<RubricSummary[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [closing, setClosing] = useState(false);
  const onVersions = useCallback((list: RubricSummary[]) => setVersions(list), []);
  const hasApproved = (versions ?? initialVersions ?? []).some((v) => v.status === "approved");

  const select = (id: JobTab) => setParams(id === tabs[0].id ? {} : { tab: id }, { replace: true });

  async function run(name: string, fn: () => Promise<unknown>, done: string) {
    setActionError(null);
    setBusy(name);
    try {
      await fn();
      toast.show({ message: done });
      reload();
      return true;
    } catch (err) {
      setActionError((err as Error).message);
      return false;
    } finally {
      setBusy(null);
    }
  }

  if (loading && !job) return <JobSkeleton />;
  if (!job) {
    return (
      <div className="flex min-w-0 flex-col gap-ds-md">
        <PageHeader overline="Jobs" title="Job not available" />
        <PageError title="The job could not be loaded" message={error?.message} onRetry={retry} />
      </div>
    );
  }

  const facts = [job.department, job.location, (EMPLOYMENT_TYPES as Record<string, string>)[job.employment_type] ?? job.employment_type]
    .filter(Boolean)
    .join(" · ");

  const render = (id: JobTab) => {
    switch (id) {
      case "overview":
        return <JobOverview job={job} staff={staff} onSaved={reload} />;
      case "rubric":
        return <RubricPanel jobId={job.id} jobStatus={job.status} onVersions={onVersions} />;
      case "applications":
        return <ApplicationsList jobId={job.id} />;
      case "ranking":
        return <RankingTab jobId={job.id} />;
      case "interviews":
        return <JobInterviewsTab jobId={job.id} />;
    }
  };

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <PageHeader
        before={
          <Link to="/app/jobs" className="focus-ring inline-flex w-fit items-center gap-1 rounded-sm text-label-m text-ink-secondary hover:text-ink">
            <Icon name="arrow-left" size={16} />
            All jobs
          </Link>
        }
        overline="Jobs"
        title={job.title}
        description={facts}
        actions={
          <>
            <Badge tone={JOB_STATUS_TONES[job.status]}>{JOB_STATUS_LABELS[job.status] ?? job.status}</Badge>
            {staff && (
              <ButtonLink to={`/app/jobs/${job.id}/board`} variant="secondary" icon="board">
                Pipeline board
              </ButtonLink>
            )}
            {staff && job.status === "draft" && (
              <Button
                onClick={() => run("publish", () => api.publishJob(job.id), "The job is published")}
                loading={busy === "publish"}
                disabled={!hasApproved}
                aria-describedby={hasApproved ? undefined : `${idBase}-publish-why`}
              >
                Publish
              </Button>
            )}
            {staff && job.status === "open" && (
              <Button variant="danger" onClick={() => setClosing(true)}>
                Close job
              </Button>
            )}
          </>
        }
      />
      {staff && job.status === "draft" && !hasApproved && (
        <div id={`${idBase}-publish-why`}>
          <Callout tone="info" title="Publishing is blocked until a rubric is approved">
            Candidates are scored against the approved rubric, so the job cannot take applications before one exists. Open the Rubric
            tab to generate, review and approve it.
          </Callout>
        </div>
      )}
      {actionError && (
        <Callout tone="danger" title="That did not work" role="alert">
          {actionError}
        </Callout>
      )}
      <Tabs aria-label="Job sections" tabs={tabs} value={tab} onChange={select} idBase={idBase} />
      <div className="min-w-0">
        {tabs.map((t) => (
          <TabPanel key={t.id} idBase={idBase} id={t.id} active={t.id === tab}>
            {t.id === tab ? render(t.id) : null}
          </TabPanel>
        ))}
      </div>
      <Modal open={closing} title="Close this job" onClose={() => busy !== "close" && setClosing(false)}>
        <p className="m-0 text-body-s text-ink-secondary">
          Close <strong className="text-ink">{job.title}</strong>? It stops taking applications and leaves the careers site. Candidates
          already in the pipeline stay where they are.
        </p>
        <div className="flex flex-wrap justify-end gap-ds-xs">
          <Button variant="ghost" onClick={() => setClosing(false)} disabled={busy === "close"}>
            Cancel
          </Button>
          <Button
            variant="danger"
            loading={busy === "close"}
            onClick={async () => {
              if (await run("close", () => api.closeJob(job.id), "The job is closed")) setClosing(false);
            }}
          >
            Close job
          </Button>
        </div>
      </Modal>
    </div>
  );
}
