import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {offeringSectionIds,distinctOfferingCount} from './service-cards.mjs';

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

test('scroll motion audit samples animated child layers and semantic reveal nodes', async()=>{
  const source=await readFile(new URL('./audit.mjs', import.meta.url),'utf8');
  assert.match(source,/querySelectorAll\('\[data-tn-motion\], \[data-tn-motion\] \*, \.motion'\)/);
  assert.match(source,/n\.indexOf\(e\)===i/);
  assert.match(source,/technical repair/);
});

test('visual quality gate rejects hidden content, broken images and empty viewport sections',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 const cards=await readFile(new URL('./service-cards.mjs',import.meta.url),'utf8');
 assert.match(cards,/hiddenContent/);
 assert.match(cards,/brokenImages/);
 assert.match(cards,/emptySpace/);
 assert.match(cards,/data-tn-slide/);
 assert.match(cards,/data-tn-story-chapter/);
 assert.match(source,/checks\.visualQuality=sections\.every/);
 assert.match(source,/check==='visualQuality'\?sections\.filter/);
});

test('service cards can live in a separate collection or catalog without weakening the threshold', async()=>{
  const section=(id,hasCards,marker=id)=>({id,getAttribute:()=>marker,querySelector:()=>hasCards?{}:null});
  assert.deepEqual(offeringSectionIds([section('services',false),section('collection',true),section('catalog',true),section('collection',true),section('bad id',true),section('wrong',true,'other')]),['collection','catalog']);
  const rows=[{id:'collection',cardTexts:['Espresso','Filter','Desserts','Atmosphere']}];
  assert.equal(distinctOfferingCount(rows),4);
  assert.equal(distinctOfferingCount([{id:'services',cardTexts:['One','Two']},{id:'catalog',cardTexts:['One','Two']}]),2);
  assert.equal(distinctOfferingCount([]),0);
  const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
  assert.match(source,/evaluateAll\(offeringSectionIds\)/);
  assert.match(source,/section\.evaluate\(inspectSection,id\)/);
  assert.match(source,/checks\.serviceCards=distinctServiceCards>=3/);
  assert.match(source,/if\(isRequired\)await capture/);
  assert.match(source,/if\(isPlanned\)sections\.push\(row\)/);
});

test('commercial browser audit probes every accepted section without changing legacy screenshot count',async()=>{
  const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
  assert.match(source,/commercialContract\?\.sections\|\|required/);
  assert.match(source,/new Set\(\[\.\.\.required,\.\.\.planned,\.\.\.offeringIds\]\)/);
  assert.match(source,/if\(isPlanned\)sections\.push\(\{id,exists:false\}\)/);
  assert.match(source,/Missing trusted carousel/);
  assert.match(source,/if\(isRequired\)await capture/);
});

test('tablet failures include element and semantic section diagnostics',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/return \{overflow,overflowCandidates:candidates/);
 assert.match(source,/section:e\.closest\('\[data-tn-section\]'\)/);
 // Verify the actual diagnostic branch, independently of ternary ordering.
 const expression=source.match(/^\s*reason:(.+),$/m)?.[1];
 assert.ok(expression,'diagnostic reason expression missing');
 const reason=new Function('check','tabletFilm','sceneDiagnostics','return ('+expression+')');
 const tablet={overflow:22,overflowCandidates:[{section:'contacts',excess:22}]};
 const carousels=[{ok:false,index:0},{ok:true,index:1}],stories=[{ok:false,index:0}];
 const scenes={carousels,stories};
 assert.deepEqual(reason('tabletFilm',tablet,scenes),tablet);
 assert.deepEqual(reason('carouselControls',tablet,scenes),[carousels[0]]);
 assert.deepEqual(reason('carouselRuntime',tablet,scenes),[carousels[0]]);
 assert.deepEqual(reason('storyProgress',tablet,scenes),stories);
 assert.match(source,/'compact-product':150/);
});

test('directed tablet film covers three tablet sizes and reports a failing sample',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 for(const size of ['width:768,height:1024','width:834,height:1112','width:1024,height:768'])assert.ok(source.includes(size));
 assert.match(source,/tabletSamples\.find\(t=>t\.overflow>2/);
});

test('scene interaction audit waits for actual state and geometry rather than fixed sleeps',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/const sceneWait=\{timeout:12000,polling:100\}/);
 assert.match(source,/await waitSlide\(1\)/);
 assert.match(source,/await waitSlide\(0\)/);
 assert.match(source,/Number\(node.dataset.tnActive\)!==index/);
 assert.match(source,/track.scrollLeft>5&&/);
 assert.match(source,/await waitChapter\(count-1\)/);
 assert.match(source,/centers\[index\]<=Math.min/);
 assert.match(source,/details.after=await snapshot\(\).catch/);
 assert.doesNotMatch(source,/await page.waitForTimeout\(250\);\s*const (first|last)=await story/);
 assert.match(source,/check==='storyProgress'\?sceneDiagnostics.stories.filter/);
});

test('editorial film audits visible copy and captions against projected model geometry',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/checks.heroEditorialLayout=filmSamples.length===10/);
 assert.match(source,/liveCopy.every\(b=>!overlap\(b,modelBox\)\)/);
 assert.match(source,/liveCaptions.every\(c=>!overlap\(c,modelBox\)/);
 assert.match(source,/bounds\[0\]>=zone\[0\]-.005/);
 assert.match(source,/coverageOf\(middle\)-coverageOf\(first\)>=.17/);
});

