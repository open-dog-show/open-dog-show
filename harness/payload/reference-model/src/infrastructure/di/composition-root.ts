// SPDX-License-Identifier: MIT

// The reference target's composition root, written by hand: residue, never generated (ADR-0033).

import { randomUUID } from "node:crypto";
import type { ActorInput } from "../../application/dto/actor-input.js";
import type { IdGenerator } from "../../application/ports/id-generator.js";
import { addSeatController, addSeatRoute } from "../../interfaces/http/controllers/add-seat.js";
import { bookRoomController, bookRoomRoute } from "../../interfaces/http/controllers/book-room.js";
import {
  changeCapacityController,
  changeCapacityRoute,
} from "../../interfaces/http/controllers/change-capacity.js";
import {
  registerRoomController,
  registerRoomRoute,
} from "../../interfaces/http/controllers/register-room.js";
import {
  roomBookingsController,
  roomBookingsRoute,
} from "../../interfaces/http/controllers/room-bookings.js";
import {
  withdrawRoomController,
  withdrawRoomRoute,
} from "../../interfaces/http/controllers/withdraw-room.js";
import type { Identify, Route } from "../../interfaces/http/wire.js";
import { SqliteBookingRepository } from "../persistence/sqlite/sqlite-booking-repository.js";
import { SqliteRoomBookings } from "../persistence/sqlite/sqlite-room-bookings.js";
import { SqliteRoomRepository } from "../persistence/sqlite/sqlite-room-repository.js";
import { openStore } from "../persistence/sqlite/sqlite-store.js";

/** A Fetch-standard handler, as every generated controller returns one. */
type Handler = (request: Request) => Promise<Response>;

/** A controller mounted at the route the Wire mapping gives it. */
type Mounted = { readonly route: Route; readonly handle: Handler };

/**
 * Wires the real adapters on one embedded store into every generated controller, and mounts
 * each at its route under `prefix`. The reference target picks no framework, so a request is
 * routed here by its verb and path; a target with one mounts the same controllers on it, the
 * one place a framework is named (ADR-0048).
 */
export function compose(identify: Identify, prefix = ""): Handler {
  const database = openStore();
  const roomRepository = new SqliteRoomRepository(database);
  const bookingRepository = new SqliteBookingRepository(database);
  const roomBookingsStore = new SqliteRoomBookings(database);
  const idGenerator: IdGenerator = { next: () => randomUUID() };
  const mounted: readonly Mounted[] = [
    {
      route: registerRoomRoute,
      handle: registerRoomController({ roomRepository, idGenerator }, identify),
    },
    { route: changeCapacityRoute, handle: changeCapacityController({ roomRepository }, identify) },
    { route: withdrawRoomRoute, handle: withdrawRoomController({ roomRepository }, identify) },
    { route: addSeatRoute, handle: addSeatController({ roomRepository, idGenerator }, identify) },
    {
      route: bookRoomRoute,
      handle: bookRoomController({ bookingRepository, roomRepository, idGenerator }, identify),
    },
    { route: roomBookingsRoute, handle: roomBookingsController({ roomBookingsStore }, identify) },
  ];
  return async (request) => {
    const found = mounted.find((each) => routes(each.route, prefix, request));
    return found === undefined ? new Response(null, { status: 404 }) : found.handle(request);
  };
}

/** Whether the request is the route's verb at the route's path under `prefix`. */
function routes(route: Route, prefix: string, request: Request): boolean {
  const template = `${prefix}${route.path}`.split("/");
  const path = new URL(request.url).pathname.split("/");
  return (
    request.method === route.verb &&
    template.length === path.length &&
    template.every((part, index) =>
      part.startsWith("{") ? path[index] !== "" : part === path[index],
    )
  );
}

/**
 * The reference target's credential: the Actor its caller names in three headers, trusted as
 * given. A target resolves a verified credential here instead; which Actor a credential carries
 * is in neither model (ADR-0042).
 */
export const identifyFromHeaders: Identify = (request) => {
  const actor = request.headers.get("x-actor");
  const staffMemberId = request.headers.get("x-staff-member-id");
  const buildingId = request.headers.get("x-building-id");
  return Promise.resolve(named(actor, staffMemberId, buildingId));
};

/** The Actor the headers name, or undefined when they name none fully. */
function named(
  actor: string | null,
  staffMemberId: string | null,
  buildingId: string | null,
): ActorInput | undefined {
  if (staffMemberId === null) {
    return undefined;
  }
  if (actor === "Booker") {
    return { actor, staffMemberId };
  }
  if (actor === "Facilities manager" && buildingId !== null) {
    return { actor, staffMemberId, buildingId };
  }
  return undefined;
}
