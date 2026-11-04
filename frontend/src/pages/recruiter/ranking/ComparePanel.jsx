import { Link } from "react-router-dom";
import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import { TIERS } from "./helpers.js";

function Cell({ value, highest }) {
  if (value.level == null) {
    return <span className="muted">No evidence</span>;
  }
  const confidence = value.confidence == null ? "" : `${Math.round(value.confidence * 100)}% confident`;
  return (
    <>
      <strong className={highest ? "level level--best" : "level"}>Level {value.level}</strong>
      <div className="muted">
        {confidence}
        {confidence && " · "}
        {value.evidence_count} cited
      </div>
    </>
  );
}

// Side-by-side levels for 2 to 4 candidates. Rows where the candidates differ are highlighted.
export default function ComparePanel({ jobId, ids, reveal, onClose }) {
  const { data, error, loading } = useLoad(() => api.compare(jobId, ids, reveal), [jobId, ids.join(","), reveal]);

  return (
    <section className="card" aria-labelledby="compare-heading">
      <div className="page-head">
        <h3 id="compare-heading">Compare candidates</h3>
        <Button variant="secondary" small onClick={onClose}>
          Close comparison
        </Button>
      </div>
      {error && <Alert variant="error">{error.message}</Alert>}
      {loading && !data && <Loading />}
      {data && (
        <div className="table-wrap">
          <table className="data compare">
            <caption className="visually-hidden">Dimension levels side by side</caption>
            <thead>
              <tr>
                <th scope="col">Dimension</th>
                {data.candidates.map((c) => (
                  <th scope="col" key={c.application_id}>
                    <Link to={`/recruiter/applications/${c.application_id}`}>{c.name ?? c.label}</Link>
                    <div className="muted">
                      {c.rank != null && `Rank ${c.rank}`}
                      {c.tier && ` · ${TIERS[c.tier]}`}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.dimensions.map((d) => (
                <tr key={d.dimension_key} className={d.differs ? "differs" : undefined}>
                  <th scope="row">
                    {d.name}
                    <div className="muted">
                      weight {Math.round(d.weight * 100)}%{d.must_have && " · must-have"}
                      {d.differs && " · differs"}
                    </div>
                  </th>
                  {d.values.map((v) => (
                    <td key={v.application_id}>
                      <Cell value={v} highest={d.differs && d.highest.includes(v.application_id)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
