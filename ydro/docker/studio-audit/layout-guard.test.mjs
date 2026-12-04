import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {chromium} from 'playwright';

test('trusted responsive layout prevents scaled figures from expanding page; preserves scenes',async()=>{
  const css=await readFile('/motion/tn-layout.css','utf8');
  const browser=await chromium.launch();
  try{
    const page=await browser.newPage({viewport:{width:834,height:1112}});
    await page.setContent('<style>*{box-sizing:border-box}body{margin:0}section{width:100%;margin-bottom:20px}.about-media,.projects-media{margin:0;width:100%;height:100px;transform:scale(1.03)}.inner{width:80%;height:40px;transform:scale(1.01)}.protected{margin:0;width:100px;height:50px;transform:scale(1.03)}.form{display:flex}.form input{width:950px;min-width:950px}</style><main><section data-tn-section="home"><figure class="protected">Hero</figure></section><section data-tn-section="about"><figure class="about-media"><div class="inner">Photo</div></figure></section><section data-tn-section="projects"><figure class="projects-media">Project</figure><div data-tn-carousel><figure class="protected">Carousel</figure></div><div data-tn-story><figure class="protected">Story</figure></div></section><section data-tn-section="contacts"><form class="form"><input value="test"></form></section></main>');
    const read=()=>page.evaluate(()=>({overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth,figures:[...document.querySelectorAll('.about-media,.projects-media')].map(e=>({left:e.getBoundingClientRect().left,right:e.getBoundingClientRect().right,transform:getComputedStyle(e).transform})),protected:[...document.querySelectorAll('.protected,.inner')].map(e=>getComputedStyle(e).transform),rootOverflow:getComputedStyle(document.documentElement).overflowX}));
    const before=await read();
    assert.ok(before.overflow>2);
    await page.addStyleTag({content:css});
    for(const [width,height] of [[320,568],[390,844],[844,390],[768,1024],[834,1112],[1024,768],[1180,820],[1366,1024]]){
      await page.setViewportSize({width,height});
      const s=await read();
      assert.equal(s.overflow,0,JSON.stringify({width,height,s}));
      assert.ok(s.figures.every(f=>f.transform==='none'&&f.left>=-.01&&f.right<=width+.01));
      assert.deepEqual(s.protected,before.protected);
      assert.equal(s.rootOverflow,before.rootOverflow);
    }
    await page.setViewportSize({width:1440,height:900});
    assert.equal((await read()).figures[0].transform,before.figures[0].transform);
    await page.setViewportSize({width:834,height:1112});
    await page.locator('.projects-media').evaluate(e=>{e.style.position='relative';e.style.left='50px'});
    assert.ok((await read()).overflow>2,'real remaining overflow must not be hidden');
  }finally{await browser.close();}
});
