/**
 * SDK 0.7.0 Bun workaround: re-stream a response body before the SDK's
 * bufferResponse reader touches it. Remove only when upstream issue #20 is fixed
 * and an OMP+Bun regression test has passed against a newer pinned SDK.
 * Source: https://github.com/typesafe-ai/typesafe-sdk-js/issues/20
 */
export async function fetchForJevBun(input, init) {
  const response = await fetch(input, init);
  if (response.body === null) return response;
  const contentLength = Number(response.headers.get("content-length"));
  if (Number.isFinite(contentLength) && contentLength > 8_000_000)
    throw new Error("Jev response exceeds size limit");
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes.byteLength > 8_000_000) throw new Error("Jev response exceeds size limit");
  const body = new ReadableStream({
    start(controller) {
      if (bytes.byteLength) controller.enqueue(bytes);
      controller.close();
    },
  });
  return new Response(body, {
    status: response.status,
    statusText: response.statusText,
    headers: response.headers,
  });
}
