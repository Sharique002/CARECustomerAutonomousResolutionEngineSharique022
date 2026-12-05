import type { NextConfig } from "next";

const isAnnaExport = process.env.CARE_EXPORT_TARGET === "anna";

const nextConfig: NextConfig = {
  devIndicators: false,
  ...(isAnnaExport
    ? {
        output: "export",
        images: { unoptimized: true },
        trailingSlash: false,
      }
    : {}),
};

export default nextConfig;
