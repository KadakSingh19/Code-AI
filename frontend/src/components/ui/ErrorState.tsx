import { AlertCircle } from "lucide-react";
import { Button } from "./Button";

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex min-h-52 flex-col items-center justify-center rounded-xl border border-red-500/20 bg-red-500/5 p-8 text-center">
      <AlertCircle className="h-5 w-5 text-[var(--tm-error)]" />
      <p className="mt-3 max-w-md text-sm text-[var(--tm-muted)]">{message}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry} className="mt-4">
          Try again
        </Button>
      )}
    </div>
  );
}
