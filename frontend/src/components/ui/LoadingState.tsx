import { LoaderCircle } from "lucide-react";

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex min-h-52 flex-col items-center justify-center gap-3 text-sm text-[var(--tm-muted)]">
      <LoaderCircle
        className="h-5 w-5 animate-spin text-[var(--tm-primary)]"
        aria-hidden="true"
      />
      {label}
    </div>
  );
}
