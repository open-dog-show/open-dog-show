// SPDX-License-Identifier: MIT

// The Fill file of the Add seat decide region, filled by hand.

import { equalsPosition, toCapacity, valid } from "../value-types.js";
import type { DecideAddSeat, SeatAdded } from "./room.js";

export const decide: DecideAddSeat = (state, command, services) => {
  const taken = state.seats.find((seat) => equalsPosition(seat.position, command.position));
  if (taken !== undefined) {
    return { rejection: { rejection: "PositionTaken", seatId: taken.seatId } };
  }
  const added: SeatAdded = {
    type: "SeatAdded",
    roomId: command.roomId,
    seatId: command.seatId,
    position: command.position,
  };
  const seats = state.seats.length + 1;
  if (seats <= state.capacity) {
    return { events: [added] };
  }
  // A seat beyond the room's capacity grows the capacity to seat it.
  const grown = valid(toCapacity(seats));
  const { price } = services.quotePrice({ capacity: grown });
  return {
    events: [added, { type: "CapacityChanged", roomId: command.roomId, capacity: grown, price }],
  };
};
