import type { NextConfig } from "next";

/**
 * Static export: FastAPI serves the produced `out/` directory as static files.
 * Single root page, same-origin /api/* calls, no image optimization server.
 */
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: false,
};

export default nextConfig;
