import type { NextConfig } from "next";

// The studio proxies the FastAPI control plane through /backend/* so the
// browser talks same-origin (no CORS) in dev and behind one domain in prod.
const BACKEND_URL: string = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    return [{ source: "/backend/:path*", destination: `${BACKEND_URL}/:path*` }];
  },
};

export default nextConfig;
