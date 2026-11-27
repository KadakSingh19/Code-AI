import type { ReactNode } from "react";

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex min-h-52 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--tm-border)] p-8 text-center">
      <h2 className="text-sm font-semibold text-[var(--tm-foreground)]">
        {title}
      </h2>
      {description && (
        <p className="mt-2 max-w-md text-sm text-[var(--tm-muted)]">
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
