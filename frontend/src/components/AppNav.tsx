import { NavLink } from "react-router";

import { useAuth } from "../state/auth";

const link =
  "inline-flex min-h-11 items-center rounded-(--radius-control) px-3 text-sm font-medium text-muted transition-colors hover:bg-raised hover:text-text";

export function AppNav() {
  const admin = useAuth((s) => s.user?.role === "admin");
  const items = [
    { to: "/", label: "Home", end: true },
    { to: "/library", label: "Library", end: false },
    { to: "/liked", label: "Liked", end: false },
    ...(admin ? [{ to: "/admin", label: "Admin", end: false }] : []),
  ];
  return (
    <nav aria-label="Main" className="order-last flex w-full flex-wrap gap-1 sm:order-none sm:w-auto">
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) => `${link} ${isActive ? "bg-raised text-text" : ""}`}
        >
          {item.label}
        </NavLink>
      ))}
    </nav>
  );
}
