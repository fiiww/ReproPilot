// Runs against the local ArtFlow teaching server only.
const {chromium}=require(process.env.REPRO_PW||'playwright')
const crypto=require('node:crypto')
const origin='http://127.0.0.1:8085'
async function run(){
 const plans=JSON.parse(process.argv[3])
 if(!Array.isArray(plans)||plans.length<2||plans.length>6||
    !plans.every(e=>Array.isArray(e)&&e.length===3&&['shop','live'].includes(e[0])&&
      Number.isInteger(e[1])&&e[1]>0&&e[1]<=8&&typeof e[2]==='boolean'))throw Error('invalid plan')
 const browser=await chromium.launch({headless:true,channel:process.env.REPRO_BROWSER==='msedge'?'msedge':undefined})
 try{
  const context=await browser.newContext({serviceWorkers:'block',viewport:{width:1280,height:900}})
  const p=await context.newPage()
  p.setDefaultTimeout(12000)
  let batch,expected,receipt
  const ref='RP'+crypto.randomUUID().slice(0,8)
  await context.route('**/*',async route=>{
   const req=route.request(), u=new URL(req.url())
   if(u.origin!==origin)return route.abort()
   if(req.method()==='GET')return route.continue()
   if(req.method()!=='POST')return route.abort()
   if(/^\/studio\/\d+\/view$/.test(u.pathname))return route.continue()
   if(!batch&&['/sso/register','/sso/login','/studio/shared'].includes(u.pathname))return route.continue()
   if(!expected||receipt||u.pathname!=='/flow/'+batch+'/import/'+expected.channel)return route.abort()
   const body=req.postDataJSON()
   const [id,n]=expected.channel==='shop'?[body.orderNo,body.count]:[body.tradeId,body.units]
   if(id!==ref||n!==expected.qty)return route.abort()
   receipt={status:null,dropped:expected.drop}
   const response=await route.fetch({maxRedirects:0,maxRetries:0,timeout:10000})
   receipt.status=response.status()
   if(expected.drop)return route.abort('failed')
   return route.fulfill({response})
  })
  const click=async locator=>{
   await locator.click()
   await p.waitForFunction(()=>!active)
  }
  const res=await p.goto(origin+'/art/studio.html')
  const digest=crypto.createHash('sha256').update(await res.body()).digest('hex')
  if(digest!==process.argv[2])throw Error('deployed UI differs from workspace')
  await click(p.locator('#demo'))
  await p.check('#share')
  await p.fill('#title','ReproPilot '+ref)
  if(await p.inputValue('#poolId'))throw Error('expected new pool')
  await click(p.locator('#create'))
  batch=Number(await p.inputValue('#batch'))
  if(!Number.isSafeInteger(batch)||batch<1)throw Error('batch creation failed')
  let view=null
  const refresh=async()=>{
   const pending=p.waitForResponse(r=>new URL(r.url()).pathname==='/studio/'+batch+'/view')
   await click(p.locator('#view'))
   const data=await (await pending).json()
   if(Number(data.id)!==batch||!data.pool)throw Error('missing pool')
   view=[data.pool.boxesLeft,data.pool.minutesLeft]
  }
  await refresh()
  const snapshot=async i=>{
   if(process.argv[4]==='display'&&(i===2||i==='recheck')){
    await p.locator('.grid div').filter({hasText:'剩余包装盒'}).locator('strong')
      .evaluate(el=>{el.textContent=(parseInt(el.textContent)-2)+' 个'})
   }
   const left=async name=>parseInt(await p.locator('.grid div').filter({hasText:name}).locator('strong').innerText())
   const rows=await p.locator('#result tr').filter({hasText:ref}).count()
   const boxes=await left('剩余包装盒'),minutes=await left('剩余工时')
   await p.screenshot({path:i+'.png',fullPage:true})
   console.log(JSON.stringify({batch,ref,rows,boxes,minutes,receipt,view}))
  }
  await snapshot(0)
  let i=0

  for await(const line of require('node:readline').createInterface({input:process.stdin})){
   if(line==='probe'){
    expected=null
    await refresh()
    await snapshot('probe-'+i)
    continue
   }
   if(line==='recheck'){
    expected=null
    await refresh()
    await snapshot('recheck')
    break
   }
   if(line!=='next'||i>=plans.length)break
   const [channel,qty,drop]=plans[i++]
   expected={channel,qty,drop:drop||(i===1&&process.argv[4]==='lost')}
   receipt=null
   const field=p.getByLabel('渠道订单号')
   await field.locator('..').locator('select').selectOption(channel)
   await field.fill(ref)
   await p.getByLabel('渠道件数').fill(String(qty))
   await click(p.getByRole('button',{name:'导入订单',exact:true}))
   expected=null
   if(!receipt)throw Error('import did not reach server')
   await p.screenshot({path:i+'-response.png',fullPage:true})
   await refresh()
   await snapshot(i)
  }
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.name,e.message.split('\n')[0]);process.exitCode=1})
