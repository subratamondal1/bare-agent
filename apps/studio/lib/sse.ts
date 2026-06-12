import type { RunEvent } from "./graph";

export async function streamRun(
  body: unknown,
  onEvent: (event: RunEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response: Response = await fetch("/backend/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || response.body === null) {
    const detail: string = await response.text().catch(() => "");
    throw new Error(`run failed (${response.status}): ${detail.slice(0, 300)}`);
  }

  const reader: ReadableStreamDefaultReader<Uint8Array> = response.body.getReader();
  const decoder: TextDecoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary: number = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const frame: string = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      boundary = buffer.indexOf("\n\n");

      let kind = "";
      let data = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event: ")) kind = line.slice(7).trim();
        else if (line.startsWith("data: ")) data = line.slice(6);
      }
      if (kind && data) {
        onEvent({ kind, data: JSON.parse(data) } as RunEvent);
      }
    }
  }
}
