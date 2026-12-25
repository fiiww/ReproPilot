// Only the bundled fixture is executed. No external input or model code.
const fs = require('node:fs')
const vm = require('node:vm')
const html = fs.readFileSync(__dirname+'/fixture.html','utf8')
const nodes = {button:{},span:{}}
const orders={textContent:'0'}, boxes={textContent:'0'}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{
  orders, boxes, location:{hash:process.argv[2]==='bug'?'#bug':''},
  document:{querySelector:key=>nodes[key]}
})
require('node:readline').createInterface({input:process.stdin}).on('line',action=>{
  if(action==='stop')process.exit(0)
  if(action==='submit')nodes.button.onclick()
  console.log(JSON.stringify([Number(orders.textContent),Number(boxes.textContent)]))
})
