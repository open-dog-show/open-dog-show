// SPDX-License-Identifier: MIT

// The real adapters' embedded store, written by hand: residue, never generated (ADR-0033).

import { DatabaseSync } from "node:sqlite";

/** An aggregate's state and version as the store holds them, the state not yet read back. */
export type StoredRow = { readonly state: string; readonly version: number };

/**
 * Opens the context's store, in memory, so it needs no external service: every
 * aggregate's state and version, keyed by its kind and identity, and the outbox,
 * every event saved in the order it was saved.
 */
export function openStore(): DatabaseSync {
  const database = new DatabaseSync(":memory:");
  database.exec(
    "CREATE TABLE aggregates (kind TEXT NOT NULL, id TEXT NOT NULL, state TEXT NOT NULL," +
      " version INTEGER NOT NULL, PRIMARY KEY (kind, id));" +
      " CREATE TABLE outbox (position INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL," +
      " event TEXT NOT NULL);",
  );
  return database;
}

/** Runs `work` as one transaction: committed when it returns, rolled back when it throws. */
export function inTransaction<T>(database: DatabaseSync, work: () => T): T {
  database.exec("BEGIN IMMEDIATE");
  try {
    const done = work();
    database.exec("COMMIT");
    return done;
  } catch (error) {
    database.exec("ROLLBACK");
    throw error;
  }
}

/** Reads an aggregate's state and version, or undefined when none of that kind and identity is held. */
export function loadRow(database: DatabaseSync, kind: string, id: string): StoredRow | undefined {
  const row = database
    .prepare("SELECT state, version FROM aggregates WHERE kind = ? AND id = ?")
    .get(kind, id);
  return row === undefined ? undefined : { state: String(row.state), version: Number(row.version) };
}

/**
 * Writes an aggregate's state at the version after `expectedVersion`, only while the store
 * still holds it at `expectedVersion`: none held at all for 0. Whether it wrote.
 */
export function writeState(
  database: DatabaseSync,
  kind: string,
  id: string,
  state: unknown,
  expectedVersion: number,
): boolean {
  const json = JSON.stringify(state);
  const written =
    expectedVersion === 0
      ? database
          .prepare(
            "INSERT INTO aggregates (kind, id, state, version) VALUES (?, ?, ?, 1)" +
              " ON CONFLICT (kind, id) DO NOTHING",
          )
          .run(kind, id, json)
      : database
          .prepare(
            "UPDATE aggregates SET state = ?, version = version + 1" +
              " WHERE kind = ? AND id = ? AND version = ?",
          )
          .run(json, kind, id, expectedVersion);
  return Number(written.changes) === 1;
}

/** Appends each event to the outbox, in order. */
export function appendToOutbox(
  database: DatabaseSync,
  kind: string,
  events: readonly unknown[],
): void {
  const append = database.prepare("INSERT INTO outbox (kind, event) VALUES (?, ?)");
  for (const event of events) {
    append.run(kind, JSON.stringify(event));
  }
}

/** Reads every event of one aggregate kind in the outbox, oldest first, as JSON values. */
export function readOutbox(database: DatabaseSync, kind: string): unknown[] {
  const rows = database
    .prepare("SELECT event FROM outbox WHERE kind = ? ORDER BY position")
    .all(kind);
  return rows.map((row) => JSON.parse(String(row.event)) as unknown);
}
