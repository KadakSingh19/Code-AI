import type { InputHTMLAttributes } from "react";

export function Input({
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`h-11 w-full rounded-lg border border-[var(--tm-border)] bg-[var(--tm-surface)] px-3 text-sm text-[var(--tm-foreground)] outline-none placeholder:text-[var(--tm-muted)] focus:border-[var(--tm-primary)] ${className}`}
    />
  );
}
