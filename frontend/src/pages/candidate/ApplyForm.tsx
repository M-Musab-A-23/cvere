import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Container } from "../../components/Container";
import { Button, Callout, Checkbox, CvUpload, Icon, Input, Skeleton, TextLink } from "../../components/ui";
import { api } from "../../api.js";
import type { PublicJob, SubmittedApplication } from "../../types/api";
import { cn } from "../../utils/cn";
import useLoad from "../../utils/useLoad.js";
import { validateApplication } from "../../utils/validation.js";

type Values = {
  fullName: string;
  email: string;
  phone: string;
  linkedin: string;
  github: string;
  portfolio: string;
  cv: File | null;
  consent: boolean;
};

const EMPTY: Values = { fullName: "", email: "", phone: "", linkedin: "", github: "", portfolio: "", cv: null, consent: false };

type Errors = Partial<Record<keyof Values, string>>;

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** The three steps beside the form. A step is done once its part of the form is filled in; the
 *  first one that is not done is the current one. This is guidance only: nothing is locked. */
function Steps({ values }: { values: Values }) {
  const steps = [
    { title: "Your details", note: "Name and email", done: values.fullName.trim() !== "" && EMAIL_RE.test(values.email.trim()) },
    { title: "Your CV", note: "PDF, up to 5 MB", done: values.cv !== null },
    { title: "Consent", note: "What happens to your data", done: values.consent },
  ];
  const current = steps.findIndex((s) => !s.done);
  return (
    <ol className="glass-panel m-0 flex list-none flex-col gap-1 !rounded-card p-3" aria-label="Application steps">
      {steps.map((s, i) => (
        <li
          key={s.title}
          aria-current={i === current ? "step" : undefined}
          className={cn("flex items-center gap-3 rounded-[12px] px-3 py-[10px]", i === current && "bg-overlay")}
        >
          <span
            aria-hidden="true"
            className={cn(
              "flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-label-s",
              s.done ? "bg-[#4ade9b] text-[#0b1324]" : i === current ? "bg-nav-active text-ink-on-accent" : "bg-overlay text-ink-muted"
            )}
          >
            {s.done ? <Icon name="check" size={14} strokeWidth={3} /> : i + 1}
          </span>
          <span className="flex flex-col">
            <span className="text-label-m text-ink">
              {s.title}
              {s.done && <span className="sr-only"> (done)</span>}
            </span>
            <span className="text-label-s text-ink-muted">{s.note}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}

export default function ApplyForm() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const formRef = useRef<HTMLFormElement>(null);
  const { data: job, error: loadError, loading } = useLoad<PublicJob>(() => api.publicJob(jobId), [jobId]);
  const [values, setValues] = useState<Values>(EMPTY);
  const [errors, setErrors] = useState<Errors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState<number | undefined>(undefined);

  const set =
    (field: "fullName" | "email" | "phone" | "linkedin" | "github" | "portfolio") => (e: ChangeEvent<HTMLInputElement>) =>
      setValues((v) => ({ ...v, [field]: e.target.value }));

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setServerError(null);
    const found = validateApplication(values) as Errors;
    setErrors(found);
    if (Object.keys(found).length > 0) {
      // Move focus to the first problem once the errors have rendered.
      setTimeout(() => formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
      return;
    }

    const body = new FormData();
    body.append("full_name", values.fullName.trim());
    body.append("email", values.email.trim());
    body.append("consent", "true");
    body.append("cv", values.cv as File);
    if (values.phone.trim()) body.append("phone", values.phone.trim());
    if (values.linkedin.trim()) body.append("linkedin_url", values.linkedin.trim());
    if (values.github.trim()) body.append("github_url", values.github.trim());
    if (values.portfolio.trim()) body.append("portfolio_url", values.portfolio.trim());

    setSubmitting(true);
    setProgress(0);
    try {
      const result: SubmittedApplication = await api.apply(jobId, body, setProgress);
      // The token travels in router state only; it is never written to storage.
      navigate("/application/submitted", {
        replace: true,
        state: { token: result.status_token, reference: result.reference, jobTitle: job?.title },
      });
    } catch (err) {
      setServerError((err as Error).message);
      setSubmitting(false);
      setProgress(undefined);
      window.scrollTo?.({ top: 0 });
    }
  }

  if (loading && !job)
    return (
      <Container className="pb-8 pt-12">
        <div role="status" aria-label="Loading the application form" className="grid gap-10 lg:grid-cols-[460px_1fr]">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-[640px] w-full !rounded-[32px]" />
        </div>
      </Container>
    );

  if (loadError || !job)
    return (
      <Container className="flex max-w-[640px] flex-col gap-4 pb-8 pt-12">
        <Callout tone="danger" title="This role is not available" role="alert">
          {loadError?.status === 404 ? "This position is not open for applications." : loadError?.message}
        </Callout>
        <TextLink to="/careers">Back to open positions</TextLink>
      </Container>
    );

  return (
    <Container className="grid items-start gap-10 pb-8 pt-10 lg:grid-cols-[460px_1fr] lg:gap-20">
      <div className="flex flex-col gap-6 lg:sticky lg:top-6">
        <Link
          to={`/careers/${jobId}`}
          className="focus-ring inline-flex w-fit items-center gap-2 rounded-sm text-label-m text-ink-secondary no-underline hover:text-ink"
        >
          <Icon name="chevron-left" size={16} />
          Back to the role
        </Link>
        <div className="flex flex-col gap-4">
          <p className="text-overline text-accent">Apply</p>
          <h1 className="text-h1 text-ink">{job.title}</h1>
          <p className="text-body-m text-ink-muted">About 5 minutes. You will get a private link to follow your application.</p>
        </div>
        <div className="hidden flex-col gap-4 lg:flex">
          <Steps values={values} />
          <Callout tone="info" title="Tip for a stronger application">
            Add your GitHub or portfolio link. We check only the links you give us, and a working link can raise how
            confident the assessment is.
          </Callout>
        </div>
      </div>

      <form
        ref={formRef}
        onSubmit={onSubmit}
        noValidate
        aria-label={`Application for ${job.title}`}
        className="glass-card flex flex-col gap-8 !rounded-[32px] p-6 sm:p-9"
      >
        {serverError && (
          <Callout tone="danger" title="We could not submit your application" role="alert">
            {serverError}
          </Callout>
        )}

        <fieldset className="m-0 flex min-w-0 flex-col gap-5 border-0 p-0">
          <legend className="mb-5 text-h3 text-ink">Your details</legend>
          <div className="grid gap-5 sm:grid-cols-2">
            <Input
              label="Full name"
              autoComplete="name"
              aria-required="true"
              helper="As it appears on your CV."
              value={values.fullName}
              onChange={set("fullName")}
              error={errors.fullName}
            />
            <Input
              label="Email address"
              type="email"
              autoComplete="email"
              aria-required="true"
              helper="We send your status link here."
              value={values.email}
              onChange={set("email")}
              error={errors.email}
            />
          </div>
          <Input label="Phone (optional)" type="tel" autoComplete="tel" value={values.phone} onChange={set("phone")} />
          <div className="grid gap-5 sm:grid-cols-2">
            <Input
              label="GitHub (optional)"
              placeholder="github.com/your-name"
              helper="We may check public repositories you link."
              value={values.github}
              onChange={set("github")}
              error={errors.github}
            />
            <Input
              label="LinkedIn (optional)"
              placeholder="linkedin.com/in/your-name"
              helper="Web address of your profile."
              value={values.linkedin}
              onChange={set("linkedin")}
              error={errors.linkedin}
            />
          </div>
          <Input
            label="Portfolio or website (optional)"
            placeholder="https://"
            helper="Any public page about your work."
            value={values.portfolio}
            onChange={set("portfolio")}
            error={errors.portfolio}
          />
        </fieldset>

        <fieldset className="m-0 flex min-w-0 flex-col gap-4 border-0 p-0">
          <legend className="mb-4 text-h3 text-ink">Your CV</legend>
          <CvUpload
            file={values.cv}
            onChange={(cv) => setValues((v) => ({ ...v, cv }))}
            progress={submitting ? progress : undefined}
            error={errors.cv}
            disabled={submitting}
          />
          <p className="text-label-s text-ink-muted">It must contain selectable text, not a scan.</p>
        </fieldset>

        <fieldset className="m-0 flex min-w-0 flex-col gap-4 border-0 p-0">
          <legend className="mb-4 text-h3 text-ink">Consent</legend>
          <div className="flex flex-col gap-3 rounded-lg border border-line-subtle p-5 text-body-s text-ink-secondary">
            <p>
              <strong className="text-ink">How we use your information</strong>
            </p>
            <p>
              We collect your name, contact details, links and CV to consider you for this role. An automated system
              helps screen applications by reading your CV and the criteria listed on the role; people make every
              decision about your application.
            </p>
            <p>
              We may check the public links you provide (for example your GitHub profile or certificate pages) to
              confirm what you list.
            </p>
            <p>
              Once a decision has been made about your application, you can ask for a person to review that decision.
              You will receive their answer.
            </p>
            <p>
              We keep your personal details and CV until {job.retention_days ?? 180} days after this role closes, and
              then remove them; if you are hired, they are kept with your employment records. Anonymised numbers and
              decisions are kept so that we can check our process is fair. From your status page you can download a
              copy of your data, and you can delete your application whenever you wish.
            </p>
            <Checkbox
              label="I have read this and agree to my information being used as described."
              checked={values.consent}
              onChange={(e) => setValues((v) => ({ ...v, consent: e.target.checked }))}
              error={errors.consent}
            />
          </div>
        </fieldset>

        <div className="flex flex-wrap items-center justify-end gap-4">
          <p className="text-label-s text-ink-muted">You can’t edit an application after you submit it.</p>
          <Button type="submit" size="L" loading={submitting}>
            {submitting ? "Submitting…" : "Submit application"}
          </Button>
        </div>
        {submitting && (
          <p className="text-label-s text-ink-muted" role="status">
            Uploading your CV. Please keep this page open.
          </p>
        )}
      </form>
    </Container>
  );
}
