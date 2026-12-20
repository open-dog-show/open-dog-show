// SPDX-License-Identifier: MIT

// Room bookings' real store, written by hand: residue, never generated (ADR-0033).

import type { DatabaseSync } from "node:sqlite";
import type { Actor } from "../../../domain/model/actors.js";
import type { BookingEvent } from "../../../domain/model/booking/booking.js";
import type {
  RoomBookingsRow,
  RoomBookingsStore,
} from "../../../application/ports/room-bookings-store.js";
import {
  projectRoomBookings,
  type RoomBookingsSource,
} from "../../../application/room-bookings/room-bookings.js";
import { readOutbox } from "./sqlite-store.js";

const KIND = "Booking";

/**
 * Answers Room bookings from the embedded store: every Booking event in the outbox that the
 * read model is projected from, applied by the generated projection on each query, so the
 * rows are never behind a save. The Actor is received opaquely (ADR-0042): the store holds
 * one tenant, so it reads none.
 */
export class SqliteRoomBookings implements RoomBookingsStore {
  readonly #database: DatabaseSync;

  constructor(database: DatabaseSync) {
    this.#database = database;
  }

  query(_actor: Actor): Promise<readonly RoomBookingsRow[]> {
    const events = readOutbox(this.#database, KIND) as BookingEvent[];
    const sources = events.filter(
      (event): event is RoomBookingsSource => event.type === "RoomBooked",
    );
    return Promise.resolve(sources.reduce<readonly RoomBookingsRow[]>(projectRoomBookings, []));
  }
}
