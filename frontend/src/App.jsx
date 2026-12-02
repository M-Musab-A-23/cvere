import { createElement, lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { RequireAuth, useAuth } from "./auth/AuthContext.jsx";
import { RouteExit } from "./components/PageTransition.tsx";
import SiteLayout from "./components/SiteLayout.tsx";
import AuthPage from "./pages/auth/AuthPage.tsx";
import ApplyForm from "./pages/candidate/ApplyForm.tsx";
import CareersList from "./pages/candidate/CareersList.tsx";
import JobDetail from "./pages/candidate/JobDetail.tsx";
import StatusPage from "./pages/candidate/StatusPage.tsx";
import Submitted from "./pages/candidate/Submitted.tsx";
import HomePage from "./pages/home/HomePage.tsx";
import { LegacyRedirect } from "./components/LegacyRedirect.tsx";
import { Redirect } from "./components/Redirect.tsx";
import { loaders } from "./staffPages.js";

// The staff workspace is split from the public site: a visitor to the home page or the careers
// pages never downloads it (see staffPages.js).
const ChangePassword = lazy(loaders.ChangePassword);
const AppLayout = lazy(loaders.AppLayout);
const Dashboard = lazy(loaders.Dashboard);
const JobsList = lazy(loaders.JobsList);
const NewJob = lazy(loaders.NewJob);
const JobPage = lazy(loaders.JobPage);
const BoardPage = lazy(loaders.BoardPage);
const PipelinePage = lazy(loaders.PipelinePage);
const CandidatePage = lazy(loaders.CandidatePage);
const MyInterviews = lazy(loaders.MyInterviews);
const InterviewPage = lazy(loaders.InterviewPage);
const Approvals = lazy(loaders.Approvals);
const ReviewRequests = lazy(loaders.ReviewRequests);
const Activity = lazy(loaders.Activity);
const Fairness = lazy(loaders.Fairness);
const Users = lazy(loaders.Users);
const DataRetention = lazy(loaders.DataRetention);
const NotFound = lazy(loaders.NotFound);

// While a staff page's code loads, the panel says so; the shell stays where it is.
function PageLoading() {
  return (
    <p role="status" className="text-body-s text-ink-muted">
      Loading
    </p>
  );
}

// A lazily loaded page, with its loading state.
const page = (component) => <Suspense fallback={<PageLoading />}>{createElement(component)}</Suspense>;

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
  return STAFF.includes(user.role) ? page(Dashboard) : <Redirect to="/app/jobs" />;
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
            {page(ChangePassword)}
          </RequireAuth>
        }
      />

      {/* The workspace moved from /recruiter to /app. Old links still work: each one is replaced
          with the same page under /app, keeping params and the query string. */}
      <Route path="/recruiter" element={<LegacyRedirect />} />
      <Route path="/recruiter/jobs/*" element={<LegacyRedirect />} />
      <Route path="/recruiter/applications/*" element={<LegacyRedirect />} />
      <Route path="/app/applications/*" element={<LegacyRedirect />} />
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
            <Suspense fallback={<PageLoading />}>
              <AppLayout />
            </Suspense>
          </RequireAuth>
        }
      >
        <Route path="/app" element={<Home />} />
        <Route path="/app/jobs" element={page(JobsList)} />
        <Route element={<RequireAuth roles={STAFF} />}>
          <Route path="/app/pipeline" element={page(PipelinePage)} />
          <Route path="/app/jobs/:jobId/board" element={page(BoardPage)} />
          <Route path="/app/activity" element={page(Activity)} />
          <Route path="/app/jobs/new" element={page(NewJob)} />
          <Route path="/app/reviews" element={page(ReviewRequests)} />
        </Route>
        <Route path="/app/jobs/:jobId" element={page(JobPage)} />
        <Route path="/app/candidates/:applicationId" element={page(CandidatePage)} />
        <Route path="/app/interviews" element={page(MyInterviews)} />
        <Route path="/app/interviews/:bookingId" element={page(InterviewPage)} />
        <Route element={<RequireAuth roles={["admin"]} />}>
          <Route path="/app/users" element={page(Users)} />
          <Route path="/app/approvals" element={page(Approvals)} />
          <Route path="/app/fairness" element={page(Fairness)} />
          <Route path="/app/retention" element={page(DataRetention)} />
        </Route>
        {/* Any other /app address is a not-found page inside the workspace, not the careers page. */}
        <Route path="/app/*" element={page(NotFound)} />
      </Route>
      {/* A public address that does not exist goes to the careers page. */}
      <Route path="*" element={<Redirect to="/careers" />} />
    </Routes>
  );
}
