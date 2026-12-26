const {chromium}=require(process.env.REPRO_PW||'playwright')
const assert=require('node:assert/strict')
async function test(){
 const browser=await chromium.launch()
 try{
  const page=await browser.newPage({viewport:{width:1280,height:820}})
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.setDefaultTimeout(9000)
  await page.goto('http://127.0.0.1:'+process.argv[2])
  await page.fill('#key',process.env.RP_TEST_TOKEN)
  await page.click('#enter')
  await page.click('#example')
  await page.locator('#rows tr').nth(4).waitFor()
  assert.equal(await page.locator('#rows tr').count(),5)
  await page.screenshot({path:'runs/workbench.png',fullPage:true})
  await page.locator('#rows button').first().click()
  await page.fill('#note','灰度发布前核对')
  await page.click('#save')
  await page.locator('#notes article').waitFor()
  await page.click('[data-tab="compare"]')
  await page.click('#launch')
  await page.click('#go')
  await page.getByText('完成',{exact:true}).waitFor()
  await page.click('[data-tab="compare"]')
  await page.click('#importBtn')
  const data=await page.evaluate(async()=> (await fetch('/api/demo',{headers:{Authorization:'Bearer '+token}})).json())
  for(const side of ['a','b']){
    await page.setInputFiles('#'+side,{name:side+'.jsonl',mimeType:'text/plain',buffer:Buffer.from(data[side].map(r=>JSON.stringify(r)).join('\n'))})
  }
  await page.click('#submit')
  await page.locator('#upload').waitFor({state:'hidden'})
  assert.equal(await page.locator('#suites option').count(),2)
  assert.deepEqual(errors,[])
  console.log('PASS login, demo, review, job, progress, JSONL')
 }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
