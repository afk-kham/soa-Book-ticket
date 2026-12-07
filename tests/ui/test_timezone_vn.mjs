// M2: Kiểm thử chuẩn hóa múi giờ Asia/Ho_Chi_Minh (chạy được cả dưới TZ=America/New_York & TZ=UTC)
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");

// Load Admin helpers in lightweight sandbox
const adminSrc = fs.readFileSync(path.join(root, "admin/js/common.js"), "utf8");
const adminCtx = {
  window: { SOA: { services: {}, clientBase: "/" }, addEventListener() {}, matchMedia: () => ({ matches: false }) },
  document: { documentElement: { setAttribute() {} }, addEventListener() {}, getElementById: () => null, querySelector: () => null },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  navigator: { onLine: true },
  location: { pathname: "/", hash: "" },
  Intl, Date, Object, Array, String, Number, Math, RegExp, JSON, Error, setTimeout, clearTimeout, setInterval, clearInterval,
};
vm.runInNewContext(adminSrc, adminCtx);
const Admin = adminCtx.window.Admin;

// 1) UTC ISO timestamp (paidAt / sentAt) PHẢI đổi đúng +07:00 (2026-12-07T13:00:00Z -> 2026-12-07 20:00:00)
assert.equal(Admin.fmtTime("2026-12-07T13:00:00Z"), "2026-12-07 20:00:00");
// 2) Naive VN timestamp (booking/showtime) giữ nguyên giờ VN
assert.equal(Admin.fmtTime("2026-12-07 20:00:00"), "2026-12-07 20:00:00");
// 3) Hai mốc trên phải cho cùng epoch ms bất kể TZ của máy
assert.equal(Admin.parseVnDate("2026-12-07T13:00:00Z").getTime(), Admin.parseVnDate("2026-12-07 20:00:00").getTime());
// 4) UTC 2026-12-07T18:30:00Z = 2026-12-08 01:30:00 giờ VN -> vnYmd phải là 2026-12-08 (không lệch ngày!)
assert.equal(Admin.vnYmd("2026-12-07T18:30:00Z"), "2026-12-08");
assert.equal(Admin.fmtTime("2026-12-07T18:30:00Z"), "2026-12-08 01:30:00");

// Extract and verify Client toDate / ymd / when from client/js/app.js
const clientSrc = fs.readFileSync(path.join(root, "client/js/app.js"), "utf8");
const m = clientSrc.match(/var VN_TZ = "Asia\/Ho_Chi_Minh";[\s\S]*?function upcoming\(s\)[^\n]+/);
assert.ok(m, "Không tìm thấy block thời gian trong client/js/app.js");
const clientCtx = { DOW: ["CN", "T2", "T3", "T4", "T5", "T6", "T7"], Intl, Date, String, Number, Math, RegExp };
vm.runInNewContext(m[0] + "\nthis._out = { toDate, ymd, when };", clientCtx);
const { toDate, ymd, when } = clientCtx._out;

assert.equal(toDate("2026-12-07 20:00:00").getTime(), toDate("2026-12-07T13:00:00Z").getTime());
assert.equal(when("2026-12-07T13:00:00Z").hm, "20:00");
assert.equal(when("2026-12-07T18:30:00Z").date, "2026-12-08");
assert.equal(when("2026-12-07 20:00:00").full, "20:00 · T2, 07/12/2026");
assert.equal(ymd("2026-12-07T18:30:00Z"), "2026-12-08");

console.log(`M2_TZ_OK (process TZ=${process.env.TZ || "system"})`);
