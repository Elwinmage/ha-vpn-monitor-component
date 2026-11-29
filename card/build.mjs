// Bundles the card into the integration, which serves it.
//
// esbuild compiles TypeScript itself instead of loading the TypeScript compiler
// API, so a new major of TypeScript cannot break the build; type checking is a
// separate step (npm run lint).

import { readFileSync } from "node:fs";

import { build, context } from "esbuild";

// The card shares the integration version (single source: manifest.json)
const { version } = JSON.parse(
  readFileSync(new URL("../custom_components/vpn_monitor/manifest.json", import.meta.url), "utf8"),
);

const options = {
  entryPoints: ["src/vpn-monitor-card.ts"],
  outfile: "../custom_components/vpn_monitor/frontend/vpn-monitor-card.js",
  bundle: true,
  format: "esm",
  target: "es2021",
  minify: true,
  legalComments: "none",
  logLevel: "info",
  define: { __VERSION__: JSON.stringify(version) },
};

if (process.argv.includes("--watch")) {
  const watcher = await context(options);
  await watcher.watch();
  console.log("watching src/…");
} else {
  await build(options);
}
