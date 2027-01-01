/** @type {import('next').NextConfig} */
const config = {
  output: "export",
  trailingSlash: true,
  images: {unoptimized:true},
  devIndicators:false,
  reactStrictMode:true,
  poweredByHeader:false,
  experimental: {cpus: 3, optimizePackageImports:["lucide-react"]},
}
export default config
