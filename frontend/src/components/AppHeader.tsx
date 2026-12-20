import { Link, useLocation } from "react-router";

import { BeatBar } from "../motion/BeatBar";
import { LogoMark } from "../motion/LogoMark";
import { AccountMenu } from "./AccountMenu";
import { BackButton } from "./BackButton";
import { AppNav } from "./AppNav";

export function AppHeader() {
  const quiet = useLocation().pathname.startsWith("/admin");
  return (
    <header className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 pt-4">
      <div className="flex items-center gap-1">
        <BackButton />
        <Link to="/" className="flex min-h-11 items-center gap-3 rounded-(--radius-control)">
          <LogoMark size={32} idle={!quiet} />
          <span className="font-display text-sm text-violet">AI DJ Studio</span>
        </Link>
      </div>
      <AppNav />
      <BeatBar />
      <AccountMenu />
    </header>
  );
}
