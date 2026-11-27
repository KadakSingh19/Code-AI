import { FormEvent, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowDown, ArrowUp, Network, Search } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import type { Citation } from "../api/schemas";
import { useAskRepository } from "../queries/backendQueries";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { CodeBlock } from "../components/ui/CodeBlock";
import { IconButton } from "../components/ui/IconButton";
import { PageHeader } from "../components/ui/PageHeader";

type Message = {
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
};

export function QueryPage() {
  const { id = "" } = useParams();
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const conversation = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const ask = useAskRepository();

  useEffect(() => {
    const element = conversation.current;
    if (element && nearBottom.current)
      element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
  }, [messages, ask.isPending]);
  function handleScroll() {
    const element = conversation.current;
    if (!element) return;
    const distance =
      element.scrollHeight - element.scrollTop - element.clientHeight;
    const isNearBottom = distance < 80;
    nearBottom.current = isNearBottom;
    setShowScrollButton(
      !isNearBottom && element.scrollHeight > element.clientHeight,
    );
  }
  function scrollToLatest() {
    const element = conversation.current;
    if (!element) return;
    nearBottom.current = true;
    setShowScrollButton(false);
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    const query = input.trim();
    if (!query || ask.isPending) return;
    setInput("");
    nearBottom.current = true;
    setMessages((items) => [...items, { role: "user", text: query }]);
    try {
      const result = await ask.mutateAsync({ repository_id: id, query });
      setMessages((items) => [
        ...items,
        {
          role: "assistant",
          text: result.answer,
          citations: result.citations || result.used_chunks,
        },
      ]);
    } catch (cause) {
      setMessages((items) => [
        ...items,
        {
          role: "assistant",
          text: cause instanceof Error ? cause.message : "The query failed.",
        },
      ]);
    }
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-3.5rem)] max-w-5xl flex-col px-5 py-8 md:h-[calc(100dvh-3.5rem)] md:min-h-0 md:px-8">
      <PageHeader
        eyebrow="Repository chat"
        title="Ask your codebase"
        description="Answers are grounded in indexed source and linked to repository evidence."
        actions={
          <Link to={`/graph/${encodeURIComponent(id)}`}>
            <Button variant="secondary">
              <Network className="h-4 w-4" />
              View graph
            </Button>
          </Link>
        }
      />
      <Card className="relative mt-6 flex min-h-0 flex-1 flex-col overflow-hidden">
        <div
          ref={conversation}
          onScroll={handleScroll}
          className="min-h-0 flex-1 space-y-7 overflow-y-auto p-5 md:p-8"
        >
          {messages.length === 0 && !ask.isPending && (
            <Starter onSelect={setInput} />
          )}
          {messages.map((message, index) => (
            <MessageBubble key={index} message={message} />
          ))}
          {ask.isPending && (
            <div className="mx-auto flex max-w-3xl items-center gap-3 text-sm text-[var(--tm-muted)]">
              <span className="h-2 w-2 animate-pulse rounded-full bg-[var(--tm-primary)]" />
              Searching repository evidence…
            </div>
          )}
        </div>
        {showScrollButton && (
          <IconButton
            label="Scroll to latest message"
            onClick={scrollToLatest}
            className="absolute bottom-24 left-1/2 -translate-x-1/2 border border-[var(--tm-border)] bg-[var(--tm-surface)] text-[var(--tm-primary)] shadow-lg"
          >
            <ArrowDown className="h-4 w-4" />
          </IconButton>
        )}
        <form
          onSubmit={submit}
          className="mx-4 mb-4 flex items-end gap-2 rounded-xl border border-[var(--tm-border)] bg-[var(--tm-elevated)] p-2 md:mx-auto md:w-[calc(100%-4rem)] md:max-w-3xl"
        >
          <textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void submit(event);
              }
            }}
            rows={1}
            placeholder="Ask anything about this codebase…"
            className="min-h-9 flex-1 resize-y bg-transparent p-2 text-sm text-[var(--tm-foreground)] outline-none placeholder:text-[var(--tm-muted)]"
          />
          <button
            aria-label="Send question"
            disabled={!input.trim() || ask.isPending}
            className="grid h-9 w-9 place-items-center rounded-lg bg-[var(--tm-primary)] text-white transition hover:bg-[var(--tm-primary-hover)] disabled:opacity-40"
          >
            <ArrowUp className="h-4 w-4" />
          </button>
        </form>
      </Card>
    </div>
  );
}

function Starter({ onSelect }: { onSelect: (value: string) => void }) {
  const suggestions = [
    "How is the application structured?",
    "Where is authentication handled?",
    "What happens when a request comes in?",
  ];
  return (
    <div className="mx-auto mt-14 max-w-lg text-center">
      <div className="mx-auto grid h-10 w-10 place-items-center rounded-xl bg-blue-500/10 text-[var(--tm-primary)]">
        <Search className="h-5 w-5" />
      </div>
      <h2 className="mt-4 text-lg font-semibold">Start with a question</h2>
      <p className="mt-2 text-sm text-[var(--tm-muted)]">
        Ask about architecture, behavior, or a specific part of the code.
      </p>
      <div className="mt-6 grid gap-2">
        {suggestions.map((question) => (
          <button
            key={question}
            onClick={() => onSelect(question)}
            className="rounded-lg border border-[var(--tm-border)] px-3 py-2.5 text-left text-sm text-[var(--tm-muted)] transition hover:border-[var(--tm-primary)] hover:text-[var(--tm-foreground)]"
          >
            {question}
            <span className="float-right text-[var(--tm-primary)]">↗</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function MessageBubble({ message }: { message: Message }) {
  return (
    <article className="mx-auto flex max-w-3xl gap-3">
      <span
        className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg text-xs ${message.role === "user" ? "bg-[var(--tm-elevated)] text-[var(--tm-muted)]" : "bg-blue-500/10 text-[var(--tm-primary)]"}`}
      >
        {message.role === "user" ? "Y" : "T"}
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold text-[var(--tm-muted)]">
          {message.role === "user" ? "You" : "TraceMind"}
        </p>
        {message.role === "user" ? (
          <p className="mt-1 whitespace-pre-wrap text-sm leading-7 text-[var(--tm-foreground)]">
            {message.text}
          </p>
        ) : (
          <div className="markdown-answer mt-2 text-sm leading-7 text-[var(--tm-foreground)]">
            <Markdown
              remarkPlugins={[remarkGfm]}
              components={{
                code({ className, children, ...props }) {
                  const match = /language-(\w+)/.exec(className || "");
                  const value = String(children).replace(/\n$/, "");
                  return match ? (
                    <CodeBlock code={value} language={match[1]} />
                  ) : (
                    <code className={className} {...props}>
                      {children}
                    </code>
                  );
                },
              }}
            >
              {message.text}
            </Markdown>
          </div>
        )}
        {message.citations && message.citations.length > 0 && (
          <details className="mt-4 border-t border-[var(--tm-border)] pt-3">
            <summary className="cursor-pointer text-xs font-medium text-[var(--tm-primary)]">
              Sources ({message.citations.length})
            </summary>
            <div className="mt-2 space-y-1">
              {message.citations.slice(0, 8).map((citation, index) => (
                <p
                  key={citation.node_id || citation.file_path || index}
                  className="text-xs text-[var(--tm-muted)]"
                >
                  {citation.file_path || citation.path || "Source file"}
                  {citation.start_line ? `:${citation.start_line}` : ""}
                </p>
              ))}
            </div>
          </details>
        )}
      </div>
    </article>
  );
}
