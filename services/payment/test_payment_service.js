"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { normalizeTransaction, validateShape } = require("./payment_service");
test("valid PAID transaction uses numeric bookingId", () => { const t = normalizeTransaction({ bookingId: 3, amount: 180000, method: "momo" }); assert.equal(t.bookingId, 3); assert.equal(typeof t.bookingId, "number"); assert.equal(t.method, "MOMO"); assert.equal(t.status, "PAID"); assert.ok(t.paidAt instanceof Date); });
test("zero or negative amount is FAILED", () => { assert.equal(normalizeTransaction({ bookingId: 4, amount: 0, method: "MOMO" }).status, "FAILED"); assert.equal(normalizeTransaction({ bookingId: 5, amount: -1, method: "CASH" }).status, "FAILED"); });
test("unknown method is FAILED", () => { const t = normalizeTransaction({ bookingId: 6, amount: 100000, method: "BANK" }); assert.equal(t.status, "FAILED"); assert.equal(t.method, "BANK"); });
test("shape validation rejects malformed fields", () => { assert.match(validateShape({ bookingId: "3", amount: 1, method: "MOMO" }), /bookingId/); assert.match(validateShape({ bookingId: 3, method: "MOMO" }), /amount/); assert.match(validateShape({ bookingId: 3, amount: 1 }), /method/); assert.equal(validateShape({ bookingId: 3, amount: 1, method: "MOMO" }), null); });

