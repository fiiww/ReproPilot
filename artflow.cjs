// Real local ArtFlow UI, isolated in-memory API. No network requests forwarded.
module.exports=async(page,bug)=>{
 const path=require('node:path')
 const html=require('node:fs').readFileSync(path.join(__dirname,'../mall/mall-portal/src/main/resources/static/art/studio.html'),'utf8')
 let orders=[],held=0
 await page.addInitScript(()=>{
  sessionStorage.setItem('studioTokens','["test","a","b"]')
  sessionStorage.setItem('studioBatch','1')
 })
 await page.route('**/*',r=>{
  const url=new URL(r.request().url())
  if(url.origin!=='https://artflow.invalid')return r.abort()
  const send=json=>r.fulfill({json})
  switch(url.pathname){
   case '/':return r.fulfill({body:html,contentType:'text/html'})
   case '/studio/1/view':return send({owner:true,id:1,title:'隔离预售',state:'OPEN',accepting:true,
    total:orders.length*2,minimum:3,capacity:10,plan:{formed:false},cutoff:'测试',
    pool:{pool_id:1,reserved:held,boxesLeft:10-held,minutesLeft:120,boxes_per:1,minutes_per:10}})
   case '/flow/calendar/1':return send({settings:{minutes:480,exceptions:{}},batches:{},edf:{slots:[]},fifo:{slots:[]}})
   case '/flow/1/orders':return send(orders)
   case '/flow/1/import/shop':{
    const {orderNo,count}=r.request().postDataJSON()
    if(orderNo!=='R1'||count!==2)return r.abort()
    if(!orders.length||bug)held+=count
    orders=[{id:1,ref:orderNo,qty:count,channel:'shop',state:'DEPOSIT'}]
    return send({id:1})
   }
   default:return r.abort()
  }
 })
 await page.goto('https://artflow.invalid/')
 const wait=()=>page.waitForFunction(()=>!active && document.querySelector('#calendar'),null,{timeout:5000})
 await wait()
 return {
  async submit(){
   await page.getByLabel('渠道订单号').fill('R1')
   await page.getByLabel('渠道件数').fill('2')
   await page.getByText('导入订单',{exact:true}).click()
   await wait()
   if(!(await page.locator('#notice').innerText()).includes('已受理'))throw Error('submission failed')
  },
  async observe(){
   const left=await page.locator('.grid div').filter({hasText:'剩余包装盒'}).locator('strong').innerText()
   return [await page.locator('#result article:first-child tr:has(td)').count(),10-parseInt(left)]
  }
 }
}
