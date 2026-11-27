import type { HTMLAttributes, ReactNode } from "react";

export function Card({
  children,
  className = "",
  ...props
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div
      {...props}
      className={`rounded-xl border border-[var(--tm-border)] bg-[var(--tm-surface)] ${className}`}
    >
      {children}
    </div>
  );
}
