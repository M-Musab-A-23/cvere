import { useCallback, useId, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Callout } from "../../../components/ui/Callout";
import { ReasonModal } from "../../../components/ui/Modal";
import { STAFF, useAuth } from "../../../auth/AuthContext.jsx";
import VerificationTab from "./VerificationTab";
import DecisionTab from "../../recruiter/decision/DecisionTab.jsx";
import InterviewsTab from "../../recruiter/candidate/InterviewsTab.jsx";
import NotesTab from "../../recruiter/candidate/NotesTab.jsx";
import TimelineTab from "../../recruiter/candidate/TimelineTab.jsx";
import { reasonPrompt } from "../board/moves";
import { AssessmentTab } from "./AssessmentTab";
import { CandidateActions } from "./CandidateActions";
import { CandidateBreadcrumb } from "./CandidateBreadcrumb";
import { CandidateHeaderRow } from "./CandidateHeaderRow";
import { CandidateNav } from "./CandidateNav";
import { CandidatePanels } from "./CandidatePanels";
import { CandidateSkeleton } from "./CandidateSkeleton";
import { CandidateTabs } from "./CandidateTabs";
import { CandidateTitle } from "./CandidateTitle";
import { CvTab } from "./tabs/CvTab";
import { IdentityControl } from "./IdentityControl";
import { OverviewTab } from "./OverviewTab";
import { LegacyPanel } from "./LegacyPanel";
import { QueueCallout } from "./QueueCallout";
import { ShortcutHelp } from "./ShortcutHelp";
import type { TabId } from "./constants";
import { useCandidateData } from "./useCandidateData";
import { useCandidateDecision } from "./useCandidateDecision";
import { useCandidateNav } from "./useCandidateNav";
import { useCandidateShortcuts, type ShortcutMap } from "./useCandidateShortcuts";
import { useCandidateTab } from "./useCandidateTab";
import { useIdentity } from "./useIdentity";
import { useReassess } from "./useReassess";

const MIN_REASON = 10;

/** /app/candidates/:applicationId: one candidate, with the assessment, the evidence checks, the
 *  CV, interviews, decision, notes and timeline in tabs. The candidate is shown by code only until
 *  a person asks to see the identity. Staff also get the stage actions and the ranking. */
