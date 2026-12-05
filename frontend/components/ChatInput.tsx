"use client";

import { useRef, useEffect } from "react";

interface ChatInputProps {
  text: string;
  email: string;
  customerId: string;
  orderId: string;
  onTextChange: (value: string) => void;
  onEmailChange: (value: string) => void;
  onCustomerIdChange: (value: string) => void;
  onOrderIdChange: (value: string) => void;
  onSubmit: (
    text: string,
    email: string,
    customerId: string,
    orderId: string
  ) => void;
  isLoading: boolean;
}

export default function ChatInput({
  text,
  email,
  customerId,
  orderId,
  onTextChange,
  onEmailChange,
  onCustomerIdChange,
  onOrderIdChange,
  onSubmit,
  isLoading,
}: ChatInputProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (el) {
      el.style.height = "auto";
      el.style.height = Math.min(el.scrollHeight, 200) + "px";
    }
  }, [text]);

  const handleSubmit = () => {
    if (!text.trim() || isLoading) return;
    onSubmit(text.trim(), email.trim(), customerId.trim(), orderId.trim());
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div className="fade-in-up w-full max-w-2xl mx-auto">
      <div className="glass-card p-6 md:p-8 space-y-5">
        {/* Textarea */}
        <div className="relative">
          <label htmlFor="care-message-input" className="sr-only">
            Describe your customer support request
          </label>
          <textarea
            id="care-message-input"
            ref={textareaRef}
            value={text}
            onChange={(e) => onTextChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe your issue or ask about an order (e.g., What is the status of ORD-1008?)…"
            disabled={isLoading}
            rows={3}
            className="w-full bg-white/[0.03] border border-white/[0.08] rounded-2xl px-5 py-4 
                       text-[var(--color-text-primary)] text-base leading-relaxed
                       placeholder:text-[var(--color-text-muted)] 
                       focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-accent)]
                       focus:border-[var(--color-accent)]/40 focus:bg-white/[0.05]
                       transition-all duration-300 resize-none
                       disabled:opacity-50 disabled:cursor-not-allowed
                       input-focus-glow"
          />
          {/* Character hint */}
          <div className="absolute bottom-3 right-4 text-xs text-[var(--color-text-muted)] opacity-60">
            {text.length > 0 && `${text.length} chars`}
          </div>
        </div>

        {/* Email + Customer ID + Order ID Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
          {/* Email Input */}
          <div>
            <label
              htmlFor="care-email-input"
              className="block text-xs text-[var(--color-text-muted)] mb-1.5 ml-1"
            >
              Registered email (recommended)
            </label>
            <input
              id="care-email-input"
              type="email"
              value={email}
              onChange={(e) => onEmailChange(e.target.value)}
              placeholder="henry.marsh@email.com"
              disabled={isLoading}
              className="w-full bg-white/[0.03] border border-white/[0.08] rounded-xl px-4 py-3
                         text-sm text-[var(--color-text-primary)]
                         placeholder:text-[var(--color-text-muted)]
                         focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-accent)]
                         focus:border-[var(--color-accent)]/40 focus:bg-white/[0.05]
                         transition-all duration-300
                         disabled:opacity-50 disabled:cursor-not-allowed
                         input-focus-glow"
            />
          </div>

          {/* Optional Customer ID Input */}
          <div>
            <label
              htmlFor="care-customer-id-input"
              className="block text-xs text-[var(--color-text-muted)] mb-1.5 ml-1"
            >
              Customer ID (optional)
            </label>
            <input
              id="care-customer-id-input"
              type="text"
              value={customerId}
              onChange={(e) => onCustomerIdChange(e.target.value)}
              placeholder="C001"
              disabled={isLoading}
              className="w-full bg-white/[0.03] border border-white/[0.08] rounded-xl px-4 py-3
                         text-sm text-[var(--color-text-primary)] uppercase
                         placeholder:normal-case placeholder:text-[var(--color-text-muted)]
                         focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-accent)]
                         focus:border-[var(--color-accent)]/40 focus:bg-white/[0.05]
                         transition-all duration-300
                         disabled:opacity-50 disabled:cursor-not-allowed
                         input-focus-glow"
            />
          </div>

          {/* Optional Order ID Input */}
          <div>
            <label
              htmlFor="care-order-id-input"
              className="block text-xs text-[var(--color-text-muted)] mb-1.5 ml-1"
            >
              Order ID (optional)
            </label>
            <input
              id="care-order-id-input"
              type="text"
              value={orderId}
              onChange={(e) => onOrderIdChange(e.target.value)}
              placeholder="ORD-1008"
              disabled={isLoading}
              className="w-full bg-white/[0.03] border border-white/[0.08] rounded-xl px-4 py-3
                         text-sm text-[var(--color-text-primary)] uppercase
                         placeholder:normal-case placeholder:text-[var(--color-text-muted)]
                         focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-accent)]
                         focus:border-[var(--color-accent)]/40 focus:bg-white/[0.05]
                         transition-all duration-300
                         disabled:opacity-50 disabled:cursor-not-allowed
                         input-focus-glow"
            />
          </div>
        </div>

        {/* Action & Hint Row */}
        <div className="flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-3 pt-1">
          <p className="text-xs text-[var(--color-text-muted)] text-center sm:text-left opacity-80">
            Press{" "}
            <kbd className="px-1.5 py-0.5 rounded bg-white/[0.06] text-[var(--color-text-secondary)] text-[10px] font-mono">
              Enter
            </kbd>{" "}
            to send ·{" "}
            <kbd className="px-1.5 py-0.5 rounded bg-white/[0.06] text-[var(--color-text-secondary)] text-[10px] font-mono">
              Shift+Enter
            </kbd>{" "}
            for new line
          </p>

          <button
            id="care-resolve-button"
            type="button"
            onClick={handleSubmit}
            disabled={!text.trim() || isLoading}
            className="group relative w-full sm:w-auto px-7 py-3 rounded-xl font-medium text-sm
                       bg-[var(--color-accent)] text-white
                       focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white
                       hover:brightness-110 hover:scale-[1.03]
                       active:scale-[0.97] active:brightness-95
                       disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:brightness-100 disabled:hover:scale-100
                       transition-all duration-200 ease-out
                       shadow-lg shadow-[var(--color-accent)]/20
                       hover:shadow-xl hover:shadow-[var(--color-accent)]/40
                       whitespace-nowrap"
          >
            <span className="relative z-10 flex items-center justify-center gap-2">
              {isLoading ? (
                <>
                  <span className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  Processing…
                </>
              ) : (
                <>
                  Resolve this
                  <svg
                    width="16"
                    height="16"
                    viewBox="0 0 16 16"
                    fill="none"
                    aria-hidden="true"
                    className="transition-transform duration-200 group-hover:translate-x-0.5"
                  >
                    <path
                      d="M3 8h10M9 4l4 4-4 4"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </>
              )}
            </span>
          </button>
        </div>
      </div>
    </div>
  );
}
