import type { ReactNode } from "react";
import { TabPanel } from "../../../components/ui/Tabs";
import type { TabDef, TabId } from "./constants";

type Props = {
  tabs: readonly TabDef[];
  active: TabId;
  /** The same value the tab strip got, so each tab's aria-controls points at its panel. */
  idBase: string;
  render: (id: TabId) => ReactNode;
};

/** One tabpanel per tab, labelled by its tab. Only the selected panel has content; the others are
 *  hidden, so the tabs' aria-controls always point at an element that exists. */
export function CandidatePanels({ tabs, active, idBase, render }: Props) {
  return (
    <>
      {tabs.map((t) => (
        <TabPanel key={t.id} idBase={idBase} id={t.id} active={t.id === active}>
          {t.id === active ? render(t.id) : null}
        </TabPanel>
      ))}
    </>
  );
}
