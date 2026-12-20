// SPDX-License-Identifier: MIT

// The reference target's web entry point, written by hand: host code, never generated. It
// serves the composition root on Node's HTTP server at the port PORT names, the instance the
// integration program starts for each Journey test (ADR-0022).

import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { compose, identifyFromHeaders } from "../../src/infrastructure/di/composition-root.js";

const handle = compose(identifyFromHeaders);

/** The port served when PORT names none: the integration program always names one. */
const DEFAULT_PORT = 3000;

/** The Fetch-standard request an incoming message carries, its body read whole. */
async function requestOf(incoming: IncomingMessage): Promise<Request> {
  const headers = new Headers();
  for (const [name, value] of Object.entries(incoming.headers)) {
    for (const each of Array.isArray(value) ? value : [value ?? ""]) {
      headers.append(name, each);
    }
  }
  const chunks: Uint8Array[] = [];
  for await (const chunk of incoming) {
    chunks.push(chunk as Uint8Array);
  }
  const method = incoming.method ?? "GET";
  const bodied = method !== "GET" && method !== "HEAD";
  return new Request(`http://${incoming.headers.host ?? "localhost"}${incoming.url ?? "/"}`, {
    method,
    headers,
    body: bodied ? Buffer.concat(chunks) : null,
  });
}

/** Answers one request through the composition root; a crash it throws is a server error. */
async function serve(incoming: IncomingMessage, outgoing: ServerResponse): Promise<void> {
  try {
    const response = await handle(await requestOf(incoming));
    outgoing.writeHead(response.status, Object.fromEntries(response.headers));
    outgoing.end(Buffer.from(await response.arrayBuffer()));
  } catch {
    // A crash the composition root throws has logged its crash marker; whatever failed, the
    // caller is answered a server error, or cut off when its response had already begun.
    if (outgoing.headersSent) {
      outgoing.destroy();
    } else {
      outgoing.writeHead(500).end();
    }
  }
}

createServer((incoming, outgoing) => {
  void serve(incoming, outgoing);
}).listen(Number(process.env["PORT"] ?? DEFAULT_PORT), "127.0.0.1");
