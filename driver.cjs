const {chromium}=require(process.env.REPRO_PW || 'playwright')
const path=require('node:path')
const {pathToFileURL}=require('node:url')
const readline=require('node:readline')
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true,timeout:12000})
 try{
  const page=await browser.newPage({viewport:{width:880,height:460}})
  page.setDefaultTimeout(4000)
  await page.goto(pathToFileURL(path.join(__dirname,'fixture.html')).href+(process.argv[2]==='bug'?'#bug':''))
  let n=0
  for await(const action of readline.createInterface({input:process.stdin})){
   if(action==='stop')break
   if(++n>7||!['submit','observe'].includes(action))throw Error('invalid step')
   if(action==='submit')await page.getByRole('button',{name:'提交订单'}).click()
   const state=await page.evaluate(()=>[Number(document.querySelector('#orders').textContent),Number(document.querySelector('#boxes').textContent)])
   await page.screenshot({path:n+'.png'})
   console.log(JSON.stringify(state))
  }
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

