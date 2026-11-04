import { useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import useLoad from "../../utils/useLoad.js";
import { formatDateTime } from "./candidate/NotesTab.jsx";

const PAGE_SIZE = 50;
const NO_FILTERS = { actor_id: "", action: "", job_id: "", date_from: "", date_to: "" };

// Words for the action filter: the raw action, with a readable form beside it.
export function actionLabel(action) {
  const text = action.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function EntityLink({ row }) {
  if (row.entity_type === "application" && row.entity_id) {
    return <Link to={`/recruiter/applications/${row.entity_id}`}>CV-{String(row.entity_id).padStart(6, "0")}</Link>;
  }
  if (row.job_id) return <Link to={`/recruiter/jobs/${row.job_id}`}>{row.job_title || `Job ${row.job_id}`}</Link>;
  return <span className="muted">{row.entity_type}</span>;
}

export default function Activity() {
  const [draft, setDraft] = useState(NO_FILTERS); // what the form shows
  const [filters, setFilters] = useState(NO_FILTERS); // what was applied
  const [page, setPage] = useState(1);
  const options = useLoad(() => api.activityFilters(), []);
  const jobs = useLoad(() => api.jobs(), []);
  const { data, error, loading } = useLoad(
    () => api.activity({ ...filters, page, page_size: PAGE_SIZE }),
    [filters, page]
  );

  const set = (patch) => setDraft({ ...draft, ...patch });
  const apply = (event) => {
    event.preventDefault();
    setPage(1);
    setFilters(draft);
  };
  const clear = () => {
    setDraft(NO_FILTERS);
    setFilters(NO_FILTERS);
    setPage(1);
  };
  const rangeProblem = draft.date_from && draft.date_to && draft.date_from > draft.date_to;

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Activity</h1>
        <a className="btn btn--secondary" href={api.activityCsvUrl(filters)} download>
          Export CSV
        </a>
      </div>
      <form className="filters" onSubmit={apply} aria-label="Filter the activity log">
        <label>
          Who
          <select value={draft.actor_id} onChange={(e) => set({ actor_id: e.target.value })}>
            <option value="">Anyone</option>
            {(options.data?.actors ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Action
          <select value={draft.action} onChange={(e) => set({ action: e.target.value })}>
            <option value="">Any action</option>
            {(options.data?.actions ?? []).map((a) => (
              <option key={a} value={a}>
                {actionLabel(a)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Job
          <select value={draft.job_id} onChange={(e) => set({ job_id: e.target.value })}>
            <option value="">Any job</option>
            {(jobs.data ?? []).map((j) => (
              <option key={j.id} value={j.id}>
                {j.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          From
          <input type="date" value={draft.date_from} onChange={(e) => set({ date_from: e.target.value })} />
        </label>
        <label>
          To
          <input type="date" value={draft.date_to} onChange={(e) => set({ date_to: e.target.value })} />
        </label>
        <Button type="submit" small disabled={Boolean(rangeProblem)}>
          Apply filters
        </Button>
        <Button variant="secondary" small onClick={clear}>
          Clear
        </Button>
      </form>
      {rangeProblem && <Alert variant="warning">The start date is after the end date.</Alert>}
      {error && <Alert variant="error">{error.message}</Alert>}
      {loading && !data && <Loading />}
      {data && (
        <>
          <p className="muted" aria-live="polite">
            {data.total} {data.total === 1 ? "entry" : "entries"}
          </p>
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Who</th>
                  <th scope="col">What happened</th>
                  <th scope="col">About</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr key={row.id}>
                    <td className="nowrap">{formatDateTime(row.at)}</td>
                    <td>{row.actor}</td>
                    <td>{row.text}</td>
                    <td>
                      <EntityLink row={row} />
                    </td>
                  </tr>
                ))}
                {data.items.length === 0 && (
                  <tr>
                    <td colSpan={4} className="muted">
                      Nothing matches these filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <nav className="btn-row" aria-label="Pages">
            <Button variant="secondary" small disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Previous
            </Button>
            <span>
              Page {data.page} of {data.pages}
            </span>
            <Button variant="secondary" small disabled={page >= data.pages} onClick={() => setPage(page + 1)}>
              Next
            </Button>
          </nav>
        </>
      )}
    </div>
  );
}
