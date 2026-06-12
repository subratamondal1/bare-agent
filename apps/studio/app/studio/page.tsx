import type { Metadata } from "next";
import StudioShell from "@/components/studio/StudioShell";

export const metadata: Metadata = {
  title: "Studio — build an agent visually, then eject to Python",
  description:
    "Drag tools onto a framework-free agent, run it live against a local Ollama model or your frontier API key, and eject the whole thing to plain Python you own.",
};

export default function StudioPage() {
  return <StudioShell />;
}
