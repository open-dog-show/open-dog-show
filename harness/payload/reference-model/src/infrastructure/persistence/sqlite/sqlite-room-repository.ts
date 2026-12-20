// SPDX-License-Identifier: MIT

// The Room repository's real adapter, written by hand: residue, never generated (ADR-0033).

import type { DatabaseSync } from "node:sqlite";
import type { Actor } from "../../../domain/model/actors.js";
import type { RoomEvent, RoomState } from "../../../domain/model/room/room.js";
import type {
  RoomRepository,
  RoomSaveResult,
  StoredRoom,
} from "../../../domain/model/room/room-repository.js";
import type { RoomId } from "../../../domain/model/value-types.js";
import { appendToOutbox, inTransaction, loadRow, writeState } from "./sqlite-store.js";

const KIND = "Room";

/**
 * Keeps each Room in the embedded store, and saves its state and its new events in one
 * transaction. The Actor is received opaquely (ADR-0042): the store holds one tenant, so
 * it reads none.
 */
export class SqliteRoomRepository implements RoomRepository {
  readonly #database: DatabaseSync;

  constructor(database: DatabaseSync) {
    this.#database = database;
  }

  async load(_actor: Actor, roomId: RoomId): Promise<StoredRoom | undefined> {
    const row = loadRow(this.#database, KIND, roomId);
    return row === undefined
      ? undefined
      : { state: JSON.parse(row.state) as RoomState, version: row.version };
  }

  async save(
    _actor: Actor,
    state: RoomState,
    expectedVersion: number,
    events: readonly RoomEvent[],
  ): Promise<RoomSaveResult> {
    return inTransaction<RoomSaveResult>(this.#database, () => {
      if (!writeState(this.#database, KIND, state.roomId, state, expectedVersion)) {
        return "conflict";
      }
      appendToOutbox(this.#database, KIND, events);
      return "saved";
    });
  }
}
