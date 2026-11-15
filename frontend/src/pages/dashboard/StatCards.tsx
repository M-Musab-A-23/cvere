import { StatCard } from "../../components/ui/StatCard";
import type { Dashboard } from "../../types/api";
import { stats } from "./helpers";

/** The four figures at the top, each a real number from the response and a link to the page where
 *  it can be acted on. */
export function StatCards({ data }: { data: Dashboard }) {
  const s = stats(data);
  const cards = [
    {
      to: "/app/jobs",
      icon: "briefcase",
      value: s.openJobs,
      label: "Open jobs",
      helper: s.closingThisWeek === 0 ? "None close this week" : `${s.closingThisWeek} closing this week`,
    },
    {
      to: "/app/jobs",
      icon: "file-text",
      value: s.applications,
      label: "Applications",
      helper: `${s.awaitingDecision} screened, waiting for a decision`,
    },
    {
      to: "/app/jobs",
      icon: "award",
      value: s.suggested,
      label: "Suggested candidates",
      helper: s.suggested === 0 ? "None waiting for a decision" : "The ranking suggests them",
    },
    {
      to: "/app/reviews",
      icon: "message",
      value: s.reviewRequests,
      label: "Review requests",
      helper: s.reviewRequests === 0 ? "Nobody is waiting" : "Candidates asking for a person to look",
    },
  ] as const;
  return (
    <section aria-label="Key figures" className="grid grid-cols-1 gap-ds-md sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <StatCard key={card.label} to={card.to} value={String(card.value)} label={card.label} helper={card.helper} icon={card.icon} />
      ))}
    </section>
  );
}
