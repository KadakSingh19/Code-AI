import { ChevronDown } from "lucide-react";
import { useState, type ReactNode } from "react";

export function Dropdown({
  label,
  children,
}: {
  label: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button
        onClick={() => setOpen((value) => !value)}
        className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-[var(--tm-border)] bg-[var(--tm-surface)] px-3 text-sm text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]"
      >
        {label}
        <ChevronDown className="h-3.5 w-3.5 text-[var(--tm-muted)]" />
      </button>
      {open && (
        <div
          className="absolute right-0 top-full z-30 mt-2 min-w-40 rounded-lg border border-[var(--tm-border)] bg-[var(--tm-surface)] p-1 shadow-xl"
          onMouseLeave={() => setOpen(false)}
        >
          {children}
        </div>
      )}
    </div>
  );
}
