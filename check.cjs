const assert=require('node:assert'),fs=require('node:fs'),vm=require('node:vm')
const html=fs.readFileSync(__dirname+'/Studio.html','utf8'),els={}
for(const [,id] of html.matchAll(/id="(.*?)"/g))els[id]={removeAttribute(k){delete this[k]},parentNode:{textContent:id},style:{},value:'',validity:{valid:true}}
for(const [,id,val] of html.matchAll(/id="(\w+)" type="number"[^>]*value="(\d+)"/g))els[id].value=val
let js=html.split('<script>')[1].split('</script>')[0]
const saved=[]
let replaceBoard=false,requested=0
const editor=vm.runInNewContext(js.replace('PC_DATA_HERE',Buffer.from(JSON.stringify({gpu:['RTX 3060, 12288, 9100, 555']})).toString('base64'))+'\n;({revisionOf,compareBoard,editorProject})',{TextEncoder,crypto:require('node:crypto').webcrypto,
 createImageBitmap:async file=>{if(file.bad)throw Error();return {close(){}}},
 confirm:()=>{requested++;return replaceBoard},document:{getElementById:id=>els[id],createElement:()=>({click(){},children:[],appendChild(child){this.children.push(child)}})},TextDecoder,atob,isFinite,Blob:class{constructor(parts){saved.push(parts.join(''))}},URL:{createObjectURL:()=>'blob:',revokeObjectURL(){}},setTimeout:()=>{}})
const set=(id,v)=>{els[id].value=String(v);els[id].oninput?.()},rows=()=>els.rows.innerHTML.split('<tr').length-1
assert(els.pc.textContent.includes('RTX 3060'))
assert.equal(els.total.textContent,'24.9시간')
els.mins.value='30';els.mins.oninput();assert(els.state.textContent.includes('초과'))
els.clip.value='';els.clip.oninput();assert(els.result.hidden)
els.clip.value='5';els.elapsed.value='30';els.kept.value='3';els.use.onclick();assert.equal(els.total.textContent,'60.0시간')

// 기준 구분과 비교표
set('mins',15);set('secs',166);set('tries',3);set('clip',5)
assert.equal(els.total.textContent,'24.9시간');assert(els.basis.textContent.includes('직접 입력'));assert.equal(els.tries.readOnly,false)
assert.equal(rows(),4);assert(els.rows.innerHTML.includes('class="now"><td>15분 (현재)'))
set('mins',25);assert.equal(rows(),5);assert(els.rows.innerHTML.includes('25분 (현재)'))
set('mins',30);assert(els.rows.innerHTML.includes('초과 '));set('mins',15)
// 잘못된 실측 입력은 거부하고 기존 값을 유지한다
for(const [e,k] of [['30','0'],['30','1.5'],['-5','3'],['','3'],['30',''],['0','3'],['abc','3'],['100000','1'],['-30','-3']]){
 els.elapsed.value=e;els.kept.value=k;els.use.onclick()
 assert(els.msg.textContent.includes('확인하세요'),e+'/'+k);assert.equal(els.secs.value,'166');assert.equal(els.total.textContent,'24.9시간')}
set('clip','');els.elapsed.value='30';els.kept.value='3';els.use.onclick();assert(els.msg.textContent.includes('한 컷 길이'));assert.equal(els.secs.value,'166');set('clip',5)
// 실측 평균 적용: 재시도 포함이므로 시도 1 고정, 반복 적용해도 중복 반영되지 않는다
els.use.onclick();assert.equal(els.total.textContent,'30.0시간');assert.equal(els.tries.value,'1');assert.equal(els.tries.readOnly,true);assert(els.basis.textContent.includes('실측 평균'))
els.use.onclick();assert.equal(els.total.textContent,'30.0시간');assert.equal(els.tries.value,'1')
els.elapsed.value='15';els.use.onclick();assert.equal(els.total.textContent,'15.0시간')
assert(els.detail.textContent.includes('재시도 포함'))
// 저장 내용은 화면 수치와 같다
els.save.onclick();let txt=saved.at(-1)
for(const id of ['total','cap','detail','state','basis'])assert(txt.includes(els[id].textContent),id)
assert(txt.includes('15분 (현재) · 180컷 · 15.0 h'))
// 컷 길이를 바꾸면 이전 실측은 해제되고 측정 전 값으로 돌아간다
set('clip',4);assert(els.msg.textContent.includes('해제'));assert.equal(els.secs.value,'166');assert.equal(els.tries.value,'3');assert.equal(els.tries.readOnly,false)
assert(els.basis.textContent.includes('직접 입력'));assert.equal(els.total.textContent,'31.1시간')
// 실측 후 생성 시간을 직접 고치면 직접 입력 기준이 된다
set('clip',5);els.elapsed.value='30';els.kept.value='3';els.use.onclick();set('secs',100);assert(els.basis.textContent.includes('직접 입력'));assert.equal(els.tries.readOnly,false)
set('clip',4);assert.equal(els.secs.value,'100');assert.equal(els.msg.textContent,'')
// 입력 오류 중에는 저장하지 않는다
set('clip','');const before=saved.length;els.save.onclick();assert.equal(saved.length,before)

