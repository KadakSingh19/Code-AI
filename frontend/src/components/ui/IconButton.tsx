import type { ButtonHTMLAttributes, ReactNode } from "react";

export function IconButton({
  label,
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  children: ReactNode;
}) {
  return (
    <button
      {...props}
      aria-label={label}
      title={label}
      className={`grid h-9 w-9 place-items-center rounded-lg text-[var(--tm-muted)] transition-colors duration-150 hover:bg-[var(--tm-elevated)] hover:text-[var(--tm-foreground)] ${className}`}
    >
      {children}
    </button>
  );
}
