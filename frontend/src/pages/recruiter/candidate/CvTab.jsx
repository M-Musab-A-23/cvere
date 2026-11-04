import Alert from "../../../components/Alert.jsx";
import Button from "../../../components/Button.jsx";
import { api } from "../../../api.js";

// The original PDF. It carries the candidate's name, so it opens only after the identity has been
// shown (which is recorded). Opening it is recorded too.
export default function CvTab({ applicationId, identity, onShowIdentity, busy }) {
  if (!identity) {
    return (
      <Alert variant="info" title="The original CV shows the candidate's name">
        <p>Scores are blinded so they are not influenced by identity. Show the identity to open the CV; this is recorded.</p>
        <Button onClick={onShowIdentity} busy={busy}>
          Show identity
        </Button>
      </Alert>
    );
  }
  const url = api.cvUrl(applicationId);
  return (
    <div className="stack">
      <p>
        <a href={url} target="_blank" rel="noopener noreferrer">
          Open in a new tab
        </a>
      </p>
      <iframe title="Original CV" src={url} className="cv-frame" />
    </div>
  );
}
