// SPDX-License-Identifier: MIT

// The Fill file of the Falls on a weekday service region, filled by hand.

import { toWeekday, valid } from "../model/value-types.js";
import type { FallsOnAWeekday } from "./falls-on-a-weekday.js";

// Sunday and Saturday, as the calendar numbers the days of the week from Sunday.
const WEEKEND: readonly number[] = [0, 6];

export const service: FallsOnAWeekday = (inputs) => {
  const day = new Date(`${inputs.day}T00:00:00Z`).getUTCDay();
  return { weekday: valid(toWeekday(!WEEKEND.includes(day))) };
};
