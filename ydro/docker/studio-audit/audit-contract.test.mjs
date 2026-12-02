import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

test('carousel audit uses bounded readiness retry and actionable button diagnostics', async()=>{
  const source=await readFile(new URL('./audit.mjs', import.meta.url),'utf8');
  assert.match(source,/waitButtonReady/);
  assert.match(source,/targeted-readiness-retry/);
  assert.match(source,/buttonState/);
  assert.match(source,/elementFromPoint/);
  assert.doesNotMatch(source,/click\(\{\s*force\s*:\s*true/);
  assert.equal((source.match(/targeted-readiness-retry/g)||[]).length,1);
});

test('browser preflight waits for CinemaModel terminal state', async()=>{
  const source=await readFile(new URL('./preflight.mjs', import.meta.url),'utf8');
  assert.match(source,/waitForFunction/);
  assert.match(source,/tnModelState/);
  assert.match(source,/15000/);
  assert.doesNotMatch(source,/waitForTimeout\(500\)/);
});
