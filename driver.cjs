const {chromium}=require(process.env.REPRO_PW || 'playwright')
const path=require('node:path')
const {pathToFileURL}=require('node:url')
const readline=require('node:readline')
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true,timeout:12000})
 try{
  const page=await browser.newPage({viewport:{width:880,height:460}})
  page.setDefaultTimeout(4000)
  const target=process.argv[3]||'shop'
  const bug=process.argv[2]==='bug'
  let adapter
  if(target==='artflow')adapter=await require('./artflow.cjs')(page,bug)
  else {
   await page.route('**/*',r=>r.request().url().startsWith('file:')?r.continue():r.abort())
   await page.goto(pathToFileURL(path.join(__dirname,target==='class'?'class.html':'fixture.html')).href+(bug?'#bug':''))
  }
  let n=0
  for await(const action of readline.createInterface({input:process.stdin})){
   if(action==='stop')break
   if(++n>7||!['submit','observe'].includes(action))throw Error('invalid step')
   if(action==='submit'){
    if(adapter)await adapter.submit()
    else await page.getByRole('button',{name:target==='class'?'报名课程':'提交订单'}).click()
   }
   const state=adapter?await adapter.observe():await page.evaluate(()=>[Number(document.querySelector('#orders').textContent),Number(document.querySelector('#boxes').textContent)])
   await page.screenshot({path:n+'.png'})
   console.log(JSON.stringify(state))
  }
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

