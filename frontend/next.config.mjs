/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  allowedDevOrigins: ["http://localhost:3000", "http://172.16.0.2:3000"],
};

export default nextConfig;
