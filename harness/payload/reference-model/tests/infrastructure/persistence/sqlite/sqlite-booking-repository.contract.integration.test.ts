// SPDX-License-Identifier: MIT

// The Booking repository Contract's real half, written by hand beside the adapter it runs
// against: the integration suite's, never the unit suite's (ADR-0021).

import type { BookingEvent } from "../../../../src/domain/model/booking/booking.js";
import { SqliteBookingRepository } from "../../../../src/infrastructure/persistence/sqlite/sqlite-booking-repository.js";
import {
  openStore,
  readOutbox,
} from "../../../../src/infrastructure/persistence/sqlite/sqlite-store.js";
import {
  bookingRepositoryContract,
  bookingRepositoryFailedSaveContract,
} from "../../../domain/model/booking/booking-repository.contract.js";

function open() {
  const database = openStore();
  return Promise.resolve({
    repository: new SqliteBookingRepository(database),
    outbox: () => Promise.resolve(readOutbox(database, "Booking") as BookingEvent[]),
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

bookingRepositoryContract(open);
bookingRepositoryFailedSaveContract(open);
