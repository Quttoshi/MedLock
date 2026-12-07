import { lazy, Suspense } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import LandingPage from "./pages/landing/LandingPage";
import LoginPage from "./pages/auth/LoginPage";
import RegisterPage from "./pages/auth/RegisterPage";
import VerifyEmailPage from "./pages/auth/VerifyEmailPage";
import RoleSelectPage from "./pages/auth/RoleSelectPage";

// Patient
import PatientLayout from "./layouts/PatientLayout";
import DashboardHome from "./pages/patient/DashboardHome";
import MyReports from "./pages/patient/MyReports";
import ReportDetail from "./pages/patient/ReportDetail";
import UploadReport from "./pages/patient/UploadReport";
import AccessRequests from "./pages/patient/AccessRequests";
import Notifications from "./pages/patient/Notifications";
import HealthTrends from "./pages/patient/HealthTrends";
import TestDetail from "./pages/patient/TestDetail";

// Admin
import AdminLayout from "./layouts/AdminLayout";
import AdminDashboardHome from "./pages/admin/DashboardHome";
import AdminUsers from "./pages/admin/Users";
import AdminDoctors from "./pages/admin/Doctors";
import AdminMedicalCenters from "./pages/admin/MedicalCenters";
import AdminAuditLogs from "./pages/admin/AuditLogs";
import AdminEmergencyAccess from "./pages/admin/EmergencyAccess";
import AdminNotifications from "./pages/admin/Notifications";

// Doctor
import DoctorLayout from "./layouts/DoctorLayout";
import DoctorDashboardHome from "./pages/doctor/DashboardHome";
import DoctorAccessRequests from "./pages/doctor/AccessRequests";
import DoctorNotifications from "./pages/doctor/Notifications";
import DoctorAffiliation from "./pages/doctor/Affiliation";
import MyPatients from "./pages/doctor/MyPatients";
import PatientReports from "./pages/doctor/PatientReports";
import DoctorEmergency from "./pages/doctor/Emergency";
import ReportViewer from "./pages/doctor/ReportViewer";

// Medical Center
import MCLayout from "./layouts/MCLayout";
import MCDashboardHome from "./pages/mc/DashboardHome";
import MCUploadReport from "./pages/mc/UploadReport";
import MCMyReports from "./pages/mc/MyReports";
import MCMyDoctors from "./pages/mc/MyDoctors";
import MCNotifications from "./pages/mc/Notifications";
import ProtectedRoute from "./components/ProtectedRoute";

// Dev only: component gallery. import.meta.env.DEV is false in a production
// build, so this page and its code are left out of what ships.
const ComponentGallery = import.meta.env.DEV
  ? lazy(() => import("./dev/ComponentGallery"))
  : null;

function App() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RoleSelectPage />} />
      <Route path="/register/:role" element={<RegisterPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />

      {/* Dev only: component gallery, not present in a production build */}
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

      {/* Patient */}
      <Route
        path="/patient"
        element={
          <ProtectedRoute allowedRoles={["patient"]}>
            <PatientLayout />
          </ProtectedRoute>
        }
      >
        <Route path="dashboard" element={<DashboardHome />} />
        <Route path="reports" element={<MyReports />} />
        <Route path="reports/:id" element={<ReportDetail />} />
        <Route path="health" element={<HealthTrends />} />
        <Route path="health/:code" element={<TestDetail />} />
        <Route path="upload" element={<UploadReport />} />
        <Route path="access-requests" element={<AccessRequests />} />
        <Route path="notifications" element={<Notifications />} />
      </Route>

      {/* Admin */}
      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={["admin"]}>
            <AdminLayout />
          </ProtectedRoute>
        }
      >
        <Route path="dashboard" element={<AdminDashboardHome />} />
        <Route path="users" element={<AdminUsers />} />
        <Route path="doctors" element={<AdminDoctors />} />
        <Route path="medical-centers" element={<AdminMedicalCenters />} />
        <Route path="audit-logs" element={<AdminAuditLogs />} />
        <Route path="emergency" element={<AdminEmergencyAccess />} />
        <Route path="notifications" element={<AdminNotifications />} />
      </Route>

      {/* Doctor */}
      <Route
        path="/doctor"
        element={
          <ProtectedRoute allowedRoles={["doctor"]}>
            <DoctorLayout />
          </ProtectedRoute>
        }
      >
        <Route path="dashboard" element={<DoctorDashboardHome />} />
        <Route path="patients" element={<MyPatients />} />
        <Route path="patients/:patientId/reports" element={<PatientReports />} />
        <Route path="patients/:patientId/reports/:reportId/view" element={<ReportViewer />} />
        <Route path="access-requests" element={<DoctorAccessRequests />} />
        <Route path="affiliation" element={<DoctorAffiliation />} />
        <Route path="emergency" element={<DoctorEmergency />} />
        <Route path="notifications" element={<DoctorNotifications />} />
      </Route>

      {/* Medical Center */}
      <Route
        path="/mc"
        element={
          <ProtectedRoute allowedRoles={["medical_center"]}>
            <MCLayout />
          </ProtectedRoute>
        }
      >
        <Route path="dashboard" element={<MCDashboardHome />} />
        <Route path="upload" element={<MCUploadReport />} />
        <Route path="reports" element={<MCMyReports />} />
        <Route path="doctors" element={<MCMyDoctors />} />
        <Route path="notifications" element={<MCNotifications />} />
      </Route>
    </Routes>
  );
}

export default App;


