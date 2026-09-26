const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const titiler = process.env.TITILER_URL || "http://127.0.0.1:8080";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: false,
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
      { source: "/health", destination: `${backend}/health` },
      { source: "/tiles/:path*", destination: `${titiler}/:path*` },
    ];
  },
};

export default nextConfig;
