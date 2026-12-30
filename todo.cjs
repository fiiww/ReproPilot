// Only serve the verified local TodoMVC distribution, never the user's browser profile.
const {chromium}=require(process.env.REPRO_PW||'playwright')
const path=require('node:path')
const origin='https://todo.invalid'
const titles={A:'Draft release notes',B:'Review pull request',C:'Review revised patch'}
async function run(){
 const browser=await chromium.launch({headless:true,channel:process.env.REPRO_BROWSER==='msedge'?'msedge':undefined})
 try{
  const context=await browser.newContext({serviceWorkers:'block',viewport:{width:960,height:740}})
  const page=await context.newPage()
  page.setDefaultTimeout(4500)
  await context.route('**/*',r=>{
   const url=new URL(r.request().url())
   const file=url.pathname.slice(1)||'index.html'
   if(url.origin!==origin||!['index.html','base.css','index.css','js/director.js','js/bundle.js'].includes(file))return r.abort()
   return r.fulfill({path:path.join(process.argv[2],file)})
  })
  await page.goto(origin+'/')
  const field=page.locator('.new-todo')
  await field.waitFor()
  let n=0
  for await(const action of require('node:readline').createInterface({input:process.stdin})){
   if(++n>15)throw Error('limit')
   const [op,key]=action.split(':')
   const item=()=>page.locator('.todo-list li').filter({has:page.getByText(titles[key],{exact:true})})
   if(op==='add'){
    await field.fill(titles[key]); await field.press('Enter')
   }else if(op==='toggle')await item().locator('.toggle').click()
   else if(op==='edit'){
    const row=item()
    await row.locator('label').dblclick()
    const edit=page.locator('li.editing .edit')
    await edit.fill(titles.C);await edit.press('Enter')
   }else if(op==='filter'){
    await page.getByRole('link',{name:key,exact:true}).click()
    await page.locator('.filters .selected').filter({hasText:key}).waitFor()
   }else if(op==='clear'){
    await page.locator('.clear-completed').click()
    if(process.argv[3]==='loss')await page.evaluate(()=>localStorage.setItem('react-todos','[]'))
   }else if(op==='reload'){
    await page.reload();await field.waitFor()
   }else if(op!=='inspect')throw Error('invalid action')
   const state=await page.evaluate(()=>({
     filter:document.querySelector('.filters .selected')?.textContent||'All',
     visible:Array.from(document.querySelectorAll('.todo-list li'),li=>[li.querySelector('label').innerText,li.querySelector('.toggle').checked]),
     saved:JSON.parse(localStorage.getItem('react-todos')||'[]').map(t=>[t.title,t.completed])
   }))
   await page.screenshot({path:n+'.png'})
   console.log(JSON.stringify(state))
  }
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})
