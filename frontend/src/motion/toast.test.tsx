import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { showToast, useToasts } from "./toast";
import { TOAST_MS, ToastHost } from "./ToastHost";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("toast store", () => {
  it("keeps only the four newest", () => {
    for (let i = 1; i <= 6; i++) showToast(`m${i}`);
    expect(useToasts.getState().toasts.map((t) => t.text)).toEqual(["m3", "m4", "m5", "m6"]);
  });

  it("dismisses one by id or the newest", () => {
    const first = showToast("a");
    showToast("b");
    useToasts.getState().dismiss(first);
    expect(useToasts.getState().toasts.map((t) => t.text)).toEqual(["b"]);
    useToasts.getState().dismissNewest();
    expect(useToasts.getState().toasts).toEqual([]);
  });
});

describe("ToastHost", () => {
  it("has a polite live region that exists before any message arrives", () => {
    const { container } = render(<ToastHost />);
    expect(container.querySelector("[aria-live='polite']")).not.toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows a message and removes it after four seconds", () => {
    render(<ToastHost />);
    act(() => void showToast("Link copied", "success"));
    expect(screen.getByText("Link copied")).toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(TOAST_MS - 100));
    expect(screen.getByText("Link copied")).toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(200));
    expect(screen.queryByText("Link copied")).toBeNull();
  });

  it("waits while the pointer is over a message and restarts the clock when it leaves", () => {
    render(<ToastHost />);
    act(() => void showToast("Saved"));
    const toast = screen.getByText("Saved").closest("div") as HTMLElement;
    fireEvent.mouseEnter(toast);
    act(() => void vi.advanceTimersByTime(TOAST_MS * 3));
    expect(screen.getByText("Saved")).toBeInTheDocument();
    fireEvent.mouseLeave(toast);
    act(() => void vi.advanceTimersByTime(TOAST_MS + 50));
    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("closes the newest message with Escape", async () => {
    vi.useRealTimers();
    render(<ToastHost />);
    act(() => void showToast("one"));
    act(() => void showToast("two"));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByText("two")).toBeNull();
    expect(screen.getByText("one")).toBeInTheDocument();
  });

  it("marks a problem with a coral border and a success with a drawn check", () => {
    render(<ToastHost />);
    act(() => void showToast("Nope", "problem"));
    act(() => void showToast("Yes", "success"));
    expect(screen.getByText("Nope").closest("div")).toHaveClass("border-coral");
    expect(screen.getByText("Yes").closest("div")?.querySelector(".toast-check")).not.toBeNull();
  });
});
