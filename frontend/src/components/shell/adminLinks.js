import { LayoutDashboard, Users, Stethoscope, Building2, Siren, ScrollText } from "lucide-react";

export const ADMIN_LINKS = [
  { label: "Home", to: "/admin/dashboard", Icon: LayoutDashboard, end: true },
  { label: "Users", to: "/admin/users", Icon: Users },
  { label: "Doctors", to: "/admin/doctors", Icon: Stethoscope },
  { label: "Centers", to: "/admin/medical-centers", Icon: Building2 },
  { label: "Emergency", to: "/admin/emergency", Icon: Siren },
  { label: "Audit", to: "/admin/audit-logs", Icon: ScrollText },
];

const byTo = (...paths) => ADMIN_LINKS.filter((l) => paths.includes(l.to));

// The sidebar groups: what needs an admin's decision, then what to keep an eye on.
export const ADMIN_GROUPS = [
  { links: byTo("/admin/dashboard") },
  { label: "Review", links: byTo("/admin/users", "/admin/doctors", "/admin/medical-centers") },
  { label: "Monitor", links: byTo("/admin/emergency", "/admin/audit-logs") },
];
