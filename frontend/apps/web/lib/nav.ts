// Navigation registry for the signed-in app. An item is shown only when the session's role grants its permission;
// the API enforces the same permissions, so hiding is a convenience and never the protection.

export type NavIcon = "dashboard" | "sites" | "edges" | "cameras" | "events" | "users";

export interface NavItem {
  href: string;
  label: string;
  permission: string;
  icon: NavIcon;
}

export const NAV_ITEMS: readonly NavItem[] = [
  { href: "/dashboard", label: "Dashboard", permission: "site.read", icon: "dashboard" },
  { href: "/sites", label: "Sites", permission: "site.read", icon: "sites" },
  { href: "/edges", label: "Edge devices", permission: "edge.read", icon: "edges" },
  { href: "/cameras", label: "Cameras", permission: "camera.read", icon: "cameras" },
  { href: "/events", label: "Events", permission: "event.read", icon: "events" },
  { href: "/users", label: "Team", permission: "user.read", icon: "users" },
];

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
