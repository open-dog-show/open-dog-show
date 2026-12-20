// SPDX-License-Identifier: MIT

// The Fill file of the Name validate region, filled by hand.

import type { ValidateName } from "./value-types.js";

export const validate: ValidateName = (value) =>
  value.trim() === "" ? "must not be blank" : undefined;
