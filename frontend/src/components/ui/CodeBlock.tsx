import { Copy, Check } from "lucide-react";
import { useState } from "react";

export function CodeBlock({
  code,
  language,
}: {
  code: string;
  language?: string;
}) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1400);
  }
  return (
    <div className="overflow-hidden rounded-lg border border-[var(--tm-border)] bg-[#0b0f14]">
      <div className="flex items-center justify-between border-b border-white/10 px-3 py-2 text-[11px] text-slate-400">
        <span>{language || "code"}</span>
        <button
          onClick={copy}
          className="inline-flex items-center gap-1 hover:text-white"
        >
          {copied ? (
            <Check className="h-3.5 w-3.5" />
          ) : (
            <Copy className="h-3.5 w-3.5" />
          )}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="max-h-[420px] overflow-auto p-4 text-xs leading-6 text-slate-200">
        <code>{code}</code>
      </pre>
    </div>
  );
}
