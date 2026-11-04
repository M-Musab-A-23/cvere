import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import ApplyForm from "./pages/candidate/ApplyForm.jsx";
import CareersList from "./pages/candidate/CareersList.jsx";
import JobDetail from "./pages/candidate/JobDetail.jsx";
import StatusPage from "./pages/candidate/StatusPage.jsx";
import Submitted from "./pages/candidate/Submitted.jsx";
import ApplicationPage from "./pages/recruiter/ApplicationPage.jsx";
import JobPage from "./pages/recruiter/JobPage.jsx";
import JobsList from "./pages/recruiter/JobsList.jsx";
import NewJob from "./pages/recruiter/NewJob.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Navigate to="/careers" replace />} />
        <Route path="/careers" element={<CareersList />} />
        <Route path="/careers/:jobId" element={<JobDetail />} />
        <Route path="/careers/:jobId/apply" element={<ApplyForm />} />
        <Route path="/application/submitted" element={<Submitted />} />
        <Route path="/status/:token" element={<StatusPage />} />
        <Route path="/recruiter/jobs" element={<JobsList />} />
        <Route path="/recruiter/jobs/new" element={<NewJob />} />
        <Route path="/recruiter/jobs/:jobId" element={<JobPage />} />
        <Route path="/recruiter/applications/:applicationId" element={<ApplicationPage />} />
        <Route path="*" element={<Navigate to="/careers" replace />} />
      </Route>
    </Routes>
  );
}
