import { useEffect, useRef, useState } from "react";

import { fetchChatHistory } from "../../api/endpoints";
import { buttonPrimary, buttonSecondary } from "../../components/Field";
import { useNewKeys } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import { useAuth } from "../../state/auth";
import type { ChatMessage } from "../protocol";
import { useRoom } from "../store";
import { useNow } from "../useNow";
import { useRoomActions } from "../useRoomClient";
import { describeError } from "./errors";
import { moodBadge, REACTIONS } from "./mood";
import { ReactionFloat } from "./ReactionFloat";
import { Panel } from "../../motion/Panel";

const MAX_CHARS = 500;
const TYPING_EVERY_MS = 2500;
const PAGE = 50;

function typingLine(names: string[]): string {
  if (names.length === 0) return "";
  if (names.length === 1) return `${names[0]} is typing…`;
  if (names.length === 2) return `${names[0]} and ${names[1]} are typing…`;
  return "Several people are typing…";
}

function Message({
  message,
  onReact,
  disabled,
  entrance,
}: {
  message: ChatMessage;
  onReact: (emoji: string) => void;
  disabled: boolean;
  entrance: "" | "msg-in-left" | "msg-in-right";
}) {
  const badge = moodBadge(message.sentimentBucket);
  const reactions = Object.entries(message.reactions);
  return (
    <li className={`space-y-1 ${entrance}`} data-testid={`msg-${message.messageId}`}>
      <p className="flex flex-wrap items-baseline gap-2 text-sm">
        <span className="font-medium">{message.displayName ?? "Someone"}</span>
        {badge && (
          <span className={`text-xs ${badge.tone} ${entrance ? "pop-in" : ""}`} style={entrance ? { animationDelay: "0.2s" } : undefined}>
            <span aria-hidden="true">{badge.shape} </span>
            {badge.label}
          </span>
        )}
      </p>
      <p className="break-words">{message.body}</p>
      <div className="flex flex-wrap items-center gap-1.5">
        {reactions.map(([emoji, count]) => (
          <button
            key={emoji}
            type="button"
            disabled={disabled}
            onClick={() => onReact(emoji)}
            aria-label={`${emoji} ${count}. Press to toggle your reaction.`}
            className="min-h-8 rounded-full border border-control px-2 text-xs hover:bg-raised disabled:opacity-60"
          >
            {emoji} {count}
          </button>
        ))}
        <details className="relative">
          <summary className="min-h-8 cursor-pointer list-none rounded-full border border-control px-2 text-xs leading-8 text-muted hover:bg-raised">
            React
          </summary>
          <div role="group" aria-label="Pick a reaction" className="absolute z-10 mt-1 flex gap-1 rounded-(--radius-control) border border-control bg-surface p-1">
            {REACTIONS.map((emoji) => (
              <button
                key={emoji}
                type="button"
                disabled={disabled}
                aria-label={`React with ${emoji}`}
                onClick={() => onReact(emoji)}
                className="min-h-9 min-w-9 rounded hover:bg-raised"
              >
                {emoji}
              </button>
            ))}
          </div>
        </details>
      </div>
    </li>
  );
}

