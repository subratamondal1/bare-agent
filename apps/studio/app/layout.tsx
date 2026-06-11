import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

// Self-hosted at build time — zero CLS, no third-party font request.
const inter = Inter({ subsets: ["latin"], variable: "--font-sans" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

const SITE_URL: string = process.env.NEXT_PUBLIC_SITE_URL ?? "https://bare-agent.dev";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "bare-agent — a framework-free agent runtime you can read, run, and leave",
    template: "%s · bare-agent",
  },
  description:
    "An open-source, framework-free AI agent runtime: ~600 readable lines you import and call. Runs fully local on Ollama at $0 or with any frontier model via your own API key. Build visually in the studio, then eject to plain Python you own forever.",
  keywords: [
    "ai agent framework",
    "framework-free agents",
    "agent loop",
    "tool calling",
    "ollama agents",
    "local llm agent",
    "litellm",
    "open source ai agents",
    "eject to code",
  ],
  authors: [{ name: "Subrata Mondal", url: "https://github.com/subratamondal1" }],
  openGraph: {
    type: "website",
    url: SITE_URL,
    siteName: "bare-agent",
    title: "bare-agent — own the loop, not the framework",
    description:
      "A framework-free agent runtime. Read every line. Run it locally for $0. Take your code when you leave.",
  },
  twitter: {
    card: "summary_large_image",
    title: "bare-agent — own the loop, not the framework",
    description:
      "A framework-free agent runtime. Read every line. Run it locally for $0. Take your code when you leave.",
  },
  robots: { index: true, follow: true },
};

// JSON-LD: tells search engines this is open-source software, not a content page.
const jsonLd = {
  "@context": "https://schema.org",
  "@type": "SoftwareApplication",
  name: "bare-agent",
  applicationCategory: "DeveloperApplication",
  operatingSystem: "macOS, Linux, Windows",
  offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
  license: "https://opensource.org/licenses/MIT",
  url: SITE_URL,
  sameAs: ["https://github.com/subratamondal1/bare-agent"],
  author: { "@type": "Person", name: "Subrata Mondal" },
  description:
    "A framework-free AI agent runtime: a small library you import and call, with a visual studio that compiles to it and ejects to plain Python.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`}>
      <body className="font-[family-name:var(--font-sans)]">
        <script
          type="application/ld+json"
          // biome-ignore lint/security/noDangerouslySetInnerHtml: static JSON-LD, no user input
          dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
        />
        {children}
      </body>
    </html>
  );
}
