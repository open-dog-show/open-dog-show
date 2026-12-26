// SPDX-License-Identifier: MIT

// The Fill file of the Rank layouts service region, filled by hand.

import type { RankLayouts } from "./rank-layouts.js";

// The most seats first; a stable sort keeps layouts that seat as many in the order given.
export const service: RankLayouts = (inputs) => {
  const labels = inputs.layouts
    .toSorted((a, b) => b.positions.length - a.positions.length)
    .map((layout) => layout.label);
  return { labels };
};
