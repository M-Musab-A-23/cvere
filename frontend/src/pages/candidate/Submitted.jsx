import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";

export default function Submitted() {
  const state = useLocation().state;
  const [copied, setCopied] = useState(false);

  if (!state?.token) {
    return (
      <div className="page--narrow" style={{ margin: "0 auto" }}>
        <h1>Application received</h1>
        <p>
          Your status link is shown only once, right after you apply. If you have saved it, open it
          to check your status.
        </p>
        <Button to="/careers" variant="secondary">
          Back to open positions
        </Button>
      </div>
    );
  }

  const path = `/status/${state.token}`;
  const url = `${window.location.origin}${path}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="page--narrow" style={{ margin: "0 auto" }}>
      <h1>Application received</h1>
      <p>
        Thank you{state.jobTitle ? ` for applying to ${state.jobTitle}` : ""}. Your reference is{" "}
        <strong>{state.reference}</strong>.
      </p>
      <Alert variant="warning" title="Save your status link now">
        <p>
          This link is the only way to check where your application stands. We cannot look it up or
          send it again, so copy it somewhere safe.
        </p>
      </Alert>
      <div className="card stack">
        <div className="link-box">
          <code data-testid="status-link">{url}</code>
          <Button variant="secondary" onClick={copy}>
            {copied ? "Copied" : "Copy link"}
          </Button>
        </div>
        <span className="visually-hidden" role="status">
          {copied ? "Link copied to clipboard" : ""}
        </span>
        <p>
          <Link to={path}>Open your status page</Link>
        </p>
      </div>
    </div>
  );
}
