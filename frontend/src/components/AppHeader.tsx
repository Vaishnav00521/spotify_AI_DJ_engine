import { Link, useLocation } from "react-router";

import { BeatBar } from "../motion/BeatBar";
import { LogoMark } from "../motion/LogoMark";
import { AccountMenu } from "./AccountMenu";

export function AppHeader() {
  const quiet = useLocation().pathname.startsWith("/admin");
  return (
    <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 pt-4">
      <Link to="/" className="flex min-h-11 items-center gap-3 rounded-(--radius-control)">
        <LogoMark size={32} idle={!quiet} />
        <span className="font-display text-sm text-violet">AI DJ Studio</span>
      </Link>
      <BeatBar />
      <AccountMenu />
    </header>
  );
}
