import { Card } from "../../Card";
import { Brief, OpenIssues, Recommendations } from "./PacketParts";
import { PacketTable } from "./PacketTable";
import type { Packet } from "./types";

/** The decision packet in titled sections: the levels, the panel, the open issues and the brief. */
export function PacketView({ packet, applicationId }: { packet: Packet; applicationId: string }) {
  return (
    <>
      <Card title="Levels" subtitle="CV, interviews and the combined level of each dimension">
        <PacketTable packet={packet} />
        <p className="m-0 text-label-s text-ink-muted">
          Combined level = {packet.weights.interview} × interview mean + {packet.weights.cv} × CV level (the CV level alone where
          nobody rated the dimension, the interview mean alone where the CV has no level).
        </p>
      </Card>
      <Card title="Recommendations">
        <Recommendations counts={packet.recommendations} majority={packet.panel_majority} />
      </Card>
      <Card title="Open issues">
        <OpenIssues issues={packet.open_issues} />
      </Card>
      <Card title="Brief">
        <Brief brief={packet.brief} applicationId={applicationId} />
      </Card>
    </>
  );
}
