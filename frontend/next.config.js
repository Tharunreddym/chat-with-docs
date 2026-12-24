/** @type {import('next').NextConfig} */
module.exports = {
  // The Docker image needs only the files that are really used.
  output: process.env.STANDALONE ? "standalone" : undefined,
  // Read when the app is built. On Vercel, vercel.json does this job.
  async rewrites() {
    const api = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};
