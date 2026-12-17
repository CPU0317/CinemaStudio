const assert=require('node:assert'),fs=require('node:fs'),vm=require('node:vm')
const html=fs.readFileSync(__dirname+'/Studio.html','utf8'),els={}
for(const [,id] of html.matchAll(/id="(.*?)"/g))els[id]={parentNode:{textContent:id},style:{},value:'',validity:{valid:true}}
for(const [,id,val] of html.matchAll(/id="(\w+)" type="number"[^>]*value="(\d+)"/g))els[id].value=val
let js=html.split('<script>')[1].split('</script>')[0]
vm.runInNewContext(js.replace('PC_DATA_HERE',Buffer.from(JSON.stringify({gpu:['RTX 3060, 12288, 9100, 555']})).toString('base64')),{document:{getElementById:id=>els[id]},TextDecoder,atob})
assert(els.pc.textContent.includes('RTX 3060'))
assert.equal(els.total.textContent,'24.9시간')
els.mins.value='30';els.mins.oninput();assert(els.state.textContent.includes('초과'))
els.clip.value='';els.clip.oninput();assert(els.result.hidden)
els.clip.value='5';els.elapsed.value='30';els.kept.value='3';els.use.onclick();assert.equal(els.total.textContent,'60.0시간')
console.log('PASS')
