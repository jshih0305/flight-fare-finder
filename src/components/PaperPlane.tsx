import { cn } from "@/lib/utils";

/** Folded-paper airplane, drawn as flat origami facets. */
export function PaperPlane({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 200 120"
      aria-hidden="true"
      className={cn("drop-shadow-[0_18px_24px_rgba(15,50,120,0.28)]", className)}
    >
      <polygon points="0,62 200,0 82,72" fill="#ffffff" />
      <polygon points="82,72 200,0 104,114" fill="#dce8fb" />
      <polygon points="82,72 104,114 92,84" fill="#a9c4ef" />
      <polygon points="0,62 82,72 72,80" fill="#eaf2fe" />
      <polyline points="0,62 200,0 104,114" fill="none" stroke="#c7d9f6" strokeWidth="0.8" />
    </svg>
  );
}
