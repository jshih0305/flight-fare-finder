import { Link } from "react-router";
import { Send } from "lucide-react";

import { cn } from "@/lib/utils";

export function BrandMark({ light = false }: { light?: boolean }) {
  return (
    <Link
      to="/"
      className={cn("group flex items-center gap-2.5", light ? "text-white" : "text-primary-deep")}
    >
      <span
        className={cn(
          "grid size-9 place-items-center rounded-xl transition-transform group-hover:-translate-y-0.5 group-hover:rotate-6",
          light
            ? "bg-white text-primary shadow-[0_8px_20px_-8px_rgba(10,40,110,0.6)]"
            : "bg-gradient-primary text-white shadow-glow",
        )}
      >
        <Send className="size-4 -rotate-12" />
      </span>
      <span className="flex flex-col leading-none">
        <span className="font-display text-sm font-extrabold uppercase tracking-wide sm:text-base">
          Flight Price Notifier
        </span>
        <span
          className={cn(
            "mt-1 text-[10px] font-medium tracking-[0.2em]",
            light ? "text-white/75" : "text-muted-foreground",
          )}
        >
          機票降價通知
        </span>
      </span>
    </Link>
  );
}
