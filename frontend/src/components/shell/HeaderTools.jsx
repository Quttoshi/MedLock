import NotificationBell from "./NotificationBell";
import AvatarMenu from "./AvatarMenu";
import ThemeToggle from "../../theme/ThemeToggle";

/** Theme switch, notifications and the account menu, shared by every signed in header. */
export default function HeaderTools({ notificationsPath, roleLabel }) {
  return (
    <div className="flex items-center gap-2">
      <ThemeToggle />
      <NotificationBell notificationsPath={notificationsPath} />
      <AvatarMenu roleLabel={roleLabel} />
    </div>
  );
}
