import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

export function Button({
  variant = "primary",
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  children: ReactNode;
}) {
  const styles = {
    primary:
      "bg-[var(--tm-primary)] text-white hover:bg-[var(--tm-primary-hover)]",
    secondary:
      "border border-[var(--tm-border)] bg-[var(--tm-surface)] text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]",
    ghost:
      "text-[var(--tm-muted)] hover:bg-[var(--tm-elevated)] hover:text-[var(--tm-foreground)]",
    danger: "bg-[var(--tm-error)] text-white hover:opacity-90",
  }[variant];
  return (
    <button
      {...props}
      className={`inline-flex min-h-10 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-4 text-sm font-medium leading-none transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50 [&>svg]:shrink-0 ${styles} ${className}`}
    >
      {children}
    </button>
  );
}