export default function CandidatePage() {
  const { applicationId = "" } = useParams();
  const { user } = useAuth();
  const staff = STAFF.includes(user?.role ?? "");
  const idBase = useId();
  const { tabs, tab, raw, select } = useCandidateTab(staff);
  const data = useCandidateData(applicationId, staff);
  const { go, previous, next, position, total, hrefFor } = useCandidateNav(data.board?.cards, applicationId, raw);
  const who = useIdentity(applicationId);
  const reassess = useReassess(applicationId, data.reloadAssessment);
  const [helpOpen, setHelpOpen] = useState(false);

  const { reloadApplication, bump } = data;
  const afterDecision = useCallback(() => {
    reloadApplication();
    bump();
  }, [reloadApplication, bump]);
  const decision = useCandidateDecision({
    applicationId,
    label: data.label,
    stage: data.stage,
    card: data.card,
    moves: data.moves,
    onDone: afterDecision,
  });

  const { request: requestDecision } = decision;
  const shortcuts = useMemo(() => {
    const keys: ShortcutMap = { "?": () => setHelpOpen((open) => !open) };
    if (staff) {
      keys.j = () => go(1);
      keys.k = () => go(-1);
      keys.s = () => requestDecision("shortlist");
      keys.r = () => requestDecision("reject");
    }
    return keys;
  }, [staff, go, requestDecision]);
  useCandidateShortcuts(shortcuts);

  const { application, assessment } = data;
  if ((application.loading && !application.data) || (assessment.loading && !data.result)) return <CandidateSkeleton />;
  const loadError = application.error ?? assessment.error;
  if (loadError && !application.data) {
    return (
      <Callout tone="danger" title="The candidate could not be loaded" role="alert">
        {loadError.message}
      </Callout>
    );
  }

  const { result, running, parsed, stage, label } = data;
  const tier = data.rankItem?.tier ?? data.card?.tier;
  const canAssess = staff && parsed && !running;
  const prompt = decision.pending ? reasonPrompt(decision.pending, { label, suggested: Boolean(data.card?.suggested) }) : null;
  const message = who.error ?? reassess.error;

  const render = (id: TabId) => {
    switch (id) {
      case "overview":
        return (
          <OverviewTab
            applicationId={applicationId}
            application={data.app}
            result={result}
            rankItem={data.rankItem}
            tier={tier}
            stage={stage}
            parsed={parsed}
          />
        );
      case "assessment":
        return (
          <AssessmentTab
            applicationId={applicationId}
            result={result}
            rankItem={data.rankItem}
            ranking={data.ranking?.candidates ?? []}
            parsed={parsed}
          />
        );
      case "verification":
        return parsed ? (
          <VerificationTab applicationId={applicationId} canVerify={staff && !running} onTick={data.reloadAll} />
        ) : (
          <p className="m-0 text-body-s text-ink-muted">The CV has not been read yet.</p>
        );
      case "cv":
        return (
          <CvTab
            applicationId={applicationId}
            application={data.app}
            identity={who.identity}
            onShowIdentity={who.reveal}
            busy={who.busy}
          />
        );
      case "interviews":
        return (
          <LegacyPanel>
            <InterviewsTab applicationId={applicationId} staff={staff} />
          </LegacyPanel>
        );
      case "decision":
        return (
          <LegacyPanel>
            <DecisionTab applicationId={applicationId} onChange={afterDecision} />
          </LegacyPanel>
        );
      case "notes":
        return (
          <LegacyPanel>
            <NotesTab applicationId={applicationId} onChange={data.bump} />
          </LegacyPanel>
        );
      case "timeline":
        return (
          <LegacyPanel>
            <TimelineTab applicationId={applicationId} refreshKey={data.version} />
          </LegacyPanel>
        );
    }
  };

  return (
    <div className="flex min-w-0 flex-col gap-ds-md">
      <header className="flex flex-col gap-ds-sm">
        <CandidateBreadcrumb jobId={data.app?.job_id} jobTitle={data.job?.title} staff={staff} position={position} total={total} />
        <CandidateHeaderRow
          title={
            <>
              <CandidateTitle
                heading={who.identity ? who.identity.name : label}
                stage={stage}
                tier={tier}
                suggested={Boolean(data.card?.suggested)}
              />
              {staff && (
                <IdentityControl label={label} identity={who.identity} busy={who.busy} onReveal={who.reveal} onHide={who.hide} />
              )}
            </>
          }
          actions={
            <>
              <div className="flex flex-wrap items-center gap-ds-sm">
                {staff && (
                  <CandidateNav
                    previousHref={previous == null ? null : hrefFor(previous)}
                    nextHref={next == null ? null : hrefFor(next)}
                  />
                )}
                <ShortcutHelp open={helpOpen} onToggle={() => setHelpOpen((open) => !open)} staff={staff} />
              </div>
              {staff && (
                <CandidateActions
                  available={data.available}
                  onDecision={requestDecision}
                  canAssess={canAssess}
                  assessLabel={result?.status === "none" ? "Assess" : "Re-assess"}
                  assessBusy={reassess.busy}
                  onAssess={reassess.start}
                />
              )}
            </>
          }
        />
      </header>

      {message && (
        <Callout tone="danger" title="That did not work" role="alert">
          {message}
        </Callout>
      )}
      {decision.notice && (
        <Callout tone="info" title="Nothing changed" role="status">
          {decision.notice}
        </Callout>
      )}
      <QueueCallout
        application={data.app}
        assessment={result}
        parsePending={data.parsePending}
        running={running}
        elapsed={data.elapsed}
      />

      <CandidateTabs tabs={tabs} value={tab} onChange={select} idBase={idBase} />
      <CandidatePanels tabs={tabs} active={tab} idBase={idBase} render={render} />

      <ReasonModal
        open={decision.pending !== null}
        title={prompt?.title ?? ""}
        warning={prompt?.warning}
        confirmLabel={prompt?.confirmLabel ?? "Confirm"}
        minLength={data.board?.min_reason ?? MIN_REASON}
        busy={decision.busy}
        error={decision.error ?? undefined}
        onConfirm={decision.confirm}
        onCancel={decision.cancel}
      />
    </div>
  );
}
