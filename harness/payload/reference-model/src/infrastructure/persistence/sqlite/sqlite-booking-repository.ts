// SPDX-License-Identifier: MIT

// The Booking repository's real adapter, written by hand: residue, never generated (ADR-0033).

import type { DatabaseSync } from "node:sqlite";
import type { Actor } from "../../../domain/model/actors.js";
import {
  isBookRoomDecisionEvent,
  type BookRoomDecisionEvent,
  type BookRoomDecisionKey,
  type BookingEvent,
  type BookingState,
} from "../../../domain/model/booking/booking.js";
import type {
  BookingRepository,
  BookingSaveCondition,
  BookingSaveResult,
  BookRoomDecisionReading,
  StoredBooking,
} from "../../../domain/model/booking/booking-repository.js";
import type { BookingId } from "../../../domain/model/value-types.js";
import { appendToOutbox, inTransaction, loadRow, readOutbox, writeState } from "./sqlite-store.js";

const KIND = "Booking";

/**
 * Keeps each Booking in the embedded store, reads the Book room Decision model from the
 * outbox, and saves a Booking's state and its new events in one transaction, on the
 * condition that the events the Decision model read are still all there are. The Actor is
 * received opaquely (ADR-0042): the store holds one tenant, so it reads none.
 */
export class SqliteBookingRepository implements BookingRepository {
  readonly #database: DatabaseSync;

  constructor(database: DatabaseSync) {
    this.#database = database;
  }

  async load(_actor: Actor, bookingId: BookingId): Promise<StoredBooking | undefined> {
    const row = loadRow(this.#database, KIND, bookingId);
    return row === undefined
      ? undefined
      : { state: JSON.parse(row.state) as BookingState, version: row.version };
  }

  async readBookRoomDecisionModel(
    _actor: Actor,
    key: BookRoomDecisionKey,
  ): Promise<BookRoomDecisionReading> {
    const events = this.#bookRoomEvents(key);
    return { events, version: events.length };
  }

  async save(
    _actor: Actor,
    state: BookingState,
    expectedVersion: number,
    events: readonly BookingEvent[],
    condition?: BookingSaveCondition,
  ): Promise<BookingSaveResult> {
    return inTransaction<BookingSaveResult>(this.#database, () => {
      if (condition !== undefined && this.#version(condition) !== condition.version) {
        return "conflict";
      }
      if (!writeState(this.#database, KIND, state.bookingId, state, expectedVersion)) {
        return "conflict";
      }
      appendToOutbox(this.#database, KIND, events);
      return "saved";
    });
  }

  /** The version of a Decision model's keyed slot: how many of the events it reads there are now. */
  #version(condition: BookingSaveCondition): number {
    switch (condition.decisionModel) {
      case "BookRoom":
        return this.#bookRoomEvents(condition.key).length;
    }
  }

  #bookRoomEvents(key: BookRoomDecisionKey): BookRoomDecisionEvent[] {
    const events = readOutbox(this.#database, KIND) as BookingEvent[];
    return events.filter((event): event is BookRoomDecisionEvent =>
      isBookRoomDecisionEvent(event, key),
    );
  }
}
