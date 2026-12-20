# Step 6: Branches

Take each open Hot spot of kind `branch` in turn, in the order the path meets them. For each one:

1. Ask the human whether the branch belongs to this feature. If it does not, it is a capability outside the feature (STORM-IDIOM.md, "A capability outside the feature"): resolve the Hot spot with that answer.
2. Explore it with the questions of steps 2 to 5, each read again from its file: the branch's events to the stable state it ends in, their sources, the read models its decisions need, and the aggregates it touches. A branch reuses the board's elements wherever it can.
3. A new branch found on the way is parked as a `branch` Hot spot, and taken after this one.
4. Resolve the Hot spot: delete its entry with a `Hot-spot-resolved:` trailer on the batch that finishes it, the answer naming what the branch added.

Lay the board out with the baseline path first: a branch's events come after the path's in each list they join.

Commit each batch with `Storm-step: 6 branches`. With no branch parked, make one empty commit.

**Leave when** no `branch` Hot spot is open.