async function checkSummary(){
 const input=els.summaryFile,view=els.summaryText
 const row={model:'M1',width:832,height:480,frames:81,count:2,median_seconds:2.5435}
 const excluded={failed:2,cached:1,invalid:0,unknown:1,image:3,incomplete:0}
 const loadFile=(text,size=100)=>{input.files=[{size,text}];return input.onchange()}
 const show=obj=>loadFile(async()=>JSON.stringify(obj))
 set('clip',5);els.use.onclick()
 const estimate=()=>[els.total.textContent,els.basis.textContent,els.secs.value,els.tries.value]
 const initial=estimate()
 await show({groups:[row],excluded})
 for(const part of ['실패 2건','캐시 1건','M1 · 832×480','81프레임','중앙값 2.5435초'])assert(view.textContent.includes(part))
 assert(!view.textContent.split('\n')[1].includes('실패'))
 await show({groups:[{...row,failed:1,cached:0},{...row,frames:49,count:0,median_seconds:null,failed:1,cached:1}],excluded})
 assert(view.textContent.includes('81프레임 · 성공 2건 · 중앙값 2.5435초 · 실패 1건 · 캐시 0건'))
 assert(view.textContent.includes('49프레임 · 성공 0건 · 중앙값 없음 · 실패 1건 · 캐시 1건'))
 const utf16=Buffer.from('\ufeff'+JSON.stringify({groups:[row],excluded}),'utf16le')
 input.files=[{size:utf16.length,text:async()=>utf16.toString('utf8'),arrayBuffer:async()=>new Uint8Array(utf16).buffer}]
 await input.onchange();assert(view.textContent.includes('M1 · 832×480'))
 await show({groups:[],excluded})
 assert(view.textContent.includes('없습니다'))
 for(const obj of [{},{groups:[row],excluded:{...excluded,cached:-1}},
    ...[{model:'<private>'},{count:0},{height:1.2},{median_seconds:null},{failed:1},{cached:1},{failed:-1,cached:0},{failed:0,cached:'1'},
     {failed:3,cached:0},{failed:0,cached:2},{count:0,median_seconds:null},{count:0,median_seconds:null,failed:0,cached:0},
     {count:0,failed:1,cached:0}].map(change=>({groups:[{...row,...change}],excluded}))]){
  await show(obj);assert(view.textContent.includes('--videos'));assert(!view.textContent.includes('private'))
 }
 await loadFile(async()=>'{')
 assert(view.textContent.includes('--videos'))
 await loadFile(async()=>'',1048577)
 assert(view.textContent.includes('1 MiB'))
 let finish
 const first=loadFile(()=>new Promise(resolve=>{finish=resolve}))
 await show({groups:[row],excluded})
 finish('bad');await first
 assert(view.textContent.includes('832×480'))
 assert.deepEqual(estimate(),initial)
}

