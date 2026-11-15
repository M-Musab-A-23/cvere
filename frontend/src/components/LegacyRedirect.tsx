import { useLocation } from "react-router-dom";
import { Redirect } from "./Redirect";

/** The /app path for a path under the old /recruiter base. Other paths are returned unchanged. */
export function appPath(pathname: string): string {
  return pathname.replace(/^\/recruiter(?=\/|$)/, "/app");
}

/** Sends an old /recruiter URL to the same page under /app, keeping its params, query string,
 *  hash and history state. Replaces the history entry, so Back does not land on the old URL. */
export function LegacyRedirect() {
  const location = useLocation();
  return <Redirect to={`${appPath(location.pathname)}${location.search}${location.hash}`} state={location.state} />;
}
