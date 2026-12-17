import type { HTMLAttributes } from "react";

export function Skeleton({ className = "", ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div aria-hidden={rest.role ? undefined : true} {...rest} className={`skeleton ${className}`} />;
}
