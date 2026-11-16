import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import ChangePassword from "./auth/ChangePassword.jsx";
import { RequireAuth, useAuth } from "./auth/AuthContext.jsx";
import AppLayout from "./components/app/AppLayout.tsx";
import { RouteExit } from "./components/PageTransition.tsx";
import SiteLayout from "./components/SiteLayout.tsx";
import DataRetention from "./pages/admin/DataRetention.jsx";
import Fairness from "./pages/admin/Fairness.jsx";
import Users from "./pages/admin/Users.jsx";
import AuthPage from "./pages/auth/AuthPage.tsx";
import ApplyForm from "./pages/candidate/ApplyForm.tsx";
import CareersList from "./pages/candidate/CareersList.tsx";
import JobDetail from "./pages/candidate/JobDetail.tsx";
import StatusPage from "./pages/candidate/StatusPage.tsx";
import Submitted from "./pages/candidate/Submitted.tsx";
import HomePage from "./pages/home/HomePage.tsx";
import Activity from "./pages/recruiter/Activity.jsx";
import BoardPage from "./pages/app/board/BoardPage.tsx";
import PipelinePage from "./pages/app/board/PipelinePage.tsx";
import Dashboard from "./pages/dashboard/Dashboard.tsx";
import Approvals from "./pages/recruiter/decision/Approvals.jsx";
import ReviewRequests from "./pages/recruiter/decision/ReviewRequests.jsx";
import CandidatePage from "./pages/recruiter/candidate/CandidatePage.jsx";
import InterviewPage from "./pages/recruiter/interviews/InterviewPage.jsx";
import MyInterviews from "./pages/recruiter/interviews/MyInterviews.jsx";
import JobPage from "./pages/recruiter/JobPage.jsx";
import JobsList from "./pages/recruiter/JobsList.jsx";
import NewJob from "./pages/recruiter/NewJob.jsx";
import { LegacyRedirect } from "./components/LegacyRedirect.tsx";
import { Redirect } from "./components/Redirect.tsx";

// Developer-only pages; the route does not exist in a production build.
const TokenGallery = import.meta.env.DEV ? lazy(() => import("./dev/TokenGallery.tsx")) : null;
const ComponentGallery = import.meta.env.DEV ? lazy(() => import("./dev/ComponentGallery.tsx")) : null;

const STAFF = ["admin", "recruiter"];

// One element for /login and /register: the page stays mounted when the URL changes between
// them, so the blade slides instead of the page reloading.
const authPage = <AuthPage />;

// /app is the dashboard for staff; an interviewer has no dashboard and goes to the jobs.
function Home() {
  const { user } = useAuth();
  return STAFF.includes(user.role) ? <Dashboard /> : <Redirect to="/app/jobs" />;
}

export default function App() {
  return <RouteExit>{(location) => <AppRoutes location={location} />}</RouteExit>;
}

// RouteExit hands over the location it rendered with, so that a screen that is fading out keeps
// showing its own page while the URL has already moved on.
function AppRoutes({ location }) {
  return (
    <Routes location={location}>
      {ComponentGallery && (
        <Route
          path="/dev/components"
          element={
            <Suspense fallback={null}>
              <ComponentGallery />
            </Suspense>
          }
        />
      )}
      {TokenGallery && (
        <Route
          path="/dev/tokens"
          element={
            <Suspense fallback={null}>
              <TokenGallery />
            </Suspense>
          }
        />
      )}
      {/* The public site (home and careers) has its own layout. */}
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/careers" element={<CareersList />} />
        <Route path="/careers/:jobId" element={<JobDetail />} />
        <Route path="/careers/:jobId/apply" element={<ApplyForm />} />
        <Route path="/application/submitted" element={<Submitted />} />
        <Route path="/status/:token" element={<StatusPage />} />
      </Route>

      {/* /login is the canonical sign-in route; /register is its request access state. */}
      <Route path="/login" element={authPage} />
      <Route path="/register" element={authPage} />
      <Route
        path="/change-password"
        element={
          <RequireAuth>
            <ChangePassword />
          </RequireAuth>
        }
      />

      {/* The workspace moved from /recruiter to /app. Old links still work: each one is replaced
          with the same page under /app, keeping params and the query string. */}
      <Route path="/recruiter" element={<LegacyRedirect />} />
      <Route path="/recruiter/jobs/*" element={<LegacyRedirect />} />
      <Route path="/recruiter/applications/*" element={<LegacyRedirect />} />
      <Route path="/recruiter/interviews/*" element={<LegacyRedirect />} />
      <Route path="/recruiter/activity" element={<LegacyRedirect />} />
      <Route path="/recruiter/reviews" element={<LegacyRedirect />} />
      <Route path="/recruiter/approvals" element={<LegacyRedirect />} />
      <Route path="/recruiter/users" element={<LegacyRedirect />} />
      <Route path="/recruiter/fairness" element={<LegacyRedirect />} />
      <Route path="/recruiter/retention" element={<LegacyRedirect />} />

      {/* The workspace lives under /app. It needs a login; some pages need a role too. */}
      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route path="/app" element={<Home />} />
        <Route path="/app/jobs" element={<JobsList />} />
        <Route element={<RequireAuth roles={STAFF} />}>
          <Route path="/app/pipeline" element={<PipelinePage />} />
          <Route path="/app/jobs/:jobId/board" element={<BoardPage />} />
          <Route path="/app/activity" element={<Activity />} />
          <Route path="/app/jobs/new" element={<NewJob />} />
          <Route path="/app/reviews" element={<ReviewRequests />} />
        </Route>
        <Route path="/app/jobs/:jobId" element={<JobPage />} />
        <Route path="/app/candidates/:applicationId" element={<CandidatePage />} />
        <Route path="/app/applications/:applicationId" element={<CandidatePage />} />
        <Route path="/app/interviews" element={<MyInterviews />} />
        <Route path="/app/interviews/:bookingId" element={<InterviewPage />} />
        <Route element={<RequireAuth roles={["admin"]} />}>
          <Route path="/app/users" element={<Users />} />
          <Route path="/app/approvals" element={<Approvals />} />
          <Route path="/app/fairness" element={<Fairness />} />
          <Route path="/app/retention" element={<DataRetention />} />
        </Route>
      </Route>
      <Route path="*" element={<Redirect to="/careers" />} />
    </Routes>
  );
}
