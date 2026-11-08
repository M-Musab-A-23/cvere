import { Link, useParams } from "react-router-dom";
import { Container } from "../../components/Container";
import { Badge, ButtonLink, Callout, Icon, Skeleton, TextLink } from "../../components/ui";
import { api } from "../../api.js";
import type { PublicJob } from "../../types/api";
import { closesLabel, describeJob, employmentLabel } from "../../utils/jobs";
import useLoad from "../../utils/useLoad.js";

function Meta({ job }: { job: PublicJob }) {
  const items: { icon: "briefcase" | "clock" | "map-pin"; text: string }[] = [];
  if (job.department) items.push({ icon: "briefcase", text: job.department });
  items.push({ icon: "clock", text: employmentLabel(job.employment_type) });
  if (job.location) items.push({ icon: "map-pin", text: job.location });
  return (
    <ul className="m-0 flex list-none flex-wrap gap-x-6 gap-y-2 p-0 text-label-m text-ink">
      {items.map((i) => (
        <li key={i.text} className="flex items-center gap-2">
          <Icon name={i.icon} size={16} className="text-ink-secondary" />
          {i.text}
        </li>
      ))}
    </ul>
  );
}

export default function JobDetail() {
  const { jobId } = useParams();
  const { data: job, error, loading } = useLoad<PublicJob>(() => api.publicJob(jobId), [jobId]);

  if (loading && !job)
    return (
      <Container className="flex flex-col gap-6 pb-8 pt-12">
        <div role="status" aria-label="Loading the role" className="flex flex-col gap-6">
          <Skeleton className="h-6 w-32" />
          <Skeleton className="h-24 w-full max-w-[720px]" />
          <Skeleton className="h-[320px] w-full !rounded-panel" />
        </div>
      </Container>
    );

  if (error || !job)
    return (
      <Container className="flex max-w-[640px] flex-col gap-4 pb-8 pt-12">
        <Callout tone="danger" title="This role is not available" role="alert">
          {error?.status === 404 ? "This position is not open for applications." : error?.message}
        </Callout>
        <TextLink to="/careers" icon="chevron-right">
          Back to open positions
        </TextLink>
      </Container>
    );

  const closes = closesLabel(job.closes_at, true);
  const blocks = describeJob(job.description);

  return (
    <Container className="flex flex-col gap-6 pb-8 pt-10">
      <Link
        to="/careers"
        className="focus-ring inline-flex w-fit items-center gap-2 rounded-sm text-label-m text-ink-secondary no-underline hover:text-ink"
      >
        <Icon name="chevron-left" size={16} />
        All roles
      </Link>
      <div className="flex flex-wrap gap-2">
        <Badge tone="accent">Open</Badge>
        {closes && <Badge tone="neutral">{closes}</Badge>}
      </div>
      <h1 className="max-w-[860px] text-h1 text-ink sm:text-display-l">{job.title}</h1>
      <Meta job={job} />

      <div className="mt-4 grid items-start gap-8 lg:grid-cols-[1fr_420px]">
        <article className="glass-card flex flex-col gap-4 !rounded-[32px] p-6 sm:p-9" aria-label="About the role">
          {blocks.map((b, i) =>
            b.kind === "heading" ? (
              <h2 key={i} className="mt-2 text-h4 text-ink first:mt-0">
                {b.text}
              </h2>
            ) : (
              <p key={i} className="whitespace-pre-line text-body-m text-ink-secondary">
                {b.text}
              </p>
            )
          )}
        </article>

        <aside
          aria-labelledby="assessed"
          className="glass-panel flex flex-col gap-4 !rounded-[32px] p-7 lg:sticky lg:top-6"
        >
          <h2 id="assessed" className="text-overline text-accent">
            How you will be assessed
          </h2>
          {job.assessment_criteria.length === 0 ? (
            <p className="text-body-s text-ink-muted">No criteria are published for this role.</p>
          ) : (
            <>
              <p className="text-body-s text-ink-muted">
                Each criterion is scored only from evidence in your CV, links and interviews. Criteria marked required
                are the ones we expect every successful candidate to show evidence of.
              </p>
              <ul className="m-0 flex list-none flex-col p-0">
                {job.assessment_criteria.map((c) => (
                  <li key={c.name} className="flex items-center justify-between gap-3 border-b border-line-subtle py-[15px]">
                    <div className="flex min-w-0 flex-col gap-[2px]">
                      <span className="text-label-m text-ink">{c.name}</span>
                      {c.description && <span className="text-label-s text-ink-muted">{c.description}</span>}
                    </div>
                    <Badge tone={c.must_have ? "warning" : "neutral"} className="shrink-0">
                      {c.must_have ? "Required" : "Helpful"}
                    </Badge>
                  </li>
                ))}
              </ul>
            </>
          )}
          <ButtonLink to={`/careers/${job.id}/apply`} size="L" className="w-full">
            Apply for this role
          </ButtonLink>
          <p className="flex items-center gap-2 text-label-s text-ink-muted">
            <Icon name="shield-check" size={16} className="text-accent" />
            Names never reach the model.
          </p>
        </aside>
      </div>
    </Container>
  );
}
