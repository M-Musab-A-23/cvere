import { api } from "../../../../api.js";
import { Button, ButtonLink } from "../../../../components/ui/Button";
import { Callout } from "../../../../components/ui/Callout";
import { Card } from "../Card";

type Props = {
  applicationId: string;
  /** A Word file cannot be shown in the browser, so it is offered as a download instead. */
  format?: "pdf" | "docx";
  /** The PDF carries the candidate's name, so it opens only after the identity has been shown. */
  revealed: boolean;
  busy: boolean;
  onShowIdentity: () => void;
};

/** The original PDF. Showing the identity is recorded by the server, and so is opening the file. */
export function CvPdf({ applicationId, format = "pdf", revealed, busy, onShowIdentity }: Props) {
  if (!revealed) {
    return (
      <Callout tone="info" title="The original CV shows the candidate's name">
        <p className="m-0">
          Scores are blinded so they are not influenced by identity. Show the identity to open the CV; this is recorded.
        </p>
        <Button className="mt-ds-xs" variant="secondary" icon="eye" onClick={onShowIdentity} loading={busy}>
          Show identity
        </Button>
      </Callout>
    );
  }
  const url = api.cvUrl(applicationId);
  if (format === "docx") {
    return (
      <Card title="Original CV">
        <p className="m-0 text-body-s text-ink-muted">
          The candidate uploaded a Word file. Browsers cannot show it here; download it to open it in Word.
        </p>
        <ButtonLink className="mt-ds-xs" to={url} variant="secondary" icon="download" reloadDocument>
          Download the Word file
        </ButtonLink>
      </Card>
    );
  }
  return (
    <Card
      title="Original CV"
      aside={
        <ButtonLink to={url} variant="secondary" icon="external-link" target="_blank" rel="noopener noreferrer" reloadDocument>
          Open in a new tab
        </ButtonLink>
      }
    >
      <iframe title="Original CV" src={url} className="h-[640px] w-full rounded-lg border border-line-subtle bg-white" />
    </Card>
  );
}
