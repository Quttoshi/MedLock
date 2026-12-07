import { Outlet } from "react-router-dom";
import StaffShell from "../components/shell/StaffShell";
import { DOCTOR_LINKS } from "../components/shell/doctorLinks";
import { NotificationProvider } from "../context/NotificationContext";
import "../styles/dash.css";

// Doctor shell: left sidebar and top bar. Routes and the auth guard in App.jsx are unchanged.
function DoctorLayout() {
  return (
    <NotificationProvider>
      <StaffShell
        links={DOCTOR_LINKS}
        homePath="/doctor/dashboard"
        notificationsPath="/doctor/notifications"
        portalLabel="Doctor portal"
        roleLabel="Doctor"
      >
        <Outlet />
      </StaffShell>
    </NotificationProvider>
  );
}

export default DoctorLayout;
