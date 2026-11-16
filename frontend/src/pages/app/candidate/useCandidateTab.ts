import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { resolveTab, tabsFor, type TabId } from "./constants";

/** The selected tab. The address (?tab=) is the one source of it: a tab the role does not have, or
 *  none at all, gives the first tab of the role. Choosing a tab replaces the history entry, so Back
 *  leaves the page instead of stepping through tabs. */
export function useCandidateTab(staff: boolean) {
  const [params, setParams] = useSearchParams();
  const tabs = tabsFor(staff);
  const raw = params.get("tab");
  const tab = resolveTab(tabs, raw);
  const select = useCallback(
    (id: TabId) => setParams(id === tabs[0].id ? {} : { tab: id }, { replace: true }),
    [setParams, tabs]
  );
  return { tabs, tab, raw, select };
}
