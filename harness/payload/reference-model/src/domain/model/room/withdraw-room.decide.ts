// SPDX-License-Identifier: MIT

// The Fill file of the Withdraw room decide region, filled by hand.

import type { DecideWithdrawRoom } from "./room.js";

export const decide: DecideWithdrawRoom = (_state, command) => ({
  events: [{ type: "RoomWithdrawn", roomId: command.roomId }],
});
