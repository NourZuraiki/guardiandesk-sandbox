const origin = process.env.GUARDIANDESK_API_ORIGIN;
if (!origin) {
  throw new Error("Set GUARDIANDESK_API_ORIGIN to the hosted GuardianDesk FastAPI origin.");
}

const backend = new URL(origin);
if (
  backend.protocol !== "https:" ||
  backend.username || backend.password ||
  backend.pathname !== "/" || backend.search || backend.hash
) {
  throw new Error("GUARDIANDESK_API_ORIGIN must be an HTTPS origin without credentials or a path.");
}

export const config = {
  framework: null,
  installCommand: null,
  buildCommand: null,
  outputDirectory: "dashboard",
  rewrites: [
    {
      source: "/api/:path*",
      destination: `${backend.origin}/api/:path*`,
    },
  ],
};
