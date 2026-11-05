import { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import Field, { Checkbox } from "../../components/Field.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import useLoad from "../../utils/useLoad.js";
import { validateApplication } from "../../utils/validation.js";

const EMPTY = {
  fullName: "",
  email: "",
  phone: "",
  linkedin: "",
  github: "",
  portfolio: "",
  cv: null,
  consent: false,
};

export default function ApplyForm() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const formRef = useRef(null);
  const { data: job, error: loadError, loading } = useLoad(() => api.publicJob(jobId), [jobId]);
  const [values, setValues] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const set = (field) => (event) => {
    const value = event.target.type === "checkbox" ? event.target.checked : event.target.value;
    setValues((v) => ({ ...v, [field]: value }));
  };

  async function onSubmit(event) {
    event.preventDefault();
    if (submitting) return;
    setServerError(null);
    const found = validateApplication(values);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      // Move focus to the first problem once the errors have rendered.
      setTimeout(() => formRef.current?.querySelector('[aria-invalid="true"]')?.focus(), 0);
      return;
    }

    const body = new FormData();
    body.append("full_name", values.fullName.trim());
    body.append("email", values.email.trim());
    body.append("consent", "true");
    body.append("cv", values.cv);
    if (values.phone.trim()) body.append("phone", values.phone.trim());
    if (values.linkedin.trim()) body.append("linkedin_url", values.linkedin.trim());
    if (values.github.trim()) body.append("github_url", values.github.trim());
    if (values.portfolio.trim()) body.append("portfolio_url", values.portfolio.trim());

    setSubmitting(true);
    try {
      const result = await api.apply(jobId, body);
      // The token travels in router state only; it is never written to storage.
      navigate("/application/submitted", {
        replace: true,
        state: { token: result.status_token, reference: result.reference, jobTitle: job?.title },
      });
    } catch (err) {
      setServerError(err.message);
      setSubmitting(false);
      window.scrollTo?.({ top: 0 });
    }
  }

  if (loading) return <Loading />;
  if (loadError)
    return (
      <>
        <Alert variant="error">
          {loadError.status === 404
            ? "This position is not open for applications."
            : loadError.message}
        </Alert>
        <Link to="/careers">Back to open positions</Link>
      </>
    );

  return (
    <div className="page--narrow" style={{ margin: "0 auto" }}>
      <p>
        <Link to={`/careers/${jobId}`}>← Back to the role</Link>
      </p>
      <h1>Apply: {job.title}</h1>
      {serverError && (
        <Alert variant="error" title="We could not submit your application">
          <p>{serverError}</p>
        </Alert>
      )}
      <form ref={formRef} onSubmit={onSubmit} noValidate>
        <div className="form-grid form-grid--2">
          <Field
            label="Full name"
            required
            autoComplete="name"
            value={values.fullName}
            onChange={set("fullName")}
            error={errors.fullName}
          />
          <Field
            label="Email"
            type="email"
            required
            autoComplete="email"
            value={values.email}
            onChange={set("email")}
            error={errors.email}
          />
        </div>
        <Field
          label="Phone"
          type="tel"
          optional
          autoComplete="tel"
          value={values.phone}
          onChange={set("phone")}
        />
        <div className="form-grid form-grid--2">
          <Field
            label="LinkedIn"
            optional
            hint="Web address of your profile"
            value={values.linkedin}
            onChange={set("linkedin")}
            error={errors.linkedin}
          />
          <Field
            label="GitHub"
            optional
            hint="Web address of your profile"
            value={values.github}
            onChange={set("github")}
            error={errors.github}
          />
        </div>
        <Field
          label="Portfolio or website"
          optional
          value={values.portfolio}
          onChange={set("portfolio")}
          error={errors.portfolio}
        />
        <Field
          label="CV"
          type="file"
          accept="application/pdf,.pdf"
          required
          hint="PDF only, up to 5 MB. It must contain selectable text, not a scan."
          onChange={(e) => setValues((v) => ({ ...v, cv: e.target.files?.[0] ?? null }))}
          error={errors.cv}
        />

        <div className="consent-text">
          <p>
            <strong>How we use your information</strong>
          </p>
          <p>
            We collect your name, contact details, links and CV to consider you for this role. An
            automated system helps screen applications by reading your CV and the criteria listed
            on the role; people make every decision about your application.
          </p>
          <p>
            We may check the public links you provide (for example your GitHub profile or
            certificate pages) to confirm what you list.
          </p>
          <p>
            Once a decision has been made about your application, you can ask for a person to
            review that decision. You will receive their answer.
          </p>
          <p>
            We keep your personal details and CV until {job.retention_days ?? 180} days after this
            role closes, and then remove them; if you are hired, they are kept with your employment
            records. Anonymised numbers and decisions are kept so that we can check our process is
            fair. From your status page you can download a copy of your data, and you can delete
            your application whenever you wish.
          </p>
        </div>
        <Checkbox
          label="I have read this and agree to my information being used as described."
          checked={values.consent}
          onChange={set("consent")}
          error={errors.consent}
        />

        <Button type="submit" busy={submitting}>
          {submitting ? "Submitting…" : "Submit application"}
        </Button>
        {submitting && (
          <p className="muted" role="status">
            Uploading your CV. Please keep this page open.
          </p>
        )}
      </form>
    </div>
  );
}
