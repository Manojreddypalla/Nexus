import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, X } from "lucide-react";

export interface NexusSelectOption {
  value: string;
  label: string;
}

interface NexusSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: NexusSelectOption[];
  label?: string;
  className?: string;
}

export const NexusSelect: React.FC<NexusSelectProps> = ({
  value,
  onChange,
  options,
  label = "Select Option",
  className = "",
}) => {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const current = options.find((o) => o.value === value) || options[0];

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        // Only close desktop popover on outside click; mobile uses backdrop click
        if (window.innerWidth >= 768) {
          setOpen(false);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onClickOutside);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onClickOutside);
    };
  }, [open]);

  return (
    <div ref={containerRef} className={`relative inline-block ${className}`}>
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex min-h-[38px] items-center justify-between gap-2 rounded-xl border border-white/10 bg-[#14141c] px-3 py-1.5 text-xs font-medium text-zinc-200 transition hover:border-white/20 hover:bg-[#191924]"
      >
        <span className="truncate">{current?.label ?? value}</span>
        <ChevronDown className={`h-3.5 w-3.5 shrink-0 text-zinc-400 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <>
          {/* Desktop / Tablet rounded popover */}
          <div className="hidden md:block absolute right-0 z-50 mt-1.5 min-w-[190px] overflow-hidden rounded-2xl border border-white/10 bg-[#14141c]/95 p-1.5 shadow-2xl shadow-black/70 backdrop-blur-xl">
            <div className="max-h-72 overflow-y-auto space-y-0.5">
              {options.map((opt) => {
                const selected = opt.value === value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => {
                      onChange(opt.value);
                      setOpen(false);
                    }}
                    className={`flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs font-medium transition ${
                      selected
                        ? "bg-indigo-500/20 text-indigo-300"
                        : "text-zinc-300 hover:bg-white/[0.06] hover:text-white"
                    }`}
                  >
                    <span className="truncate">{opt.label}</span>
                    {selected && <Check className="h-3.5 w-3.5 shrink-0 text-indigo-400" />}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Mobile rounded bottom sheet */}
          <div
            className="md:hidden fixed inset-0 z-50 flex items-end bg-black/70 backdrop-blur-sm"
            onClick={() => setOpen(false)}
          >
            <div
              onClick={(e) => e.stopPropagation()}
              className="w-full rounded-t-3xl border-t border-white/10 bg-[#12121a]/95 px-4 pt-3 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-2xl backdrop-blur-2xl"
            >
              <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-zinc-700" />
              <div className="mb-3 flex items-center justify-between px-1">
                <span className="text-sm font-semibold text-white">{label}</span>
                <button
                  type="button"
                  aria-label={`Close ${label}`}
                  onClick={() => setOpen(false)}
                  className="rounded-full bg-white/[0.06] p-1.5 text-zinc-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="max-h-[60vh] overflow-y-auto space-y-1.5">
                {options.map((opt) => {
                  const selected = opt.value === value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        onChange(opt.value);
                        setOpen(false);
                      }}
                      className={`flex min-h-[48px] w-full items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-left text-sm font-medium transition ${
                        selected
                          ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-200"
                          : "border-white/[0.06] bg-white/[0.03] text-zinc-200 active:scale-[0.99]"
                      }`}
                    >
                      <span>{opt.label}</span>
                      {selected && (
                        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-500 text-white">
                          <Check className="h-3.5 w-3.5" />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
