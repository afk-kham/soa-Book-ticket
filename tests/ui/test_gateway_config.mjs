// M5: Kiểm thử cấu hình Gateway cho Client & Admin (không hard-code :5001-:5006 ngoài dev).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const clientCfgSrc = fs.readFileSync(path.join(root, "client/js/config.js"), "utf8");
const adminCfgSrc = fs.readFileSync(path.join(root, "admin/js/config.js"), "utf8");

function evalConfig(src, { protocol = "http:", hostname = "localhost", port = "8080", search = "", soaEnv = undefined } = {}) {
  const origin = `${protocol}//${hostname}${port && !["80", "443"].includes(port) ? `:${port}` : ""}`;
  const ctx = {
    window: soaEnv ? { SOA_ENV: soaEnv } : {},
    location: { protocol, hostname, port, search, origin, pathname: "/" },
    sessionStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
    localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
    URL, Object, decodeURIComponent,
  };
  ctx.window.window = ctx.window;
  vm.runInNewContext(src, ctx);
  return ctx.window;
}

// 1) Local dev (http://localhost:8080 & :8081) -> direct dev ports
const cDev = evalConfig(clientCfgSrc, { port: "8080" });
assert.equal(cDev.API.movie, "http://localhost:5001");
assert.equal(cDev.API.booking, "http://localhost:5004");
const aDev = evalConfig(adminCfgSrc, { port: "8081" });
assert.equal(aDev.SOA.services.movie.base, "http://localhost:5001");

// 2) Gateway (:8000) -> mọi service trỏ về Gateway origin
const cGw = evalConfig(clientCfgSrc, { port: "8000" });
for (const [k, v] of Object.entries(cGw.API)) assert.equal(v, "http://localhost:8000", k);
const aGw = evalConfig(adminCfgSrc, { port: "8000" });
for (const [k, v] of Object.entries(aGw.SOA.services)) assert.equal(v.base, "http://localhost:8000", k);
assert.equal(aGw.SOA.clientBase, "http://localhost:8000/");

// 3) Production HTTPS domain -> strictly location.origin, zero :5001-:5006
const cProd = evalConfig(clientCfgSrc, { protocol: "https:", hostname: "soacinema.vn", port: "443" });
for (const [k, v] of Object.entries(cProd.API)) assert.equal(v, "https://soacinema.vn", k);
const aProd = evalConfig(adminCfgSrc, { protocol: "https:", hostname: "soacinema.vn", port: "443" });
for (const [k, v] of Object.entries(aProd.SOA.services)) assert.equal(v.base, "https://soacinema.vn", k);
assert.equal(aProd.SOA.clientBase, "https://soacinema.vn/");

// 4) Production flag even on :8080/:8081 -> routes via Gateway :8000, zero :5001-:5006
const cFlag = evalConfig(clientCfgSrc, { port: "8080", soaEnv: "production" });
for (const [k, v] of Object.entries(cFlag.API)) assert.equal(v, "http://localhost:8000", k);

console.log("M5_GATEWAY_CONFIG_OK");
