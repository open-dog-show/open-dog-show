// SPDX-License-Identifier: MIT

// The Fill file of the Book room decide region, filled by hand.

import type { DecideBookRoom } from "./booking.js";

export const decide: DecideBookRoom = (command, model) => {
  if (model.heldBy !== undefined) {
    return { rejection: { rejection: "RoomAlreadyBooked", bookingId: model.heldBy } };
  }
  return {
    events: [
      {
        type: "RoomBooked",
        bookingId: command.bookingId,
        roomId: command.roomId,
        day: command.day,
        bookedBy: command.bookedBy,
      },
    ],
  };
};
