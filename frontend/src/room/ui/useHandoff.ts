import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router";

import { fetchTrack } from "../../api/endpoints";
import { showToast } from "../../motion/toast";
import { RoomError } from "../client";
import { useRoom } from "../store";
import { useRoomActions } from "../useRoomClient";

const ADD_TEXT: Record<string, string> = {
  ALREADY_QUEUED: "That track is already in the queue.",
  ROOM_FROZEN: "The host is away, so queue changes are paused.",
  FORBIDDEN: "Only the host and Co-DJs can add tracks.",
  NOT_CONNECTED: "You're offline. Try again when you're back.",
};

const CHALLENGE_TEXT: Record<string, string> = {
  SOUNDCLASH_DISABLED: "Soundclash is turned off in this lounge.",
  ALREADY_QUEUED: "That track is already in the battle.",
  ROOM_FROZEN: "The host is away, so this is paused.",
  NOT_CONNECTED: "You're offline. Try again when you're back.",
};

function words(error: unknown, table: Record<string, string>): string {
  if (!(error instanceof RoomError)) return "That didn't work. Try again.";
  return table[error.code] ?? error.message;
}

export function useHandoff(canManage: boolean): void {
  const [params, setParams] = useSearchParams();
  const actions = useRoomActions();
  const loaded = useRoom((s) => s.loaded);
  const live = useRoom((s) => s.connection === "live");
  const done = useRef<string | null>(null);
  const add = params.get("add");
  const challenge = params.get("challenge");

  useEffect(() => {
    const wanted = add ?? challenge;
    if (!wanted || !actions || !loaded || !live) return;
    const kind = add ? "add" : "challenge";
    const marker = `${kind}:${wanted}`;
    if (done.current === marker) return;
    done.current = marker;
    const clear = () => {
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          next.delete("add");
          next.delete("challenge");
          return next;
        },
        { replace: true },
      );
    };
    void (async () => {
      let title = "that track";
      try {
        title = (await fetchTrack(wanted)).title;
      } catch {
        showToast("That track no longer exists.", "problem");
        clear();
        return;
      }
      try {
        if (kind === "add") {
          if (!canManage) {
            showToast("Only the host and Co-DJs can add tracks. Challenge with it instead.", "problem");
          } else {
            await actions.add(wanted);
            showToast(`Added ${title} to the queue`, "success");
          }
        } else {
          await actions.clashSubmit(wanted);
          showToast(`Challenged with ${title}`, "success");
        }
      } catch (error) {
        showToast(words(error, kind === "add" ? ADD_TEXT : CHALLENGE_TEXT), "problem");
      }
      clear();
    })();
  }, [add, challenge, actions, loaded, live, canManage, setParams]);
}
