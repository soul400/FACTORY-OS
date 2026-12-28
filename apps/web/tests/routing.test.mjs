import assert from "node:assert/strict";
import test from "node:test";
import config from "../next.config.mjs";

test("only dashboard endpoints and the API namespace are proxied", async () => {
  const base = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
  const paths = [
    "/api/:path*", "/health", "/models", "/tasks",
    "/approvals", "/approvals/:id/decide", "/audit-events",
  ];
  assert.deepEqual(await config.rewrites(), paths.map(source => ({
    source, destination: base + source,
  })));
});
