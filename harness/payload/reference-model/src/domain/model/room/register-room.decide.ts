// SPDX-License-Identifier: MIT

// The Fill file of the Register room decide region, filled by hand.

import type { DecideRegisterRoom } from "./room.js";

export const decide: DecideRegisterRoom = (command) => ({
  events: [
    {
      type: "RoomRegistered",
      roomId: command.roomId,
      buildingId: command.buildingId,
      name: command.name,
      capacity: command.capacity,
    },
  ],
});