export function ChatPanel({ loungeId }: { loungeId: string }) {
  const me = useAuth((s) => s.user?.id);
  const live = useRoom((s) => s.chat);
  const typing = useRoom((s) => s.typing);
  const connection = useRoom((s) => s.connection);
  const muted = useRoom((s) => s.participants.find((p) => p.userId === me)?.muted ?? false);
  const actions = useRoomActions();
  const now = useNow(1000);
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [older, setOlder] = useState<ChatMessage[]>([]);
  const [more, setMore] = useState<boolean | null>(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const lastTyping = useRef(0);
  const list = useRef<HTMLDivElement>(null);
  const level = useMotionLevel();

  const messages = [...older, ...live].filter((m) => m.type === "chat");
  const loaded = useRoom((s) => s.loaded);
  const fresh = useNewKeys(messages.map((m) => m.messageId), 1100, loaded);
  const offline = connection !== "live" || !actions;
  const names = Object.entries(typing)
    .filter(([id, t]) => id !== me && t.until > now)
    .map(([, t]) => t.name);
  const hasMore = more ?? live.length >= PAGE;

  useEffect(() => {
    const el = list.current;
    if (!el) return;
    if (level === "full" && typeof el.scrollTo === "function") el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    else el.scrollTop = el.scrollHeight;
  }, [live.length, level]);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const body = text.trim();
    if (!body || !actions) return;
    setProblem(null);
    try {
      await actions.chat(body);
      setText("");
      lastTyping.current = 0;
    } catch (error) {
      setProblem(describeError(error, "That didn't send. Try again."));
    }
  }

  function onType(value: string) {
    setText(value);
    if (!actions) return;
    const t = Date.now();
    if (value && t - lastTyping.current > TYPING_EVERY_MS) {
      lastTyping.current = t;
      void actions.typing(true);
    } else if (!value && lastTyping.current) {
      lastTyping.current = 0;
      void actions.typing(false);
    }
  }

  async function react(messageId: string, emoji: string) {
    if (!actions) return;
    setProblem(null);
    try {
      await actions.react(messageId, emoji);
    } catch (error) {
      setProblem(describeError(error, "That reaction didn't go through."));
    }
  }

  async function loadOlder() {
    const oldest = messages[0] ?? null;
    if (!oldest) return;
    setLoadingOlder(true);
    try {
      const page = await fetchChatHistory(loungeId, oldest.messageId, PAGE);
      const items: ChatMessage[] = page.items
        .slice()
        .reverse()
        .map((m) => ({ ...m, sentimentBucket: m.sentimentBucket as ChatMessage["sentimentBucket"], type: m.type as ChatMessage["type"], reactions: {} }));
      setOlder((before) => [...items, ...before]);
      setMore(page.hasMore);
    } catch {
      setProblem("Couldn't load earlier messages.");
    } finally {
      setLoadingOlder(false);
    }
  }

  return (
    <Panel labelledBy="chat-heading" className="relative space-y-3" delay={0.18}>
      <ReactionFloat messages={live} />
      <h2 id="chat-heading" className="text-sm font-medium text-muted">Chat</h2>
      <div ref={list} className="max-h-72 overflow-y-auto pr-1" tabIndex={0} aria-label="Chat messages">
        {hasMore && messages.length > 0 && (
          <button type="button" className={`${buttonSecondary} mb-2 w-full`} onClick={() => void loadOlder()} disabled={loadingOlder}>
            {loadingOlder ? "Loading..." : "Show earlier messages"}
          </button>
        )}
        {messages.length === 0 ? (
          <p className="text-sm text-muted">No messages yet. Say hello. The room&apos;s mood shapes what the DJ plays.</p>
        ) : (
          <ul role="log" aria-live="polite" aria-relevant="additions" className="space-y-3">
            {messages.map((m) => (
              <Message
                key={m.messageId}
                message={m}
                onReact={(emoji) => void react(m.messageId, emoji)}
                disabled={offline || muted}
                entrance={level === "full" && fresh.has(m.messageId) ? (m.userId === me ? "msg-in-right" : "msg-in-left") : ""}
              />
            ))}
          </ul>
        )}
      </div>
      <p aria-live="polite" className="min-h-5 text-xs text-muted">
        {typingLine(names)}
        {names.length > 0 && level === "full" && (
          <span aria-hidden="true" className="dots ml-1">
            <i />
            <i />
            <i />
          </span>
        )}
      </p>
      {muted && <p role="status" className="text-sm text-amber">The host has muted you. You can still listen and vote on the queue.</p>}
      <form onSubmit={(e) => void send(e)} className="flex gap-2">
        <label className="grow">
          <span className="sr-only">Message</span>
          <input
            value={text}
            onChange={(e) => onType(e.target.value)}
            maxLength={MAX_CHARS}
            disabled={offline || muted}
            placeholder={muted ? "You are muted" : "Message the room"}
            className="min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3 placeholder:text-faint"
          />
        </label>
        <button type="submit" className={buttonPrimary} disabled={offline || muted || !text.trim()}>
          Send
        </button>
      </form>
      {text.length > 400 && <p className="text-xs text-muted">{text.length}/{MAX_CHARS}</p>}
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
    </Panel>
  );
}
