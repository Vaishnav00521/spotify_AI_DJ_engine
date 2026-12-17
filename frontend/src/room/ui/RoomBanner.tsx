import { m } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

import { useRoom } from "../store";
import { useNow } from "../useNow";
import { atLeast } from "../roles";
import type { LoungeRole } from "../../api/types";
import { buttonSecondary } from "../../components/Field";
import { useMotionLevel } from "../../motion/level";
import { Presence } from "../../motion/Presence";

const CLOSED_TEXT = {
  ended: "This lounge has ended.",
  forbidden: "You can't join this lounge any more.",
  full: "This room is full.",
  signed_out: "You were signed out. Sign in again to rejoin.",
  error: "This tab was replaced by a newer connection. Close it and use the other one.",
} as const;

export function RoomBanner({ myRole }: { myRole: LoungeRole }) {
  const connection = useRoom((s) => s.connection);
  const closed = useRoom((s) => s.closedReason);
  const host = useRoom((s) => s.host);
  const notice = useRoom((s) => s.notice);
  const now = useNow(1000);
  const offset = useRoom((s) => s.clockOffsetMs);
  const level = useMotionLevel();
  const before = useRef(connection);
  const [recovered, setRecovered] = useState(false);
  useEffect(() => {
    const was = before.current;
    before.current = connection;
    if (was !== "reconnecting" || connection !== "live" || level === "off") return;
    setRecovered(true);
    const timer = window.setTimeout(() => setRecovered(false), 1300);
    return () => window.clearTimeout(timer);
  }, [connection, level]);

  const banners: { key: string; tone: "amber" | "info"; text: string }[] = [];
  if (connection === "reconnecting" || connection === "connecting") {
    banners.push({
      key: "conn",
      tone: "amber",
      text: connection === "connecting" ? "Connecting to the room..." : "Reconnecting... controls are paused until you're back.",
    });
  }
  if (host.state === "host_disconnected" && host.graceEndsAt !== undefined) {
    const seconds = Math.max(0, Math.ceil((host.graceEndsAt - (now + offset)) / 1000));
    banners.push({ key: "host", tone: "amber", text: `The host disconnected. Queue changes pause; a Co-DJ takes over in ${seconds} s if they don't return.` });
  } else if (host.state === "frozen") {
    banners.push({ key: "host", tone: "amber", text: "Queue paused until the host returns. Music keeps playing." });
  }
  if (notice) {
    const text =
      notice.code === "NO_VALID_SEGUE"
        ? atLeast(myRole, "co_dj")
          ? "No track fits next. Pick one to keep the music going."
          : "No track fits next. Waiting for a Co-DJ or the host to pick."
        : notice.text;
    banners.push({ key: "notice", tone: "info", text });
  }

  return (
    <div className="space-y-2">
      {recovered && <div aria-hidden="true" data-testid="recover-flash" className="recover-flash" />}
      {closed && (
        <div role="alert" className={`flex flex-wrap items-center gap-3 rounded-(--radius-control) border border-coral p-3 text-coral ${level === "full" ? "drop-in edge-light" : ""}`}>
          <span className="text-text">{CLOSED_TEXT[closed]}</span>
          <Link to="/" className={`${buttonSecondary} inline-flex items-center`}>
            Back to the dashboard
          </Link>
        </div>
      )}
      <Presence>
        {banners.map((b) => {
          const classes = `rounded-(--radius-control) border p-3 text-sm ${b.tone === "amber" ? `border-amber text-amber ${level === "full" ? "edge-light" : ""}` : "border-control"}`;
          const trail = b.key === "conn" && level === "full" && (
            <span aria-hidden="true" className="dots ml-1">
              <i />
              <i />
              <i />
            </span>
          );
          return level === "full" ? (
            <m.div key={b.key} role="status" className={classes} initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -12 }} transition={{ duration: 0.28 }}>
              {b.text}
              {trail}
            </m.div>
          ) : (
            <div key={b.key} role="status" className={classes}>
              {b.text}
            </div>
          );
        })}
      </Presence>
    </div>
  );
}
