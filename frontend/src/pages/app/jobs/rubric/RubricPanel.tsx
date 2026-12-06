import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../../../api.js";
import { Badge } from "../../../../components/ui/Badge";
import { Button } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Modal } from "../../../../components/ui/Modal";
import { Select } from "../../../../components/ui/Select";
import { Skeleton } from "../../../../components/ui/Skeleton";
import { useToast } from "../../../../components/ui/Toast";
import { formatDate, formatElapsed, parseServerDate } from "../../../../utils/format.js";
import { queueLabel } from "../../../../utils/queue";
import { Card } from "../../candidate/Card";
import { RubricEditor } from "./RubricEditor";
import { rubricSource, rubricStatusLabel } from "./rubricLabels";
import type { Rubric, RubricSummary } from "./rubricRows";

const POLL_MS = 5000;

const STATUS_TONES: Record<Rubric["status"], "neutral" | "success" | "info" | "danger"> = {
  draft: "neutral",
  approved: "success",
  generating: "info",
  failed: "danger",
};

function Elapsed({ since }: { since: string | null | undefined }) {
  const start = parseServerDate(since)?.getTime() ?? Date.now();
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span className="tabular-nums">{formatElapsed(Math.max(0, Math.floor((now - start) / 1000)))}</span>;
}

type Props = {
  jobId: number;
  jobStatus: string;
  /** Tells the page which versions exist, so it knows whether one is approved. */
  onVersions?: (versions: RubricSummary[]) => void;
};

/** Generate, edit, approve and revise the scoring rubric of one job. A person approves every
 *  version; nothing is approved on its own. */
