// Process-local, numeric routing receipts. No bodies, headers, IDs or URLs on disk.
import { subscribe } from "node:diagnostics_channel";
import { appendFileSync } from "node:fs";

const file = process.env.S8293_ROUTES;
if (!file) throw new Error("Missing route destination");
subscribe("http.client.response.finish", ({request, response}) => {
  const socket = response.socket ?? request.socket;
  const port = socket?.remoteAddress === "127.0.0.1" ? socket.remotePort : 0;
  let kind = "other";
  if (request.method === "POST") {
    if (/^\/api\/banquets\/[0-9]+\/commands(?:\?|$)/.test(request.path)) kind = "command";
    else if (/^\/api\/banquets\/establishments\/[0-9]+\/templates(?:\?|$)/.test(request.path)) kind = "template";
    else if (request.path === "/api/auth/login") kind = "login";
  }
  appendFileSync(file, JSON.stringify([port, kind, response.statusCode]) + "\n");
  if (process.env.S8307_CHANNEL === "1") {
    const methods = ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"];
    const method = methods.includes(request.method) ? request.method : "other";
    appendFileSync(file + ".methods", JSON.stringify([port, method, response.statusCode]) + "\n");
  }
});
