import {test} from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {selectAssetAngle} from './asset-preview-angle.mjs';

for(const modern of [true,false]){
  test('asset angle verifies a fresh rendered frame; '+(modern?'reuse':'legacy reload'),async()=>{
    const browser=await chromium.launch();
    try{
      const page=await browser.newPage();
      const origin='http://studio.invalid';
      let loads=0;
      // Exercise the real DOM and animation frame without a network or DNS.
      const adapter={
        evaluate:page.evaluate.bind(page),
        waitForFunction:page.waitForFunction.bind(page),
        goto:async url=>{
          loads++;
          const parsed=new URL(url);
          assert.equal(parsed.origin,origin);
          const yaw=Number(parsed.searchParams.get('yaw'));
          await page.setContent(
            '<div data-tn-model data-tn-model-state="ready" data-tn-frames="1" data-tn-asset-preview-yaw="'+yaw+'"></div>'+
            (modern?'<script>window.__tnAssetPreviewAngle=angle=>{requestAnimationFrame(()=>{const n=document.querySelector("[data-tn-model]");n.dataset.tnFrames=String(Number(n.dataset.tnFrames)+1);n.dataset.tnAssetPreviewYaw=String(angle)});return true}</script>':''));
        }
      };
      for(const yaw of [45,135,225]){
        const result=await selectAssetAngle(adapter,origin,yaw,yaw===45);
        assert.equal(result.reused,modern&&yaw!==45);
        assert.equal(await page.locator('[data-tn-model]').getAttribute('data-tn-asset-preview-yaw'),String(yaw));
      }
      assert.equal(loads,modern?1:3);
      await assert.rejects(selectAssetAngle(adapter,origin,999,false),/Unsupported/);
    }finally{await browser.close();}
  });
}
