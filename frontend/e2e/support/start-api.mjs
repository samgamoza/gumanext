// Builds a fresh backend for the end-to-end tests and serves it. Playwright runs this as a web server.
//
//   1. a new SQLite database, migrated to the newest revision
//   2. plans, templates, a staff account and the fictional demo businesses
//   3. a private draft website for each demo business, and a private claim link for each draft
//   4. the API, with email and SMS written to a log the tests read
//   5. the published websites, as a plain file server
//
// Set E2E_PYTHON to use a specific interpreter; by default it is the backend's virtualenv.
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(here, "..", "..");
const backendDir = path.resolve(frontendDir, "..", "backend");
const tmpDir = path.join(frontendDir, "e2e", ".tmp");
const apiPort = process.env.E2E_API_PORT ?? "8021";
const webPort = process.env.E2E_WEB_PORT ?? "3021";
const sitesPort = process.env.E2E_SITES_PORT ?? "8022";

const venvPython = process.platform === "win32"
  ? path.join(backendDir, ".venv", "Scripts", "python.exe")
  : path.join(backendDir, ".venv", "bin", "python");
const python = process.env.E2E_PYTHON ?? (fs.existsSync(venvPython) ? venvPython : "python");

fs.rmSync(tmpDir, { recursive: true, force: true });
fs.mkdirSync(path.join(tmpDir, "sites"), { recursive: true });

// Test-only credentials, made fresh for every run and never written anywhere but the run's state file.
const staff = { email: "staff@e2e.gumanext.dev", password: `E2e-${crypto.randomBytes(9).toString("hex")}!` };

const env = {
  ...process.env,
  PYTHONUNBUFFERED: "1",
  PYTHONPATH: backendDir,   // the seeding helper lives here, outside the backend package
  ENVIRONMENT: "test",
  DATABASE_URL: `sqlite:///${path.join(tmpDir, "e2e.db").replaceAll("\\", "/")}`,
  GENERATED_SITES_DIR: path.join(tmpDir, "sites"),
  JWT_SECRET_KEY: crypto.randomBytes(48).toString("hex"),
  FRONTEND_URL: `http://localhost:${webPort}`,
  API_PUBLIC_URL: `http://localhost:${apiPort}`,
  SITE_URL_TEMPLATE: `http://localhost:${sitesPort}/{subdomain}/`,
  CORS_ORIGINS: `http://localhost:${webPort}`,
  FIRST_ADMIN_EMAIL: staff.email,
  FIRST_ADMIN_PASSWORD: staff.password,
  EMAIL_BACKEND: "console",
  SMS_BACKEND: "console",
  PAYMENT_PROVIDER: "manual",
  DIALER_PROVIDER: "none",
  AI_ENABLED: "false",
  AUTO_COMPILE_ENABLED: "false",
  OUTBOUND_ENGINE_ENABLED: "false",
  CLAIM_RATE_LIMIT_PER_HOUR: "1000",   // every test comes from one address
  LOGIN_RATE_LIMIT_PER_QUARTER_HOUR: "1000",
  LOG_JSON: "false",
};

function run(label, args) {
  const result = spawnSync(python, args, { cwd: backendDir, env, stdio: "inherit" });
  if (result.status !== 0) {
    console.error(`e2e stack: ${label} failed (exit ${result.status})`);
    process.exit(result.status ?? 1);
  }
}

run("migrations", ["-m", "alembic", "upgrade", "head"]);
run("seed", ["-m", "app.cli", "seed", "--demo"]);
run("draft generation", ["-m", "app.cli", "generate", "--limit", "20"]);
run("claim links", [path.join(here, "seed_state.py"), path.join(tmpDir, "state.json"), staff.email, staff.password]);

const sitesDir = path.join(tmpDir, "sites");
const types = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".svg": "image/svg+xml" };
const sites = http.createServer((request, response) => {
  const asked = path.join(sitesDir, decodeURIComponent(new URL(request.url, "http://localhost").pathname));
  const file = [asked, path.join(asked, "index.html")].find((f) => fs.statSync(f, { throwIfNoEntry: false })?.isFile());
  if (!asked.startsWith(sitesDir) || !file) { response.writeHead(404).end(); return; }
  response.writeHead(200, { "Content-Type": types[path.extname(file)] ?? "application/octet-stream" });
  fs.createReadStream(file).pipe(response);
}).listen(Number(sitesPort), "127.0.0.1");
sites.unref();

const log = fs.createWriteStream(path.join(tmpDir, "api.log"));
const api = spawn(python, ["-m", "uvicorn", "app.main:app", "--port", apiPort], { cwd: backendDir, env });
for (const stream of [api.stdout, api.stderr]) {
  stream.on("data", (chunk) => { log.write(chunk); process.stdout.write(chunk); });
}
api.on("exit", (code) => process.exit(code ?? 0));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => api.kill());
