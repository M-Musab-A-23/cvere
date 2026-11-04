import { useCallback, useEffect, useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import Field from "../../components/Field.jsx";
import Spinner, { Loading } from "../../components/Spinner.jsx";
import { queueLabel } from "../../components/QueueIndicator.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { api } from "../../api.js";
import { formatDate, formatElapsed, parseServerDate } from "../../utils/format.js";
import RubricEditor from "./RubricEditor.jsx";

const POLL_MS = 5000;

function Elapsed({ since }) {
  const start = parseServerDate(since)?.getTime() ?? Date.now();
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span>{formatElapsed(Math.max(0, Math.floor((now - start) / 1000)))}</span>;
}

// Generate, edit, approve and revise the scoring rubric of one job.
export default function RubricPanel({ jobId, jobStatus, onVersions }) {
  const [versions, setVersions] = useState(null);
  const [version, setVersion] = useState(null); // selected version number
  const [rubric, setRubric] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null); // "generate" | "save" | "approve" | "revise"
  const [approving, setApproving] = useState(false);
  const [approver, setApprover] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(
    async (wanted) => {
      try {
        const list = await api.rubrics(jobId);
        setVersions(list);
        onVersions?.(list);
        if (list.length === 0) {
          setRubric(null);
          setVersion(null);
          return;
        }
        const target = wanted ?? list[0].version;
        setVersion(target);
        setRubric(await api.rubric(jobId, target));
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [jobId]
  );

  useEffect(() => {
    load();
  }, [load]);

  // Generation can take several minutes on a CPU, so poll until it finishes.
  const generating = rubric?.status === "generating";
  useEffect(() => {
    if (!generating) return undefined;
    const timer = setInterval(() => load(rubric.version), POLL_MS);
    return () => clearInterval(timer);
  }, [generating, rubric?.version, load]);

  async function act(name, fn, then) {
    setError(null);
    setBusy(name);
    try {
      const result = await fn();
      await then(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  const generate = () =>
    act(
      "generate",
      () => api.generateRubric(jobId),
      (started) => load(started.version)
    );
  const save = (payload) =>
    act(
      "save",
      () => api.saveRubric(rubric.id, payload),
      () => load(rubric.version)
    );
  const approve = (event) => {
    event.preventDefault();
    if (!approver.trim()) return;
    act(
      "approve",
      () => api.approveRubric(rubric.id, approver.trim()),
      () => {
        setApproving(false);
        return load(rubric.version);
      }
    );
  };
  const revise = () =>
    act(
      "revise",
      () => api.reviseRubric(rubric.id),
      (revision) => load(revision.version)
    );

  const locked = jobStatus !== "draft"; // rubric changes only matter before publishing
  return (
    <section className="card" aria-labelledby="rubric-heading">
      <div className="page-head">
        <h2 id="rubric-heading">Scoring rubric</h2>
        <div className="btn-row">
          {versions?.length > 0 && (
            <Field
              as="select"
              label="Version"
              className="inline-select"
              value={version ?? ""}
              onChange={(e) => load(Number(e.target.value))}
            >
              {versions.map((v) => (
                <option key={v.id} value={v.version}>
                  v{v.version} ({v.status})
                </option>
              ))}
            </Field>
          )}
          <Button variant="secondary" onClick={generate} busy={busy === "generate"} disabled={generating || locked}>
            {rubric ? "Generate new rubric" : "Generate rubric"}
          </Button>
        </div>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {loading && <Loading />}
      {!loading && !rubric && (
        <p className="muted">
          No rubric yet. Generate one from the job description, review it, then approve it.
        </p>
      )}

      {generating && (
        <Alert variant="info">
          <p>
            <Spinner /> Generating rubric version {rubric.version}. This can take several minutes.
            Elapsed: <Elapsed since={rubric.created_at} />
            {rubric.job_status === "queued" && <span> · {queueLabel(rubric)}</span>}
          </p>
        </Alert>
      )}

      {rubric?.status === "failed" && (
        <Alert variant="error" title="Rubric generation failed">
          <p>{rubric.error}</p>
          <Button variant="secondary" onClick={generate} busy={busy === "generate"} disabled={locked}>
            Retry
          </Button>
        </Alert>
      )}

      {rubric && ["draft", "approved"].includes(rubric.status) && (
        <>
          <p>
            <StatusBadge status={rubric.status} /> version {rubric.version}
            {rubric.source && <span className="muted"> · source: {rubric.source}</span>}
            {rubric.is_current && <span className="badge badge--ok"> Current</span>}
            {rubric.approved_by && (
              <span className="muted">
                {" "}
                · approved by {rubric.approved_by} on {formatDate(rubric.approved_at)}
              </span>
            )}
          </p>
          <RubricEditor
            rubric={rubric}
            readOnly={rubric.status === "approved"}
            onSave={save}
            saving={busy === "save"}
          />

          {rubric.status === "draft" && (
            <div className="section">
              {approving ? (
                <form className="inline-form" onSubmit={approve}>
                  <Field
                    label="Approver name"
                    value={approver}
                    onChange={(e) => setApprover(e.target.value)}
                    autoFocus
                  />
                  <Button type="submit" busy={busy === "approve"} disabled={!approver.trim()}>
                    Confirm approval
                  </Button>
                  <Button variant="secondary" onClick={() => setApproving(false)}>
                    Cancel
                  </Button>
                </form>
              ) : (
                <Button onClick={() => setApproving(true)}>Approve</Button>
              )}
              <p className="muted">Save any edits before approving. Approved versions cannot be changed.</p>
            </div>
          )}
          {rubric.status === "approved" && !locked && (
            <div className="section">
              <Button variant="secondary" onClick={revise} busy={busy === "revise"}>
                Revise
              </Button>
              <span className="muted"> Creates a new draft version; this one stays approved until the draft is.</span>
            </div>
          )}
        </>
      )}
    </section>
  );
}
