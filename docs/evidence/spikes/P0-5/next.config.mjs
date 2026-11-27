// P0-5 web spike. AIV_NEXT_CPUS caps Next build workers (experimental.cpus) for the low-RAM measurement.
const cpus = process.env.AIV_NEXT_CPUS ? Number(process.env.AIV_NEXT_CPUS) : undefined;
/** @type {import('next').NextConfig} */
const config = {
  poweredByHeader: false,
  reactStrictMode: true,
  images: { unoptimized: true },
  experimental: cpus ? { cpus } : {},
};
export default config;