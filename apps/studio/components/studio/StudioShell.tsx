"use client";

import { Loader2 } from "lucide-react";
import dynamic from "next/dynamic";

const Studio = dynamic(() => import("./Studio"), {
  ssr: false,
  loading: () => (
    <div className="flex h-screen items-center justify-center gap-2 text-ink-soft">
      <Loader2 size={16} className="animate-spin" /> loading studio…
    </div>
  ),
});

export default function StudioShell() {
  return <Studio />;
}