// ---- Kiểm thử HTTP của hợp đồng chung (dùng collection giả trong bộ nhớ, không cần MongoDB) ----
function fakeCollection() {
  const docs = []; let n = 0;
  const match = (d, f) => Object.entries(f).every(([k, v]) => k === "_id" ? String(d[k]) === String(v) : d[k] === v);
  return {
    async insertOne(doc) { const _id = String(++n).padStart(24, "0"); docs.push({ ...doc, _id }); return { insertedId: _id }; },
    async findOne(f) { return docs.find(d => match(d, f)) || null; },
    find(f) { const r = docs.filter(d => match(d, f)); return { sort() { return this; }, async toArray() { return r; } }; },
    async updateOne(f, update) { const d = docs.find(item => match(item, f)); if (!d) return { matchedCount: 0 }; Object.assign(d, update.$set); return { matchedCount: 1 }; },
    async deleteOne(f) { const index = docs.findIndex(d => match(d, f)); if (index < 0) return { deletedCount: 0 }; docs.splice(index, 1); return { deletedCount: 1 }; },
  };
}
async function withServer(fn) {
  const { createApp } = require("./payment_service");
  const server = createApp(fakeCollection());
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try { await fn(base); } finally { await new Promise(r => server.close(r)); }
}
const post = (base, body) => fetch(base + "/api/payment", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const put = (base, id, body) => fetch(base + `/api/payment/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

test("POST /api/payment dùng envelope chung và trả id (không _id)", () => withServer(async base => {
  const res = await post(base, { bookingId: 7, amount: 180000, method: "momo" });
  assert.equal(res.status, 201);
  const j = await res.json();
  assert.equal(j.status, "success");
  assert.equal(j.data.status, "PAID");
  assert.equal(j.data.bookingId, 7);
  assert.ok(j.data.id); assert.equal(j.data._id, undefined);
}));

test("thanh toán trùng một đơn đã PAID bị từ chối 409", () => withServer(async base => {
  await post(base, { bookingId: 8, amount: 90000, method: "CASH" });
  const res = await post(base, { bookingId: 8, amount: 90000, method: "CASH" });
  assert.equal(res.status, 409);
  const j = await res.json();
  assert.equal(j.status, "error"); assert.equal(j.code, "ALREADY_PAID");
}));

test("giao dịch FAILED vẫn được lưu (201) và cho phép thử lại", () => withServer(async base => {
  const r1 = await post(base, { bookingId: 9, amount: 0, method: "MOMO" });
  assert.equal(r1.status, 201); assert.equal((await r1.json()).data.status, "FAILED");
  const r2 = await post(base, { bookingId: 9, amount: 90000, method: "MOMO" });
  assert.equal(r2.status, 201); assert.equal((await r2.json()).data.status, "PAID");
}));

test("GET /api/payment?bookingId= lọc đúng và lỗi trả code", () => withServer(async base => {
  await post(base, { bookingId: 1, amount: 1, method: "CASH" });
  await post(base, { bookingId: 2, amount: 1, method: "CASH" });
  const ok = await (await fetch(base + "/api/payment?bookingId=2")).json();
  assert.equal(ok.data.length, 1); assert.equal(ok.data[0].bookingId, 2);
  const bad = await fetch(base + "/api/payment?bookingId=abc");
  assert.equal(bad.status, 400); assert.equal((await bad.json()).code, "VALIDATION_ERROR");
  assert.equal((await fetch(base + "/api/nope")).status, 404);
}));

test("GET /api/payment/:id trả giao dịch và báo 400/404 đúng format", () => withServer(async base => {
  const created = await (await post(base, { bookingId: 31, amount: 90000, method: "MOMO" })).json();
  const found = await fetch(base + `/api/payment/${created.data.id}`);
  assert.equal(found.status, 200);
  assert.equal((await found.json()).data.id, created.data.id);

  const invalid = await fetch(base + "/api/payment/not-an-object-id");
  assert.equal(invalid.status, 400);
  assert.equal((await invalid.json()).code, "VALIDATION_ERROR");
  const missing = await fetch(base + "/api/payment/ffffffffffffffffffffffff");
  assert.equal(missing.status, 404);
  assert.equal((await missing.json()).code, "NOT_FOUND");
}));

test("PUT /api/payment/:id cập nhật trường cho phép và từ chối dữ liệu sai", () => withServer(async base => {
  const created = await (await post(base, { bookingId: 32, amount: 90000, method: "MOMO" })).json();
  const id = created.data.id;
  const updated = await put(base, id, { method: "VNPAY", status: "FAILED" });
  assert.equal(updated.status, 200);
  assert.deepEqual(
    (({ method, status, bookingId }) => ({ method, status, bookingId }))((await updated.json()).data),
    { method: "VNPAY", status: "FAILED", bookingId: 32 },
  );
  const invalid = await put(base, id, { bookingId: 99 });
  assert.equal(invalid.status, 400);
  assert.equal((await invalid.json()).code, "VALIDATION_ERROR");
  const missing = await put(base, "ffffffffffffffffffffffff", { status: "FAILED" });
  assert.equal(missing.status, 404);
}));

test("DELETE /api/payment/:id xóa giao dịch và báo 404 nếu đã xóa", () => withServer(async base => {
  const created = await (await post(base, { bookingId: 33, amount: 90000, method: "CASH" })).json();
  const url = base + `/api/payment/${created.data.id}`;
  const deleted = await fetch(url, { method: "DELETE" });
  assert.equal(deleted.status, 200);
  assert.deepEqual((await deleted.json()).data, { id: created.data.id, deleted: true });
  const missing = await fetch(url, { method: "DELETE" });
  assert.equal(missing.status, 404);
  assert.equal((await missing.json()).code, "NOT_FOUND");
}));

test("chuyển khoản ngân hàng (BANK_TRANSFER) là phương thức hợp lệ", () => {
  assert.equal(normalizeTransaction({ bookingId: 10, amount: 90000, method: "bank_transfer" }).status, "PAID");
});

test("Swagger UI và OpenAPI spec được phục vụ từ Payment Service", () => withServer(async base => {
  const docs = await fetch(base + "/docs");
  assert.equal(docs.status, 200);
  assert.match(await docs.text(), /swagger-ui-bundle\.js/);

  const spec = await fetch(base + "/openapi.json");
  assert.equal(spec.status, 200);
  const openapi = await spec.json();
  assert.equal(openapi.openapi, "3.0.3");
  assert.ok(openapi.paths["/api/payment"].get);
  assert.ok(openapi.paths["/api/payment"].post);
  assert.ok(openapi.paths["/api/payment/{id}"].get);
  assert.ok(openapi.paths["/api/payment/{id}"].put);
  assert.ok(openapi.paths["/api/payment/{id}"].delete);

  const asset = await fetch(base + "/docs/swagger-ui-bundle.js");
  assert.equal(asset.status, 200);
  assert.match(asset.headers.get("content-type"), /javascript/);
}));
