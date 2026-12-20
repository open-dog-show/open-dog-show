// SPDX-License-Identifier: MIT

// The Fill file of the Change capacity decide region, filled by hand.

import type { DecideChangeCapacity } from "./room.js";

export const decide: DecideChangeCapacity = (state, command, services) => {
  if (command.capacity === state.capacity) {
    return { rejection: { rejection: "CapacityUnchanged", capacity: command.capacity } };
  }
  const { price } = services.quotePrice({ capacity: command.capacity });
  return {
    events: [
      { type: "CapacityChanged", roomId: command.roomId, capacity: command.capacity, price },
    ],
  };
};
