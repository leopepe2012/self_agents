import assert from "node:assert/strict";
import test from "node:test";
import { decodeJevImage } from "./image-input.js";
const png = Buffer.from([0x89,0x50,0x4e,0x47,0x0d,0x0a,0x1a,0x0a,0x00]);
const jpeg = Buffer.from([0xff,0xd8,0xff,0x00]);
test("accepts valid bounded PNG and JPEG signatures", () => {
  assert.deepEqual(decodeJevImage(png.toString("base64")), png);
  assert.deepEqual(decodeJevImage(jpeg.toString("base64")), jpeg);
});
test("rejects malformed/base64 and unauthorized references", () => {
  for (const value of ["", "foo.png", "data:image/png;base64,AA==", "@@@", "YQ"])
    assert.throws(() => decodeJevImage(value));
});
test("rejects unsupported content and size excess", () => {
  assert.throws(() => decodeJevImage(Buffer.from("GIF89a").toString("base64")));
  assert.throws(() => decodeJevImage(png.toString("base64"), 8));
});
