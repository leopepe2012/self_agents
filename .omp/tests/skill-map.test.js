import { test, expect } from "bun:test";
import register from "../extensions/skill-map.ts";

test("reports a loaded map when OMP process exits successfully", async () => {
  let onStart;
  let notice;
  register({
    on: (_event, handler) => { onStart = handler; },
    exec: async () => ({ code: 0, stdout: "", stderr: "", killed: false }),
  });

  await onStart({}, { cwd: ".", ui: { notify: (message, level) => { notice = [message, level]; } } });
  expect(notice).toEqual(["Skill map loaded", "info"]);
});