function cutRow(name){
 const rows=els.cutRows.innerHTML.split('<tr>').slice(1)
 assert.equal(rows.length,6)
 const row=rows.find(r=>r.startsWith('<th scope="row">'+name+'</th>'))
 return Array.from(row.matchAll(/<td>(.*?)<\/td>/g),m=>m[1])
}
function checkCuts(){
 assert.deepEqual(cutRow('숲'),['0','0','—','0','0','—','—','—'])
 const add=(scene,result,time=1000)=>{
  set('cutScene',scene);set('cutResult',result);set('cutTime',time)
  set('cutVRAM',9000);set('cutRAM',17500);els.cutAdd.onclick()
 }
 const exportLog=()=>{els.cutSave.onclick();return JSON.parse(saved.at(-1))}
 set('cutSource','manual')
 for(const bad of [0,-1,1.5,'',Number.MAX_SAFE_INTEGER+1]){
  add('forest','kept',bad);assert(els.cutSave.disabled)
 }
 add('forest','failed');assert(els.cutSource.disabled)
 assert.equal(exportLog().scenes.forest[0].consistency,null)
 els.cutUndo.onclick();assert(!els.cutSource.disabled);assert(els.cutSave.disabled)
 set('cutFrames',81);add('forest','failed');assert(els.cutSave.disabled)
 set('cutFrames','')
 set('cutModel','Test-1.0')
 add('forest','failed');assert(els.cutSave.disabled)
 set('cutWidth',1280);set('cutHeight',704);set('cutSeconds',5)
 add('forest','failed');assert(els.cutModel.disabled)
 assert.deepEqual(exportLog().settings,{model:'Test-1.0',width:1280,height:704,seconds:5})
 set('cutWidth',640);add('forest','kept')
 assert.equal(exportLog().scenes.forest.length,1)
 els.cutUndo.onclick();assert(!els.cutModel.disabled)
 set('cutWidth',1280);set('cutFrames',121);add('forest','kept')
 assert(els.cutFrames.disabled);assert.equal(exportLog().settings.frames,121)
 els.cutUndo.onclick();assert(!els.cutFrames.disabled);set('cutFrames','')
 for(const k of ['cutModel','cutWidth','cutHeight','cutSeconds'])set(k,'')
 set('cutSource','simulation')
 add('forest','failed',2000);add('forest','mismatch');add('lake','rejected')
 assert.deepEqual(cutRow('숲'),['2','0','0.0%','1','1','3000','9000','17500'])
 assert.deepEqual(cutRow('호수'),['1','0','0.0%','0','0','1000','9000','17500'])
 const partial=exportLog()
 assert.equal(partial.scenes.forest[1].consistency,false)
 assert.equal(partial.scenes.forest[1].outcome,'rejected')
 assert.equal(partial.scenes.lake[0].consistency,true)
 assert(els.cutInfo.textContent.includes('채택 대기'))
 for(const scene of ['harbor','forest','portrait','lake','ripples','dawn'])add(scene,'kept')
 assert(els.cutInfo.textContent.includes('66.7%'))
 assert(els.cutInfo.textContent.includes('1.667초'))
 assert.equal(els.cutTime.value,'')
 const log=exportLog()
 assert.equal(log.source,'simulation')
 assert.equal(Object.keys(log.scenes).length,6)
 assert.equal(log.scenes.forest.length,3)
 assert.equal(log.scenes.dawn[0].peak_ram_mib,17500)
 els.cutUndo.onclick();assert(els.cutInfo.textContent.includes('채택 대기 · 새벽'))
 return log
}
const cutFixture=checkCuts()
function checkStoryboard(){
 const before=saved.length
 const pick=i=>{set('shotPick',i);els.shotPick.onchange()}
 const apply=(ms,visual,script='')=>{
  set('shotMs',ms);set('shotVisual',visual);set('shotScript',script)
  els.shotApply.onclick()
 }
 set('storyTitle','시험');set('storyRights','pending')
 apply(0,'오류');els.storySave.onclick();assert.equal(saved.length,before)
 apply(1500,'문을 연다','누구세요?')
 apply(2000,'<장면>')
 els.storySave.onclick();assert.equal(saved.length,before)
 set('storyOrigin','시험 원고')
 pick(1);els.shotUp.onclick()
 assert.equal(els.shotVisual.value,'<장면>')
 assert(els.shotUp.disabled)
 set('shotScript','수정 중')
 assert(els.shotPick.disabled&&els.shotDown.disabled)
 els.storySave.onclick();assert.equal(saved.length,before)
 els.shotCancel.onclick();pick(0)
 assert.equal(els.shotScript.value,'')
 apply(2500,'<장면>')
 assert(els.shotList.textContent.includes('2.500–4.000초'))
 assert(els.shotList.textContent.includes('<장면>'))
 assert(els.boardInfo.textContent.includes('확인 필요'))
 els.storySave.onclick()
 const project=JSON.parse(saved.at(-1))
 assert.deepEqual(project.shots.map(s=>s.id),['A2','A1'])
 assert.equal(project.shots[1].script,'누구세요?')
 assert.equal(project.shots[0].script,'')
 return project
}
const boardFixture=checkStoryboard()
let castFixture
async function checkReopen(){
 const file=els.storyFile
 const load=(text,size=100)=>{file.files=[{size,text}];return file.onchange()}
 const open=obj=>load(async()=>JSON.stringify(obj))
 const save=()=>{els.storySave.onclick();return JSON.parse(saved.at(-1))}
 const original=save()
 const project=JSON.parse(JSON.stringify(original))
 project.title='불러온 작품'
 project.shots[0].id='A3'
 project.shots[0].script='말했다: "가자": \\'
 await open(project)
 assert.equal(requested,1)
 assert.deepEqual(save(),original)
 replaceBoard=true
 await open(project);assert.deepEqual(save(),project)
 for(const bad of [{characters:{C1:{}}},{shots:[project.shots[0],project.shots[0]]},
   ...[{duration_ms:0},{id:'<img>'},{cast:['C1']},{sources:['S2']},{extra:true}]
    .map(change=>({shots:[{...project.shots[0],...change}]}))]){
  await open({...project,...bad});assert.deepEqual(save(),project)
 }
 await load(async()=>'{')
 await load(async()=>'{"title":"duplicate",'+JSON.stringify(original).slice(1))
 await load(async()=>JSON.stringify(original),4194305)
 assert.equal(requested,2)
 let finish
 const waiting=()=>load(()=>new Promise(resolve=>{finish=resolve}))
 const stale=waiting()
 await open(project);finish(JSON.stringify(original));await stale
 assert.deepEqual(save(),project)
 const late=waiting()
 set('storyTitle','수정 중');els.board.oninput({target:els.storyTitle})
 finish(JSON.stringify(original));await late
 assert.equal(els.storyTitle.value,'수정 중')
 set('shotVisual','다음 장면');els.shotApply.onclick()
 assert.deepEqual(save().shots.map(s=>s.id),['A3','A1','A4'])
 set('storyRights','original');set('storyEvidence','초안')
 set('refId','S2');set('refName','의상 자료');set('refRights','pending')
 const count=saved.length
 els.storySave.onclick();assert.equal(saved.length,count)
 els.refApply.onclick()
 set('refId','C1');set('refName','상인');set('refLook','푸른 옷')
 set('refSources','S1, S3');els.refApply.onclick()
 assert(els.boardInfo.textContent.includes('외형'))
 set('refSources','S1, S2');els.refApply.onclick()
 set('shotPick',0);els.shotPick.onchange()
 set('shotCast','C1, C1');els.shotApply.onclick()
 assert(els.boardInfo.textContent.includes('ID'))
 set('shotCast','C1');els.shotApply.onclick()
 set('shotPick',1);els.shotPick.onchange()
 set('shotRefs','S1,S2');els.shotApply.onclick()
 assert.equal(els.shotList.textContent.split('[근거 확인 필요]').length,3)
 castFixture=save()
 assert.equal(castFixture.characters.C1.appearance,'푸른 옷')
 await open(original);await open(castFixture)
 assert.deepEqual(save(),castFixture)
 await open({...castFixture,characters:{}})
 assert.deepEqual(save(),castFixture)
 set('refId','S2');els.refLoad.onclick()
 assert.equal(els.refName.value,'의상 자료')
 set('refRights','licensed');set('refEvidence','허가 기록');els.refApply.onclick()
 assert(!els.shotList.textContent.includes('[근거 확인 필요]'))
 set('shotPick',0);els.shotPick.onchange()
 assert.equal(els.shotCast.value,'C1')
 set('shotVisual','수정');els.shotApply.onclick()
 assert.deepEqual(save().shots[0].cast,['C1'])
 const choose=async (bytes,extra={})=>{
  els.actorImage.files=[{type:'image/png',name:'private.png',size:bytes.length,
   arrayBuffer:async()=>Buffer.from(bytes),...extra}]
  await els.actorImage.onchange()
 }
 set('imageActor','C1')
 await choose('sample')
 const linked=save(),digest=require('node:crypto').createHash('sha256').update('sample').digest('hex')
 assert.equal(linked.characters.C1.reference_sha256,digest)
 assert(!JSON.stringify(linked).includes('private.png'))
 assert(!els.imagePreview.hidden)
 await open(linked)
 assert(els.imagePreview.hidden)
 assert(els.refList.textContent.includes('재확인 필요'))
 set('imageActor','C1')
 await choose('sample')
 assert(els.imageStatus.textContent.includes('일치'))
 replaceBoard=false
 await choose('changed')
 assert.deepEqual(save(),linked)
 replaceBoard=true
 for(const invalid of [{bad:true},{size:16777217},{type:'image/svg+xml'}]){
  await choose('changed',invalid)
  assert.deepEqual(save(),linked)
 }
 let resume
 const slow=choose('slow',{arrayBuffer:()=>new Promise(resolve=>{resume=resolve})})
 await new Promise(resolve=>setImmediate(resolve))
 assert(els.storySave.disabled)
 set('imageActor','C2')
 resume(Buffer.from('slow'));await slow
 assert(!els.storySave.disabled)
 assert.deepEqual(save(),linked)
 set('imageActor','C1')
 set('refId','C1');els.refLoad.onclick();set('refLook','새 외형');els.refApply.onclick()
 assert.equal(save().characters.C1.reference_sha256,digest)
 await choose('changed')
 assert.notEqual(save().characters.C1.reference_sha256,digest)
 els.imageClear.onclick()
 assert(!Object.hasOwn(save().characters.C1,'reference_sha256'))
}
async function checkJobs(){
 const body=els.jobRows,filter=els.jobFilter,input=els.jobFile
 body.replaceChildren=()=>{body.children=[]}
 body.appendChild=child=>body.children.push(child)
 const first={shot:'<img src=x>',attempt:1,state:'failed'}
 const report={shots:2,unregistered:['A02'],attempts:[first,{...first,attempt:2,state:'succeeded'}],
  counts:{failed:1,succeeded:1}}
 const choose=file=>{input.files=[file];return input.onchange()}
 const load=data=>choose({size:100,arrayBuffer:async()=>Buffer.from(JSON.stringify(data))})
 const show=value=>{filter.value=value;filter.onchange();return body.children.length}
 await load(report)
 assert(!els.jobPanel.hidden)
 assert(els.jobStats.textContent.includes('전체 2장면 · 미등록 1장면 · 등록 시도 2건'))
 assert.equal(body.children[0].children[0].textContent,first.shot)
 assert.equal(show('review'),2)
 assert.equal(show('active'),0)
 assert.equal(show('missing'),1)
 assert.equal(show('failed'),1)
 assert.equal(show('succeeded'),1)
 assert.equal(show('all'),3)
 for(const bad of [{shots:1},{counts:{}},{unregistered:[first.shot]},
    {attempts:[first,first],counts:{failed:2}},{attempts:[{...first,state:'other'}],counts:{other:1}}]){
  await load({...report,...bad})
  assert(els.jobPanel.hidden)
  assert.equal(body.children.length,0)
 }
 await choose({size:4194305,arrayBuffer:()=>{throw Error()}})
 assert(els.jobPanel.hidden)
 let release
 const stale=choose({size:10,arrayBuffer:()=>new Promise(r=>{release=r})})
 await choose({size:400,arrayBuffer:async()=>Buffer.from('\ufeff'+JSON.stringify(report),'utf16le')})
 release(Buffer.from('{}'));await stale
 assert(!els.jobPanel.hidden)
 assert.equal(show('all'),3)
 const states=['running','pending','failed','succeeded','unknown','unavailable','unchecked']
 const attempts=Array.from({length:357},(_,i)=>({shot:'장면'+i,attempt:1,state:states[i%7]}))
 await load({shots:360,attempts,unregistered:['X','Y','Z'],counts:Object.fromEntries(states.map(s=>[s,51]))})
 assert.equal(show('all'),360)
 assert.equal(show('review'),207)
 assert.equal(show('active'),102)
 assert.equal(show('succeeded'),51)
}
let revisionFixture
async function checkRevision(){
 assert.match(els.jobRevision.textContent,/버전 정보 없음/)
 set('storyTitle','한글 🎬 "테스트" \\ \x7f')
 const project=JSON.parse(JSON.stringify(editor.editorProject()))
 const revision=await editor.revisionOf(project)
 revisionFixture={project,revision}
 const ids=project.shots.map(s=>s.id)
 const load=async(rev,unregistered=ids)=>{
  const report={shots:ids.length,attempts:[],counts:{},unregistered,revision:rev}
  els.jobFile.files=[{size:400,arrayBuffer:async()=>Buffer.from(JSON.stringify(report))}]
  await els.jobFile.onchange()
 }
 const status=()=>els.jobRevision.textContent
 await load(revision)
 assert.match(status(),/버전 일치/)
 set('storyTitle','변경')
 await els.board.oninput({target:els.storyTitle})
 assert.match(status(),/불일치/)
 set('storyTitle',project.title)
 await load(revision,ids.map(id=>id+'X'))
 assert.match(status(),/불일치/)
 await load(revision)
 const pending=editor.compareBoard()
 set('shotVisual','미적용')
 await pending
 assert.match(status(),/비교 보류/)
 els.shotCancel.onclick()
 await editor.compareBoard()
 assert.match(status(),/버전 일치/)
 await load('broken')
 assert(els.jobPanel.hidden)
}
let memoryFixture
async function checkMemory(){
 while(!els.cutUndo.disabled)els.cutUndo.onclick()
 const file=els.memoryFile,apply=els.memoryApply
 const valid={scene:'forest',attempt:1,state:'succeeded',started_utc:'2026-12-19T01:00:00.120000+00:00',
  peak_vram_mib:8500,peak_ram_mib:18000,samples:2,ram_samples:2,discarded:0,observation_ms:3333}
 const choose=(text,size=300)=>{file.files=[{size,text}];return file.onchange()}
 const load=changes=>choose(async()=>JSON.stringify({...valid,...changes}))
 for(const changes of [{state:'failed'},{discarded:1},{ram_samples:1},{samples:0},
   {attempt:0},{peak_ram_mib:null},{scene:'toString'},{peak_vram_mib:1.5},{extra:1}]){
  await load(changes)
  assert(apply.disabled)
 }
 await choose(async()=>'{"samples":1,'+JSON.stringify(valid).slice(1))
 assert(apply.disabled)
 await choose(async()=>JSON.stringify(valid),16385)
 assert(apply.disabled)
 let release
 const pending=choose(()=>new Promise(r=>{release=r}))
 await load({})
 release('{}');await pending
 assert(!apply.disabled)
 set('cutScene','lake');apply.onclick();assert.equal(els.cutVRAM.value,'')
 set('cutScene','forest');set('cutTime',555);set('cutRAM',300)
 apply.onclick();assert.equal(els.cutRAM.value,'300')
 set('cutRAM','');apply.onclick()
 assert.equal(els.cutTime.value,'555');assert.equal(els.cutResult.value,'')
 assert.equal(els.cutSource.value,'simulation');assert(els.cutScene.disabled&&els.cutVRAM.readOnly)
 els.memoryClear.onclick();assert.equal(els.cutRAM.value,'');assert(!els.cutScene.disabled)
 apply.onclick();set('cutResult','failed');els.cutAdd.onclick();assert(els.cutSave.disabled)
 set('cutResult','rejected');els.cutAdd.onclick();els.cutSave.onclick()
 memoryFixture=JSON.parse(saved.at(-1))
 assert.equal(memoryFixture.scenes.forest[0].peak_vram_mib,8500)
 assert(!els.cutScene.disabled&&apply.disabled)
 await load({});apply.onclick();assert.equal(els.cutRAM.value,'')
 await load({attempt:2});apply.onclick();assert.equal(els.cutRAM.value,'18000')
 assert(els.cutUndo.disabled)
 els.memoryClear.onclick()
}
let resumedFixture,settingsFixture,frameFixture
async function checkResume(){
 const file=els.cutFile
 const choose=(text,size=512)=>{file.files=[{size,text}];return file.onchange()}
 const load=obj=>choose(async()=>JSON.stringify(obj))
 const exported=()=>{els.cutSave.onclick();return JSON.parse(saved.at(-1))}
 const baseline=exported()
 replaceBoard=false
 set('cutTime',1234)
 await load(cutFixture)
 assert.deepEqual(exported(),baseline)
 assert.equal(els.cutTime.value,'1234')
 replaceBoard=true
 const badScene=forest=>({...cutFixture,scenes:{...cutFixture.scenes,forest}})
 const failed=cutFixture.scenes.forest[0]
 for(const bad of [{...cutFixture,source:'other'},badScene({}),badScene([{...failed,consistency:false}]),
   badScene([{...failed,outcome:'kept',consistency:false}]),badScene([{...failed,elapsed_ms:0}]),
   badScene([{...failed,peak_ram_mib:true}]),badScene([{...failed,elapsed_ms:Number.MAX_SAFE_INTEGER}])]){
  await load(bad)
  assert.deepEqual(exported(),baseline)
 }
 await choose(async()=>'{"source":"manual",'+JSON.stringify(cutFixture).slice(1))
 await choose(async()=>JSON.stringify(cutFixture),4194305)
 assert.deepEqual(exported(),baseline)
 let release
 const slow=choose(()=>new Promise(r=>{release=r}))
 els.cuts.oninput({target:els.cutTime})
 release(JSON.stringify(cutFixture));await slow
 assert.deepEqual(exported(),baseline)
 const older=choose(()=>new Promise(r=>{release=r}))
 await load(cutFixture);release(JSON.stringify(baseline));await older
 assert.deepEqual(exported(),cutFixture)
 assert.equal(els.cutTime.value,'')
 assert(els.cutSource.disabled&&els.cutUndo.disabled&&!els.cutSave.disabled)
 els.cutUndo.onclick();assert.deepEqual(exported(),cutFixture)
 set('cutScene','forest');set('cutTime',2222);set('cutResult','rejected')
 set('cutVRAM',8700);set('cutRAM',16000);els.cutAdd.onclick()
 assert.deepEqual(cutRow('숲'),['4','1','25.0%','1','1','6222','9000','17500'])
 resumedFixture=exported()
 assert.equal(resumedFixture.scenes.forest.length,4)
 assert(!els.cutUndo.disabled)
 els.cutUndo.onclick();assert.deepEqual(exported(),cutFixture)
 assert(els.cutUndo.disabled)
 assert.deepEqual(cutRow('숲'),['3','1','33.3%','1','1','4000','9000','17500'])
 assert(els.cutCaption.textContent.includes('모의'))
 await load({...cutFixture,source:'manual'})
 assert(els.cutCaption.textContent.includes('수기'))
 assert.equal(els.cutSource.value,'manual')
 assert.equal(exported().source,'manual')
 const splitPeaks=JSON.parse(JSON.stringify(cutFixture))
 splitPeaks.scenes.forest[0].peak_vram_mib=11000
 splitPeaks.scenes.forest[1].peak_ram_mib=19999
 await load(splitPeaks)
 assert.deepEqual(cutRow('숲'),['3','1','33.3%','1','1','4000','11000','19999'])
 const apply=els.cutEstimate
 set('mins',15);set('clip',5);set('secs',166);set('tries',3)
 assert(apply.disabled)
 apply.onclick();assert.equal(els.secs.value,166)
 const sample=JSON.parse(JSON.stringify(cutFixture))
 sample.source='manual'
 sample.scenes.forest[0].elapsed_ms=1792001
 const partial={...sample,scenes:{...sample.scenes,dawn:[]}}
 await load(partial);assert(apply.disabled)
 apply.onclick();assert.equal(els.secs.value,166)
 await load(sample);assert(!apply.disabled)
 replaceBoard=false
 apply.onclick();assert.equal(els.secs.value,166)
 replaceBoard=true
 set('clip','');apply.onclick();assert.equal(els.secs.value,166)
 set('clip',5);set('hours','');apply.onclick();assert.equal(els.secs.value,166)
 set('hours',58);apply.onclick();apply.onclick()
 assert.equal(els.secs.value,301);assert.equal(els.tries.value,1)
 assert(els.tries.readOnly);assert.equal(els.total.textContent,'15.1시간')
 els.save.onclick()
 const estimate=saved.at(-1)
 assert(estimate.includes('6컷 수기 기록 · 1800001 ms / 6컷'))
 for(const m of [10,15,20,30])assert(estimate.includes(m+'분'))
 set('clip',4);assert.equal(els.secs.value,166);assert.equal(els.tries.value,3)
 apply.onclick()
 set('cutScene','forest');set('cutResult','failed');set('cutTime',2000)
 set('cutVRAM',8700);set('cutRAM',16000);els.cutAdd.onclick()
 assert.equal(els.secs.value,166);assert(!els.tries.readOnly)
 apply.onclick();els.cutUndo.onclick();assert.equal(els.secs.value,166)
 apply.onclick();await load(cutFixture)
 assert.equal(els.secs.value,166);assert(!els.basis.textContent.includes('6컷'))
 assert(apply.disabled)
 sample.scenes.forest[0].elapsed_ms=600000000
 await load(sample);apply.onclick()
 assert.equal(els.secs.value,166);assert(els.cutEstimateInfo.textContent.includes('86400'))

 const settings={model:'Model_A-1',width:1280,height:704,seconds:5}
 const configured={...cutFixture,source:'manual',settings}
 await load(configured)
 assert.equal(els.cutModel.value,settings.model);assert(els.cutWidth.disabled)
 assert.deepEqual(exported(),configured)
 set('clip',4);apply.onclick();assert(els.cutEstimateInfo.textContent.includes('기록은 5초'))
 assert.equal(els.secs.value,166)
 set('clip',5);apply.onclick();els.save.onclick()
 assert(saved.at(-1).includes('Model_A-1 · 1280×704 · 5초'))
 for(const invalid of [null,{}, {...settings,width:true},{...settings,seconds:61},
   {...settings,model:'../x'},{...settings,height:0},{...settings,extra:1}]){
  await load({...configured,settings:invalid});assert.deepEqual(exported(),configured)
 }
 await choose(async()=>JSON.stringify(configured).replace('"width":','"width":99,"width":'))
 assert(els.cutFileInfo.textContent.includes('못했습니다'))
 replaceBoard=false
 await load(cutFixture);assert.deepEqual(exported(),configured)
 replaceBoard=true
 set('cutScene','forest');set('cutResult','failed');set('cutTime',2000)
 set('cutVRAM',8700);set('cutRAM',16000);els.cutAdd.onclick()
 settingsFixture=exported()
 assert.deepEqual(settingsFixture.settings,settings)
 assert.equal(settingsFixture.scenes.forest.length,4)
 await load(cutFixture);assert.equal(els.cutModel.value,'');assert.deepEqual(exported(),cutFixture)

}
async function checkCutHistory(){
 const display=()=>els.cutHistory.textContent
 const choose=text=>{els.summaryFile.files=[{size:512,text}];return els.summaryFile.onchange()}
 const show=obj=>choose(async()=>JSON.stringify(obj))
 const load=async obj=>{
  els.cutFile.files=[{size:512,text:async()=>JSON.stringify(obj)}]
  await els.cutFile.onchange()
 }
 const row={width:1280,height:704,model:'M1',frames:121,count:2,median_seconds:3}
 const excluded={failed:0,cached:1,invalid:0,unknown:0,image:0,incomplete:0}
 const report={excluded,groups:[row,{...row,frames:81,median_seconds:2.5435},{...row,width:704,height:1280,median_seconds:99}]}
 await show(report)
 assert(display().includes('조건이 없는'))
 await load({...settingsFixture,source:'simulation'})
 assert(display().includes('모의 · 1280×704 · 같은 해상도 2 / 3그룹'))
 assert(display().includes('121프레임')&&display().includes('81프레임'))
 assert(els.cutEstimate.disabled)
 assert(display().includes('81프레임 · 성공 2건 · 중앙값 2.5435초'))
 assert(!display().includes('99초'))
 const withFrames=frames=>({...settingsFixture,settings:{...settingsFixture.settings,frames}})
 await load(withFrames(121))
 assert(display().includes('그중 121프레임 1그룹')&&!display().includes('81프레임'))
 assert(display().includes('121프레임 · 성공 2건 · 중앙값 3초'))
 assert(!display().includes('2.5435초'))
 for(const invalid of [true,0,null,-1,1.5,'121',Number.MAX_SAFE_INTEGER+1]){
  await load(withFrames(invalid))
  assert(els.cutFileInfo.textContent.includes('못했습니다'))
  assert.equal(els.cutFrames.value,'121')
 }
 els.cutSave.onclick()
 frameFixture=JSON.parse(saved.at(-1))
 assert.deepEqual(frameFixture,withFrames(121))
 await load(withFrames(99))
 assert(display().includes('그중 99프레임 0그룹')&&!display().includes('성공 2건'))
 assert(!display().includes('중앙값'))
 await load(settingsFixture)
 assert.equal(els.cutFrames.value,'')
 assert(display().includes('81프레임')&&display().includes('121프레임'))
 assert(display().includes('수기'))
 const before=[els.secs.value,els.tries.value,els.basis.textContent]
 await show({...report,groups:[{...row,height:720}]})
 assert(display().includes('0 / 1그룹')&&!display().includes('121프레임'))
 await show({...report,groups:[]});assert(display().includes('없습니다'))
 await show({...report,groups:Array.from({length:12},(_,i)=>({...row,frames:i+1}))})
 assert(display().includes('외 2그룹')&&!display().includes('11프레임'))
 await show({excluded:{...excluded,failed:1},groups:[{...row,failed:1,cached:1}]})
 assert(display().includes('121프레임 · 성공 2건 · 중앙값 3초 · 실패 1건 · 캐시 1건'))
 let finish
 const older=choose(()=>new Promise(resolve=>{finish=resolve}))
 assert(!display().includes('프레임'))
 await show({groups:[{...row,model:'private'}],excluded})
 finish(JSON.stringify(report));await older
 assert(!display().includes('프레임')&&!display().includes('private'))
 assert.deepEqual(before,[els.secs.value,els.tries.value,els.basis.textContent])
 if(process.argv.includes('--compare-json')){
  await show(JSON.parse(fs.readFileSync(0,'utf8')))
  return display()
 }
}
Promise.all([checkSummary(),checkReopen(),checkJobs()]).then(checkRevision).then(checkMemory).then(checkResume).then(checkCutHistory).then(comparison=>console.log(
 process.argv.includes('--compare-json')?comparison:
 process.argv.includes('--frames-json')?JSON.stringify(frameFixture):
 process.argv.includes('--settings-json')?JSON.stringify(settingsFixture):
 process.argv.includes('--resumed-json')?JSON.stringify(resumedFixture):
 process.argv.includes('--memory-json')?JSON.stringify(memoryFixture):
 process.argv.includes('--revision-json')?JSON.stringify(revisionFixture):process.argv.includes('--cuts-json')?JSON.stringify(cutFixture):
 process.argv.includes('--board-json')?JSON.stringify(boardFixture):process.argv.includes('--cast-json')?JSON.stringify(castFixture):'PASS'))
 .catch(err=>{console.error(err);process.exitCode=1})
