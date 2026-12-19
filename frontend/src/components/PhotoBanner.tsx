import type { ReactNode } from "react";

export const PHOTO_SHADE = 0.78;

export const SCENES = ["login", "dashboard", "waiting", "library", "empty"] as const;
export type SceneName = (typeof SCENES)[number];

export function PhotoLayer({ name }: { name: SceneName }) {
  return (
    <>
      <img src={`/scenes/${name}.webp`} alt="" aria-hidden="true" loading="lazy" decoding="async" data-testid="photo-layer" data-scene={name} className="photo-banner-img absolute inset-0 -z-10 h-full w-full object-cover" />
      <span aria-hidden="true" className="photo-shade absolute inset-0 -z-10" />
    </>
  );
}

interface PhotoBannerProps {
  name: SceneName;
  children: ReactNode;
  className?: string;
  as?: "div" | "section" | "header";
  label?: string;
}

export function PhotoBanner({ name, children, className = "", as: Tag = "div", label }: PhotoBannerProps) {
  return (
    <Tag data-testid="photo-banner" {...(label ? { "aria-label": label } : {})} className={`relative isolate overflow-hidden rounded-(--radius-panel) ${className}`}>
      <PhotoLayer name={name} />
      {children}
    </Tag>
  );
}
