// SPDX-License-Identifier: MIT

// The composition root's integration test, written by hand: residue, never generated (ADR-0033).

import { describe, expect, it } from "vitest";
import { compose, identifyFromHeaders } from "../../../src/infrastructure/di/composition-root.js";

type Headers = Readonly<Record<string, string>>;

const MANAGER: Headers = {
  "x-actor": "Facilities manager",
  "x-staff-member-id": "staff-1",
  "x-building-id": "building-1",
};
const BOOKER: Headers = { "x-actor": "Booker", "x-staff-member-id": "staff-2" };
const MONDAY = "2026-10-12";

/** One request to `app` as the Actor `headers` name, with `body` as JSON when given. */
async function send(
  app: (request: Request) => Promise<Response>,
  route: { readonly verb: string; readonly path: string; readonly headers: Headers },
  body?: unknown,
): Promise<{ readonly status: number; readonly json: unknown }> {
  const response = await app(
    new Request(`http://reference.test${route.path}`, {
      method: route.verb,
      headers: { ...route.headers, "content-type": "application/json" },
      body: body === undefined ? null : JSON.stringify(body),
    }),
  );
  return { status: response.status, json: await response.json() };
}

/** Registers a room seating two as the facilities manager; returns its id. */
async function registered(app: (request: Request) => Promise<Response>): Promise<string> {
  const { status, json } = await send(
    app,
    { verb: "POST", path: "/rooms", headers: MANAGER },
    { name: "Ada", capacity: 2 },
  );
  expect(status).toBe(201);
  expect(json).toStrictEqual({ outcome: "accepted", roomId: expect.any(String) as unknown });
  return (json as { readonly roomId: string }).roomId;
}

describe("the composition root mounts every exposed command and read model", () => {
  it("serves each route the Wire mapping gives, at its status", async () => {
    const app = compose(identifyFromHeaders);
    const roomId = await registered(app);
    const seat = await send(
      app,
      { verb: "POST", path: `/rooms/${roomId}/seats`, headers: MANAGER },
      { position: { row: "A", number: 1 } },
    );
    expect(seat.status).toBe(200);
    const capacity = await send(
      app,
      { verb: "PUT", path: `/rooms/${roomId}/capacity`, headers: MANAGER },
      { capacity: 4 },
    );
    expect(capacity).toStrictEqual({ status: 200, json: { outcome: "accepted" } });
    const booking = await send(
      app,
      { verb: "POST", path: "/bookings", headers: BOOKER },
      { roomId, day: MONDAY },
    );
    expect(booking.status).toBe(201);
    const rows = await send(app, { verb: "GET", path: "/room-bookings", headers: MANAGER });
    expect(rows).toMatchObject({
      status: 200,
      json: { outcome: "answered", rows: [{ roomId, day: MONDAY }] },
    });
    const withdrawn = await send(app, {
      verb: "POST",
      path: `/rooms/${roomId}/withdrawal`,
      headers: MANAGER,
    });
    expect(withdrawn.status).toBe(200);
  });

  it("answers each rejection at the status the mapping gives it, and a missing room at 404", async () => {
    const app = compose(identifyFromHeaders);
    const roomId = await registered(app);
    const notAuthorised = await send(
      app,
      { verb: "POST", path: "/rooms", headers: BOOKER },
      { name: "Ada", capacity: 2 },
    );
    expect(notAuthorised).toMatchObject({
      status: 403,
      json: { outcome: "rejected", rejection: { rejection: "NotAuthorised", actor: "Booker" } },
    });
    const invalid = await send(
      app,
      { verb: "POST", path: "/rooms", headers: MANAGER },
      { name: "Ada", capacity: 0 },
    );
    expect(invalid).toMatchObject({
      status: 422,
      json: { rejection: { rejection: "InvalidInput" } },
    });
    const unchanged = await send(
      app,
      { verb: "PUT", path: `/rooms/${roomId}/capacity`, headers: MANAGER },
      { capacity: 2 },
    );
    expect(unchanged).toMatchObject({
      status: 409,
      json: { rejection: { rejection: "CapacityUnchanged" } },
    });
    const book = { verb: "POST", path: "/bookings", headers: BOOKER };
    expect((await send(app, book, { roomId, day: MONDAY })).status).toBe(201);
    const twice = await send(app, book, { roomId, day: MONDAY });
    expect(twice).toMatchObject({
      status: 409,
      json: { rejection: { rejection: "RoomAlreadyBooked" } },
    });
    const unregistered = await send(app, book, { roomId: "no-such-room", day: MONDAY });
    expect(unregistered).toMatchObject({
      status: 404,
      json: { rejection: { rejection: "NoSuchRoom", roomId: "no-such-room" } },
    });
    const missing = await send(app, {
      verb: "POST",
      path: "/rooms/no-such-room/withdrawal",
      headers: MANAGER,
    });
    expect(missing).toMatchObject({
      status: 404,
      json: { outcome: "not found", roomId: "no-such-room" },
    });
    const readers = await send(app, { verb: "GET", path: "/room-bookings", headers: BOOKER });
    expect(readers).toMatchObject({
      status: 403,
      json: { rejection: { rejection: "NotAuthorised" } },
    });
  });

  it("refuses a request that names no Actor or carries a malformed body before any handler", async () => {
    const app = compose(identifyFromHeaders);
    const anonymous = await send(app, { verb: "POST", path: "/rooms", headers: {} }, {});
    expect(anonymous).toMatchObject({ status: 401, json: { error: "the request names no Actor" } });
    const malformed = await send(
      app,
      { verb: "POST", path: "/rooms", headers: MANAGER },
      { name: "Ada", capacity: "two" },
    );
    expect(malformed.status).toBe(400);
    const notAnObject = await send(app, { verb: "POST", path: "/rooms", headers: MANAGER }, [1]);
    expect(notAnObject.status).toBe(400);
  });

  it("serves the controllers under a mount prefix, each reading its parameters from the path's end", async () => {
    const app = compose(identifyFromHeaders, "/api");
    const created = await send(
      app,
      { verb: "POST", path: "/api/rooms", headers: MANAGER },
      { name: "Ada", capacity: 2 },
    );
    expect(created.status).toBe(201);
    const { roomId } = created.json as { readonly roomId: string };
    const capacity = await send(
      app,
      { verb: "PUT", path: `/api/rooms/${roomId}/capacity`, headers: MANAGER },
      { capacity: 3 },
    );
    expect(capacity).toMatchObject({ status: 200, json: { outcome: "accepted" } });
  });
});
