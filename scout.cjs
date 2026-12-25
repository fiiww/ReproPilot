// Local, trusted test HTML only. No remote navigation or arbitrary commands.
const {chromium}=require(process.env.REPRO_PW||'playwright')
const fs=require('node:fs')
const lines=require('node:readline')
async function run(){
 const browser=await chromium.launch({channel:process.env.REPRO_BROWSER==='msedge'?'msedge':undefined})
 try{
  const context=await browser.newContext({serviceWorkers:'block',acceptDownloads:false,viewport:{width:920,height:600}})
  const page=await context.newPage()
  page.setDefaultTimeout(4000)
  const url='https://preview.invalid/?layout='+encodeURIComponent(process.argv[3])+(process.argv[4]==='bug'?'&bug':'')
  const html=fs.readFileSync(process.argv[2],'utf8')
  let loaded=false
  await context.route('**/*',r=>{
   if(!loaded&&r.request().url()===url){
    loaded=true
    return r.fulfill({body:html,contentType:'text/html; charset=utf-8',headers:{
     'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-src 'none'"
    }})
   }
   return r.abort()
  })
  await page.goto(url)
  let i=0
  const buttons=page.getByRole('button')
  async function snapshot(){
   if(page.url()!==url||context.pages().length!==1)throw Error('navigation')
   const state=await page.locator('dt').evaluateAll(nodes=>nodes.filter(n=>n.getClientRects().length).map(n=>[n.innerText.trim(),n.nextElementSibling?.innerText?.trim()]))
   const choices=await buttons.evaluateAll(nodes=>nodes.filter(n=>!n.disabled&&n.getClientRects().length).map(n=>n.innerText.trim()))
   await page.screenshot({path:i+'.png'})
   console.log(JSON.stringify({choices,state}))
   return choices
  }
  let choices=await snapshot()
  for await(const line of lines.createInterface({input:process.stdin})){
   if(++i>10)throw Error('budget')
   const name=JSON.parse(line)
   if(!choices.includes(name))throw Error('invalid choice')
   const button=page.getByRole('button',{name,exact:true})
   if(await button.count()!==1)throw Error('ambiguous')
   await button.click()
   choices=await snapshot()
  }
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
