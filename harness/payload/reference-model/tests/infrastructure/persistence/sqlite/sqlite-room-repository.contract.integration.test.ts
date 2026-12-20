// SPDX-License-Identifier: MIT

// The Room repository Contract's real half, written by hand beside the adapter it runs
// against: the integration suite's, never the unit suite's (ADR-0021).

import type { RoomEvent } from "../../../../src/domain/model/room/room.js";
import { SqliteRoomRepository } from "../../../../src/infrastructure/persistence/sqlite/sqlite-room-repository.js";
import {
  openStore,
  readOutbox,
} from "../../../../src/infrastructure/persistence/sqlite/sqlite-store.js";
import {
  roomRepositoryContract,
  roomRepositoryFailedSaveContract,
} from "../../../domain/model/room/room-repository.contract.js";

function open() {
  const database = openStore();
  return Promise.resolve({
    repository: new SqliteRoomRepository(database),
    outbox: () => Promise.resolve(readOutbox(database, "Room") as RoomEvent[]),
    // Every later outbox append fails, after the save has written the state.
    failOutboxAppends: () => {
      database.exec(
        "CREATE TRIGGER refuse_appends BEFORE INSERT ON outbox" +
          " BEGIN SELECT RAISE(ABORT, 'the outbox refuses the append'); END",
      );
      return Promise.resolve();
    },
  });
}

roomRepositoryContract(open);
roomRepositoryFailedSaveContract(open);