export function RubricPanel({ jobId, jobStatus, onVersions }: Props) {
  const [versions, setVersions] = useState<RubricSummary[] | null>(null);
  const [version, setVersion] = useState<number | null>(null);
  const [rubric, setRubric] = useState<Rubric | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [approving, setApproving] = useState(false);
  const [loading, setLoading] = useState(true);
  const toast = useToast();
  const report = useRef(onVersions);
  report.current = onVersions;

  const load = useCallback(
    async (wanted?: number) => {
      try {
        const list = (await api.rubrics(jobId)) as RubricSummary[];
        setVersions(list);
        report.current?.(list);
        if (list.length === 0) {
          setRubric(null);
          setVersion(null);
          return;
        }
        const target = wanted ?? list[0].version;
        setVersion(target);
        setRubric((await api.rubric(jobId, target)) as Rubric);
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setLoading(false);
      }
    },
    [jobId]
  );

  useEffect(() => {
    load();
  }, [load]);

  // Generation can take several minutes on a CPU, so poll until it finishes.
  const generating = rubric?.status === "generating";
  const current = rubric?.version;
  useEffect(() => {
    if (!generating || current == null) return undefined;
    const timer = setInterval(() => load(current), POLL_MS);
    return () => clearInterval(timer);
  }, [generating, current, load]);

  async function act<T>(name: string, fn: () => Promise<T>, then: (result: T) => Promise<unknown> | unknown, done?: string) {
    setError(null);
    setBusy(name);
    try {
      const result = await fn();
      await then(result);
      if (done) toast.show({ message: done });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const generate = () =>
    act("generate", () => api.generateRubric(jobId) as Promise<{ version: number }>, (started) => load(started.version), "Rubric generation started");
  const locked = jobStatus !== "draft"; // rubric changes only matter before publishing
  const source = rubricSource(rubric?.source);
  const isSparse = rubric?.warnings?.some((w) => w.startsWith("sparse:")) ?? false;

  return (
    <Card
      title="Scoring rubric"
      aside={
        <div className="flex flex-wrap items-end gap-ds-xs">
          {versions && versions.length > 0 && (
            <Select
              label="Version"
              value={String(version ?? "")}
              onChange={(e) => load(Number(e.target.value))}
              options={versions.map((v) => ({ value: String(v.version), label: `v${v.version} (${rubricStatusLabel(v.status)})` }))}
            />
          )}
          <Button variant="secondary" onClick={generate} loading={busy === "generate"} disabled={generating || locked}>
            {rubric ? "Generate new rubric" : "Generate rubric"}
          </Button>
        </div>
      }
    >
      {error && (
        <Callout tone="danger" title="That did not work" role="alert">
          {error}
        </Callout>
      )}
      {loading && <Skeleton className="h-40 w-full" />}
      {!loading && !rubric && (
        <p className="m-0 text-body-s text-ink-muted">No rubric yet. Generate one from the job description, review it, then approve it.</p>
      )}
      {rubric && generating && (
        <Callout tone="info" title={`Generating rubric version ${rubric.version}`} role="status">
          This can take several minutes. Elapsed: <Elapsed since={rubric.created_at} />
          {rubric.job_status === "queued" && <span> · {queueLabel(rubric)}</span>}
        </Callout>
      )}
      {rubric?.status === "failed" && (
        <Callout tone="danger" title="Rubric generation failed" role="alert">
          <p className="m-0">{rubric.error}</p>
          <Button className="mt-ds-xs" variant="secondary" onClick={generate} loading={busy === "generate"} disabled={locked}>
            Retry
          </Button>
        </Callout>
      )}
      {rubric && (rubric.status === "draft" || rubric.status === "approved") && (
        <>
          <p className="m-0 flex flex-wrap items-center gap-2 text-body-s text-ink-secondary">
            <Badge tone={STATUS_TONES[rubric.status]}>{rubricStatusLabel(rubric.status)}</Badge>
            {isSparse && <Badge tone="warning">Sparse posting</Badge>}
            <span>version {rubric.version}</span>
            {source && (
              <span className="text-ink-muted" title={source.hint}>
                · {source.label}
              </span>
            )}
            {rubric.is_current && <Badge tone="success">Current</Badge>}
            {rubric.approved_by && (
              <span className="text-ink-muted">
                · approved by {rubric.approved_by} on {formatDate(rubric.approved_at)}
              </span>
            )}
          </p>
          <RubricEditor
            rubric={rubric}
            readOnly={rubric.status === "approved"}
            saving={busy === "save"}
            onSave={(payload) => act("save", () => api.saveRubric(rubric.id, payload), () => load(rubric.version), "Rubric saved")}
          />
          {rubric.status === "draft" && (
            <div className="flex flex-wrap items-center gap-ds-sm">
              <Button onClick={() => setApproving(true)}>Approve</Button>
              <span className="text-label-s text-ink-muted">Save any edits before approving. Approved versions cannot be changed.</span>
            </div>
          )}
          {rubric.status === "approved" && !locked && (
            <div className="flex flex-wrap items-center gap-ds-sm">
              <Button
                variant="secondary"
                onClick={() =>
                  act("revise", () => api.reviseRubric(rubric.id) as Promise<{ version: number }>, (revision) => load(revision.version), "A new draft version was made")
                }
                loading={busy === "revise"}
              >
                Revise
              </Button>
              <span className="text-label-s text-ink-muted">Creates a new draft version; this one stays approved until the draft is.</span>
            </div>
          )}
          <Modal open={approving} title="Approve this rubric" onClose={() => busy !== "approve" && setApproving(false)}>
            <p className="m-0 text-body-s text-ink-secondary">
              Approve version {rubric.version} under your name? It cannot be changed afterwards, and it is what candidates are scored
              against.
            </p>
            <div className="flex flex-wrap justify-end gap-ds-xs">
              <Button variant="ghost" onClick={() => setApproving(false)} disabled={busy === "approve"}>
                Cancel
              </Button>
              <Button
                loading={busy === "approve"}
                onClick={() =>
                  act(
                    "approve",
                    () => api.approveRubric(rubric.id),
                    () => {
                      setApproving(false);
                      return load(rubric.version);
                    },
                    "Rubric approved"
                  )
                }
              >
                Confirm approval
              </Button>
            </div>
          </Modal>
        </>
      )}
    </Card>
  );
}
