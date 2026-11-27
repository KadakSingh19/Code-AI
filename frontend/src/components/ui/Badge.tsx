import type { ReactNode } from "react";

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "success" | "warning" | "error";
}) {
  const styles = {
    neutral: "bg-[var(--tm-elevated)] text-[var(--tm-muted)]",
    success: "bg-green-500/10 text-[var(--tm-success)]",
    warning: "bg-amber-500/10 text-[var(--tm-warning)]",
    error: "bg-red-500/10 text-[var(--tm-error)]",
  }[tone];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${styles}`}
    >
      {children}
    </span>
  );
}
