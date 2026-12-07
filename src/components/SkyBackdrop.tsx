import { PaperPlane } from "@/components/PaperPlane";
import { cn } from "@/lib/utils";

function Cloud({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 220 90" aria-hidden="true" className={cn("absolute", className)}>
      <g fill="#ffffff">
        <ellipse cx="60" cy="62" rx="52" ry="26" />
        <circle cx="92" cy="42" r="32" />
        <circle cx="132" cy="50" r="26" />
        <ellipse cx="160" cy="66" rx="52" ry="22" />
      </g>
    </svg>
  );
}

/**
 * Decorative sky scene: blue gradient, soft clouds, a folded-paper landscape
 * along the bottom and an optional origami plane with a dashed flight trail.
 */
export function SkyBackdrop({
  showPlane = true,
  className,
}: {
  showPlane?: boolean;
  className?: string;
}) {
  return (
    <div
      aria-hidden="true"
      className={cn("pointer-events-none absolute inset-0 overflow-hidden bg-sky", className)}
    >
      <div className="absolute -left-32 -top-40 size-[34rem] rounded-full bg-white/15 blur-3xl" />

      <Cloud className="hidden md:block right-[6%] top-[14%] w-48 opacity-95 blur-[1px] animate-drift" />
      <Cloud className="left-[2%] top-[78%] md:top-[72%] w-56 opacity-85 blur-[2px]" />
      <Cloud className="hidden md:block right-[34%] top-[54%] w-36 opacity-90 blur-[1px]" />

      {showPlane && (
        <div className="absolute right-[6%] top-[16%] hidden w-[min(32vw,26rem)] md:block">
          <svg viewBox="0 0 300 160" className="absolute -left-[45%] top-[38%] w-[70%] opacity-80">
            <path
              d="M10 140 C 60 150, 110 120, 120 90 C 128 64, 96 58, 92 78 C 88 100, 140 110, 190 70"
              fill="none"
              stroke="white"
              strokeWidth="2.5"
              strokeDasharray="7 9"
              strokeLinecap="round"
            />
          </svg>
          <PaperPlane className="relative w-full animate-drift" />
        </div>
      )}

      {/* Folded-paper landscape */}
      <svg
        viewBox="0 0 1440 220"
        preserveAspectRatio="none"
        className="absolute inset-x-0 bottom-0 h-[min(24%,12rem)] w-full"
      >
        <polygon
          points="0,220 0,140 180,70 330,150 520,60 700,160 860,90 1040,170 1220,80 1440,150 1440,220"
          fill="#e7f0fd"
        />
        <polygon points="180,70 330,150 250,220 90,220" fill="#d3e3fa" />
        <polygon points="520,60 700,160 610,220 430,220" fill="#d7e6fb" />
        <polygon points="860,90 1040,170 960,220 780,220" fill="#d3e3fa" />
        <polygon points="1220,80 1440,150 1440,220 1150,220" fill="#d7e6fb" />
        <polygon
          points="0,220 0,180 260,120 520,200 800,130 1100,200 1440,170 1440,220"
          fill="var(--background)"
        />
      </svg>
    </div>
  );
}
