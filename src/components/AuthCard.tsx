import type { ReactNode } from "react";

import { BrandMark } from "@/components/BrandMark";
import { SkyBackdrop } from "@/components/SkyBackdrop";

export function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="relative flex min-h-screen flex-col overflow-hidden">
      <SkyBackdrop />
      <header className="relative z-10 mx-auto flex h-16 w-full max-w-6xl items-center px-5">
        <BrandMark light />
      </header>
      <main className="relative z-10 flex flex-1 items-center justify-center px-5 py-10">
        <div className="w-full max-w-md animate-in fade-in slide-in-from-bottom-4 rounded-3xl border border-white/70 bg-white/95 p-8 shadow-card backdrop-blur-xl duration-700">
          <h1 className="font-display text-2xl font-extrabold tracking-tight text-primary-deep">{title}</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">{subtitle}</p>
          <div className="mt-7">{children}</div>
          <div className="mt-6 text-center text-sm text-muted-foreground">{footer}</div>
        </div>
      </main>
    </div>
  );
}
