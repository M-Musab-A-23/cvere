import Alert from "../../../components/Alert.jsx";
import { Loading } from "../../../components/Spinner.jsx";
import { api } from "../../../api.js";
import useLoad from "../../../utils/useLoad.js";
import { formatDateTime } from "./NotesTab.jsx";

// Everything that happened to this application, oldest first, as sentences.
export default function TimelineTab({ applicationId, refreshKey }) {
  const { data, error, loading } = useLoad(() => api.timeline(applicationId), [applicationId, refreshKey]);
  if (loading && !data) return <Loading />;
  if (error && !data) return <Alert variant="error">{error.message}</Alert>;
  if (data.length === 0) return <p className="muted">Nothing has happened yet.</p>;
  return (
    <ol className="timeline" aria-label="Timeline">
      {data.map((entry) => (
        <li key={entry.id}>
          <time className="muted" dateTime={entry.at}>
            {formatDateTime(entry.at)}
          </time>
          <span>{entry.text}</span>
        </li>
      ))}
    </ol>
  );
}
