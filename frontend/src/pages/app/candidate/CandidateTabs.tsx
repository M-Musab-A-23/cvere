import { Tabs } from "../../../components/ui/Tabs";
import type { TabDef, TabId } from "./constants";

type Props = {
  tabs: readonly TabDef[];
  value: TabId;
  onChange: (id: TabId) => void;
  idBase: string;
};

/** The tab strip (Figma "Tab"): a pill bar whose active pill slides to the chosen tab with the
 *  shared spring, and does not move under reduced motion. */
export function CandidateTabs({ tabs, value, onChange, idBase }: Props) {
  return <Tabs aria-label="Candidate sections" tabs={tabs as TabDef[]} value={value} onChange={onChange} idBase={idBase} />;
}
