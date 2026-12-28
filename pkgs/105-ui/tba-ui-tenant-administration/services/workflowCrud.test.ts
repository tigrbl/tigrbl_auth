import { describe, expect, it } from "vitest";
import { TenantAdminClient } from "./tenantAdminClient";

function jsonResponse(payload: unknown) {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "content-type": "application/json" }
  });
}

describe("tenant-admin identity CRUD workflows", () => {
  it("exposes tenant-scoped identity, client, consent, and key-rotation mutation methods", () => {
    const client = new TenantAdminClient();

    for (const method of [
      "identities",
      "createIdentity",
      "updateIdentity",
      "lockIdentity",
      "unlockIdentity",
      "deleteIdentity",
      "clients",
      "createClient",
      "updateClient",
      "deleteClient",
      "consents",
      "revokeConsent",
      "keyEvents",
      "triggerKeyRotation"
    ] as const) {
      expect(typeof client[method]).toBe("function");
    }
  });

  it("sends tenant identity lifecycle mutations to tenant-admin paths with credentials", async () => {
    const calls: Array<{ body?: unknown; method: string; path: string }> = [];
    const client = new TenantAdminClient(async (input, init) => {
      calls.push({
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
        method: init?.method ?? "GET",
        path: new URL(String(input)).pathname
      });
      expect(init?.credentials).toBe("include");
      return jsonResponse({ id: "user-1", username: "alice", email: "alice@example.test" });
    });

    await client.createIdentity({ username: "alice", email: "alice@example.test", password: "Start123!" });
    await client.lockIdentity("user-1");
    await client.unlockIdentity("user-1");
    await client.deleteIdentity("user-1");

    expect(calls).toEqual([
      { body: { username: "alice", email: "alice@example.test", password: "Start123!" }, method: "POST", path: "/admin/identities" },
      { body: { is_active: false }, method: "PATCH", path: "/admin/identities/user-1" },
      { body: { is_active: true }, method: "PATCH", path: "/admin/identities/user-1" },
      { body: undefined, method: "DELETE", path: "/admin/identities/user-1" }
    ]);
  });

  it("encodes scoped identifiers and preserves non-JSON HTTP error fallback", async () => {
    const calls: Array<{ method: string; url: string }> = [];
    const client = new TenantAdminClient(async (input, init) => {
      calls.push({ method: init?.method ?? "GET", url: String(input) });
      if (calls.length === 1) {
        return jsonResponse({ id: "user/one two", username: "alice" });
      }
      return new Response("not json", { status: 403, statusText: "Forbidden" });
    });

    await expect(client.updateIdentity("user/one two", { email: "alice@example.test" })).resolves.toMatchObject({ id: "user/one two" });
    await expect(client.revokeConsent("consent/one two")).rejects.toThrow("403 Forbidden");

    expect(calls).toEqual([
      { method: "PATCH", url: expect.stringContaining("/admin/identities/user%2Fone%20two") },
      { method: "DELETE", url: expect.stringContaining("/consent/consent%2Fone%20two") }
    ]);
  });
});