test('editorial failures report the exact overlap and projected bounds',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 for(const reason of ['model-outside-zone','invalid-scale','copy-model-overlap','caption-model-overlap','caption-copy-overlap'])assert.ok(source.includes(reason));
 assert.match(source,/const editorialOk=editorialIssues.length===0/);
 assert.match(source,/EDITORIAL_DIAGNOSTICS:/);
 assert.match(source,/model:s.editorialModelBox,copy:s.editorialLiveCopy/);
});

test('premium macro frames require actual crop geometry, depth and text safety',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/const macroValid=premiumCrop&&insideZone&&!depthClipped/);
 assert.match(source,/s.macroValid&&s.editorialOk&&s.coverage<=1.56/);
 assert.match(source,/middle.coverage>=Math.max\(first.coverage,last.coverage\)\*1.30/);
 assert.match(source,/fontSize>=28/);
 assert.match(source,/innerWidth>=1200&&innerHeight>=700/);
});

test('premium contract must activate the new renderer and retain ordinary crop restrictions',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/const premiumFilm=premiumContract&&first.direction==='compact-product'/);
 assert.match(source,/filmSamples.every\(s=>s.premium&&validFraming\(s\)&&s.editorialOk\)/);
 assert.match(source,/host.dataset.tnModelDepthClipped!=='false'/);
 assert.match(source,/middle.coverage>=Math.min\(1.45,middle.premiumMaxHeight\*\.98\)/);
 const expression=source.match(/const validFraming=(.+);/)[1];
 const valid=new Function('coverageOf','return '+expression)(s=>s.coverage/s.editorialScale);
 assert.equal(valid({coverage:.78,editorialScale:1.3,framed:true,clipped:false}),true);
 assert.equal(valid({coverage:1.45,editorialScale:1.8,framed:false,clipped:true,macroValid:true,editorialOk:true}),true);
 assert.equal(valid({coverage:1.45,editorialScale:1.8,framed:false,clipped:true,macroValid:false,editorialOk:true}),false);
 assert.equal(valid({coverage:1.45,editorialScale:1.8,framed:false,clipped:true,macroValid:true,editorialOk:false}),false);
 assert.equal(valid({coverage:1.8,editorialScale:2,framed:false,clipped:true,macroValid:true,editorialOk:true}),false);
});

test('director contract validates actual runtime, bounded scan, reversible focus and safe projection',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/checks.heroDirectorPlan=filmSamples.length===10/);
 assert.match(source,/s.directorParts<=256/);
 assert.match(source,/middle.directorWeight>=.99/);
 assert.match(source,/reverse.directorFocus===quarter.directorFocus/);
 assert.match(source,/directorScreen\[0\]>=zone\[0\]-.005/);
 assert.match(source,/DIRECTOR_DIAGNOSTICS:/);
 assert.match(source,/check==='heroDirectorPlan'\?filmSamples.map/);
});

test('fast diagnostics cannot certify or publish a site and target the four known Hero checks',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/const capture=diagnosticOnly\?async\(\)=>\{\}:realCapture/);
 assert.match(source,/if\(diagnosticOnly\)\{report.passed=false;report.screenshotsComplete=false\}/);
 assert.match(source,/diagnosticOnly\?'\/report\/diagnostic-report.json':'\/report\/quality-report.json'/);
 assert.match(source,/if\(targetedHero\)\{/);
 assert.match(source,/heroFraming:heroFramingValid\(heroFraming,name\)/);
 assert.match(source,/checks.heroFraming=heroFramingValid\(heroFraming,name\)/);
 assert.match(source,/checks.heroCaptions=heroCaptionsValid\(beats,reverse,quarter,editorialFilm\)/);
 assert.match(source,/const captionsOk=heroCaptionsValid\(beats,reverse,quarter,editorialFilm\)/);
});

test('story visual repair reports section, exact visual and chapter geometry',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/chapterDetails=chapters.slice\(0,5\)/);
 assert.match(source,/scrollHeight:node.scrollHeight,clientHeight:node.clientHeight/);
 assert.match(source,/check==='storyVisuals'\?storyVisualLayouts.filter\(s=>!s.ok\)/);
});

test('realistic photography contract checks actual gallery and story img geometry',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/tn-photo-contract\.json/);
 assert.match(source,/checks\.photographicCoverage=photoCoverage\.ok/);
 assert.match(source,/img\.complete&&!img\.naturalWidth/);
 assert.match(source,/url\.origin!==location\.origin/);
 assert.match(source,/check==='photographicCoverage'\?photoCoverage/);
});

test('photographic coverage rejects repeated large outlines in non-gallery carousels',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 assert.match(source,/placeholderCarousels.length===0/);
 assert.match(source,/section.querySelectorAll\('\[data-tn-carousel\]'\)/);
 assert.match(source,/repeated-large-svg-without-photo/);
 assert.match(source,/items.length>=2/);
});

test('trusted navigation audits phone and tablet sizes and cannot accept a missing mobile toggle',async()=>{
 const source=await readFile(new URL('./audit.mjs',import.meta.url),'utf8');
 for(const size of ['width:320,height:568','width:844,height:390','width:834,height:1112','width:1366,height:1024'])assert.ok(source.includes(size));
 assert.match(source,/else\{menuOperable=false;\}/);
 assert.match(source,/checks\.responsiveNavigation=responsiveNavigation\.length>0&&responsiveNavigation\.every\(x=>x\.ok\)/);
});
