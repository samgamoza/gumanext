// Builds the portal for the end-to-end tests and serves it. Playwright runs this as a web server.
//
// The build goes to its own folder (NEXT_DIST_DIR), clear of a dev server in the same checkout. Next.js
// rewrites next-env.d.ts and tsconfig.json to point at whichever folder it last built into, so they are put
// back afterwards: a test run should leave the working tree as it found it.
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const next = path.join(frontendDir, "node_modules", "next", "dist", "bin", "next");
const port = process.env.E2E_WEB_PORT ?? "3021";

const kept = ["next-env.d.ts", "tsconfig.json"].map((name) => {
  const file = path.join(frontendDir, name);
  return [file, fs.readFileSync(file)];
});
const build = spawnSync(process.execPath, [next, "build"], { cwd: frontendDir, env: process.env, stdio: "inherit" });
for (const [file, content] of kept) fs.writeFileSync(file, content);
if (build.status !== 0) process.exit(build.status ?? 1);

const web = spawn(process.execPath, [next, "start", "--port", port], { cwd: frontendDir, env: process.env, stdio: "inherit" });
web.on("exit", (code) => process.exit(code ?? 0));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => web.kill());
