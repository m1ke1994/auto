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

test('horizontal overflow is measured from scrollable width, not clipped transform bounds', async()=>{
  const source=await readFile(new URL('./audit.mjs', import.meta.url),'utf8');
  // A scale/zoom hero inside an overflow:hidden stage must not count as page
  // overflow: the authoritative signal is the document's scrollable width.
  assert.match(source,/outsideOverflow=\(\)=>Math\.max\(0,root\.scrollWidth-root\.clientWidth\)/);
  assert.match(source,/horizontalOverflow=Math\.max\(0,r\.scrollWidth-r\.clientWidth\)/);
  // Candidate diagnostics still identify the real culprit, skipping clipped nodes.
  assert.match(source,/const clipped=e=>\{let n=e\.parentElement/);
  assert.match(source,/overflowX!=='visible'\|\|s\.overflowY!=='visible'/);
});
