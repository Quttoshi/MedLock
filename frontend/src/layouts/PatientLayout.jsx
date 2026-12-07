import { Outlet } from "react-router-dom";
import PatientTopNav from "../components/shell/PatientTopNav";
import MobileTabBar from "../components/shell/MobileTabBar";
import SkipLink from "../components/shell/SkipLink";
import { NotificationProvider } from "../context/NotificationContext";
import "../styles/dash.css";

// Patient shell: a top bar (plus a bottom tab bar on phones), then the page.
// Routes, the auth guard in App.jsx and the notification provider are unchanged.
function PatientLayout() {
  return (
    <NotificationProvider>
      <div className="dash min-h-screen bg-canvas pb-20 font-sans text-ink md:pb-0">
        <SkipLink />
        <PatientTopNav />
        <main id="main" className="app-main mx-auto w-full max-w-[1280px]">
          <Outlet />
        </main>
        <MobileTabBar />
      </div>
    </NotificationProvider>
  );
}

export default PatientLayout;
