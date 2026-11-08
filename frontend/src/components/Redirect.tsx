import { useEffect, useRef } from "react";
import { useNavigate, type NavigateOptions } from "react-router-dom";

/** Like <Navigate replace>, but it navigates exactly once. <Navigate> runs again whenever the
 *  location changes, and a screen that is fading out (see PageTransition) is still mounted while the
 *  location moves on, so it would redirect again and again until it was removed. */
export function Redirect({ to, state }: { to: string; state?: NavigateOptions["state"] }) {
  const navigate = useNavigate();
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    done.current = true;
    navigate(to, { replace: true, state });
  });
  return null;
}
