// SPDX-License-Identifier: MIT

// The Journey test of journeys/book-a-room.yml, written by hand until the generator emits
// Journey tests (ADR-0022): each step sent through the reference target's HTTP outside, to
// the instance the integration program starts and names in HARNESS_INSTANCE_URL. It proves
// wiring, never behaviour, which the Scenario tests hold.

import { describe, expect, it } from "vitest";

type Headers = Readonly<Record<string, string>>;

const MANAGER: Headers = {
  "x-actor": "Facilities manager",
  "x-staff-member-id": "manager-1",
  "x-building-id": "building-1",
};
const BOOKER: Headers = { "x-actor": "Booker", "x-staff-member-id": "booker-1" };
const DAY = "2026-10-05";

/** The instance the integration program started, by its base URL. */
function instance(): string {
  const url = process.env["HARNESS_INSTANCE_URL"];
  if (url === undefined) {
    throw new Error("HARNESS_INSTANCE_URL names no instance; the integration program starts one");
  }
  return url;
}

/** One request to the instance as the Actor `headers` name, with `body` as JSON when given. */
async function send(
  verb: string,
  path: string,
  headers: Headers,
  body?: unknown,
): Promise<{ readonly status: number; readonly json: unknown }> {
  const response = await fetch(`${instance()}${path}`, {
    method: verb,
    headers: { ...headers, "content-type": "application/json" },
    body: body === undefined ? null : JSON.stringify(body),
  });
  return { status: response.status, json: await response.json() };
}

describe("journey: Book a room", () => {
  it("a facilities manager registers a room, a booker books it, the manager sees the booking", async () => {
    const registered = await send("POST", "/rooms", MANAGER, { name: "Garden Room", capacity: 12 });
    expect(registered).toMatchObject({ status: 201, json: { outcome: "accepted" } });
    const { roomId } = registered.json as { readonly roomId: string };

    const booked = await send("POST", "/bookings", BOOKER, { roomId, day: DAY });
    expect(booked).toMatchObject({ status: 201, json: { outcome: "accepted" } });
    const { bookingId } = booked.json as { readonly bookingId: string };

    const bookings = await send("GET", "/room-bookings", MANAGER);
    expect(bookings).toMatchObject({
      status: 200,
      json: { outcome: "answered", rows: [{ bookingId, roomId, day: DAY }] },
    });
  });
});
