import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { randomUUID } from 'node:crypto';

const OUTPUT_ENV = 'PLAYWRIGHT_MCP_OUTPUT_DIR';

/** Isolate transient CLI snapshots from the repository and user evidence. */
export function createPlaywrightRuntimeLifecycle({
  env = process.env,
  tempDir = os.tmpdir(),
  uid = randomUUID(),
  pid = process.pid,
  remove = (directory) => fs.rmSync(directory, { recursive: true, force: true }),
  inspect = (directory) => fs.lstatSync(directory, { throwIfNoEntry: false }),
} = {}) {
  const outputDir = path.resolve(tempDir, 'omp-playwright-cli-' + pid + '-' + uid);
  let ownsOutputDir = false;

  function start() {
    if (ownsOutputDir || env[OUTPUT_ENV]) return;
    env[OUTPUT_ENV] = outputDir;
    ownsOutputDir = true;
  }

  function clean() {
    if (!ownsOutputDir) return;
    try {
      const entry = inspect(outputDir);
      if (entry?.isSymbolicLink()) {
        console.warn('playwright-runtime-cleanup: output path is a symlink, refusing removal');
        return;
      }
      if (entry?.isDirectory()) remove(outputDir);
    } catch (error) {
      console.warn('playwright-runtime-cleanup: could not remove transient output: ' + error.message);
    }
  }

  function shutdown() {
    clean();
    if (ownsOutputDir && env[OUTPUT_ENV] === outputDir) delete env[OUTPUT_ENV];
    ownsOutputDir = false;
  }

  return { start, clean, shutdown, outputDir };
}

/** Never clean while a subagent is still working or while the main turn continues. */
export function registerPlaywrightRuntimeLifecycle(pi, lifecycle) {
  pi.on('session_start', () => lifecycle.start());
  pi.on('agent_end', (event, ctx) => {
    if (ctx?.agent?.kind !== 'main') return;
    if (event?.willContinue || event?.awaitingAsyncWork) return;
    lifecycle.clean();
  });
  pi.on('session_shutdown', () => lifecycle.shutdown());
}

export default function playwrightRuntimeCleanup(pi) {
  registerPlaywrightRuntimeLifecycle(pi, createPlaywrightRuntimeLifecycle());
}
