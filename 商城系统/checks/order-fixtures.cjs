const assert = require("node:assert/strict");
const {randomUUID} = require("node:crypto");
const {readFileSync} = require("node:fs");

async function postOrder(origin, path, body, headers) {
  const response = await fetch(origin + path, {
    method: "POST",
    headers: {"Content-Type": "application/json", ...headers},
    body: JSON.stringify(body),
    redirect: "error",
  });
  const result = await response.json();
  assert.equal(response.status, 200, JSON.stringify(result));
  return result.order;
}

async function operatorShipment(origin, orderId, action, key) {
  const target = new URL(origin);
  assert.ok(target.protocol === "http:" && ["127.0.0.1", "localhost", "[::1]"].includes(target.hostname)
    && target.port && !["8761", "8768"].includes(target.port) && origin === target.origin,
    "Order fixtures require a disposable local store started with --operator-ui.");
  if (key === undefined) {
    const keyFile = process.env.SHOPFAQ_TEST_OPERATOR_KEY_FILE;
    assert.ok(keyFile, "Set SHOPFAQ_TEST_OPERATOR_KEY_FILE to the isolated store's operator key file.");
    key = readFileSync(keyFile, "utf8").trim();
  }
  const expectedStage = {ship: "pending", out_for_delivery: "shipped"}[action];
  const tracking = action === "ship" ? {carrier: "测试快递", tracking: "TEST-" + orderId} : {};
  return postOrder(origin, "/api/operator/store-logistics",
    {order_id: orderId, action, expected_stage: expectedStage, request_id: randomUUID(), ...tracking},
    {"X-ShopFAQ-Operator": key});
}

async function receiveOrder(origin, orderId, buyer, key) {
  await operatorShipment(origin, orderId, "ship", key);
  await operatorShipment(origin, orderId, "out_for_delivery", key);
  const headers = typeof buyer === "string" ? {Authorization: "Bearer " + buyer} : buyer;
  return postOrder(origin, "/api/store/demo-orders/advance", {order_id: orderId, action: "receive"}, headers);
}

module.exports = {operatorShipment, receiveOrder};
