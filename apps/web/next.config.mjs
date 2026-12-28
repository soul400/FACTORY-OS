/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
    // Mirror only FastAPI endpoints used by the web client.
    return [
      "/api/:path*",
      "/health",
      "/models",
      "/tasks",
      "/approvals",
      "/approvals/:id/decide",
      "/audit-events",
    ].map((source) => ({ source, destination: apiBase.replace(/\/+$/, "") + source }));
  },
};
export default nextConfig;
