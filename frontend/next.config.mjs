const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const titiler = process.env.TITILER_URL || "http://127.0.0.1:8080";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: false,
  poweredByHeader: false,
  // El cálculo de VARI/TGI sobre un ortomosaico grande pasa de los 30 s del proxy.
  experimental: {
    proxyTimeout: 600_000,
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
      { source: "/health", destination: `${backend}/health` },
      { source: "/tiles/:path*", destination: `${titiler}/:path*` },
    ];
  },
};

export default nextConfig;
