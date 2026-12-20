// SPDX-License-Identifier: MIT

// The Fill file of the Quote price service region, filled by hand.

import { toPrice, valid } from "../model/value-types.js";
import type { QuotePrice } from "./quote-price.js";

// What a room costs a day for each person it seats.
const PER_SEAT = 10;

export const service: QuotePrice = (inputs) => {
  const price = valid(toPrice(inputs.capacity * PER_SEAT));
  return { price };
};
