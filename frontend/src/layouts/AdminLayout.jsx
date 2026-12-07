import { Outlet } from "react-router-dom";
import StaffShell from "../components/shell/StaffShell";
import { ADMIN_GROUPS } from "../components/shell/adminLinks";
import { NotificationProvider } from "../context/NotificationContext";
import "../styles/dash.css";

// Admin shell: left sidebar (Review and Monitor groups) and top bar. Routes and the auth guard in App.jsx are unchanged.
function AdminLayout() {
  return (
    <NotificationProvider>
      <StaffShell
        groups={ADMIN_GROUPS}
        homePath="/admin/dashboard"
        notificationsPath="/admin/notifications"
        portalLabel="Admin"
        roleLabel="Administrator"
      >
        <Outlet />
      </StaffShell>
    </NotificationProvider>
  );
}

export default AdminLayout;
