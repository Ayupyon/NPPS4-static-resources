// Exercise the editor's own rules with a temporary browser storage substitute.
const fs = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const bundle = fs.readFileSync(process.argv[2], 'utf8').replaceAll('\r', '')
const resources = bundle.match(/id="resources">(.+?)<\/script>/)[1]
const script = bundle.slice(bundle.lastIndexOf('<script>')+8, bundle.lastIndexOf('</script>'))
const start = script.lastIndexOf('\nrender()\nrecoverLocalDraft()')
assert.ok(start > 0)
const mock = { addEventListener() {}, append() {} }
const storage = new Map()
const sandbox = {
  document: {
    getElementById: id => id === 'resources' ? {textContent: resources} : mock,
    createElement: () => ({...mock})
  },
  window: mock,
  location: {protocol: 'file:'},
  localStorage: {getItem: k => storage.get(k), setItem: (k,v) => storage.set(k,v)},
  structuredClone,
  assert
}

function checkEditor() {

  const pick=(rarity,count,used=[])=>[...new Map(cardRows.filter(c=>c[5]===rarity&&!used.includes(c[0])).map(c=>[c[2],c[0]])).values()].slice(0,count)
  let tests=0,pt=0,ranks=0,items=0
  for(let k=0;k<kinds.length;k++){
   const list=policyList(k)
   assert.equal(list.length,[7,6,6,6,6,2][k])
   assert.equal(list.some(t=>t.variant===2),false)
   for(const t of list){
    const note=t.id+' '+t.name+' '
    data=defaults(k);policyReview=null;msg='';policyChoice=t.id
    const n=requiredPeople(t)
    data.multi=n!==1
    if(!n)data.noFocus=true
    data.focus=pick(policyTypes[t.variant][4],n)
    assert.equal(policyError(t),'',note+policyError(t))
    assert.equal(matchReason(t),'',note+matchReason(t))
    assert.equal(pickedPolicy().id,t.id)
    assert.equal(rosterIssue(data.focus,data.multi),'')
    const p=t.rows.filter(r=>r[0]===0),r=t.rows.filter(r=>r[0]===1)
    pt+=p.length;items+=r.length
    let to=0,from=0
    for(const [g,a,b,prize,amt] of r){
     if(+a!==from){assert.equal(+a,to+1,note+'rank '+a);from=+a;to=+b;ranks++}
     assert.equal(+b,to)
    }
    assert.equal(to,1000000)
    assert.equal(JSON.stringify(unpackPolicy(packPolicy(t))),JSON.stringify(t),note+'pack')
    openReview();assert.ok(policyReview,note+msg)
    const used=[...data.focus]
    for(const key of Object.keys(policyReview.assign)){
     const id=pick(bonusSlots[key][1],1,used)[0]
     policyReview.assign[key]=id;used.push(id)
    }
    applyReview()
    assert.equal(data.policy?.id,t.id,note+msg)
    assert.equal(data.rows.length,t.rows.length)
    assert.equal(rewardIssue(),'')
    assert.equal(issues()[3],'')
    assert.equal(data.focus.length,n)
    assert.equal(readPolicies([packPolicy(t)])[t.id].rows.length,t.rows.length)
    assert.equal(matchReason({...t,k:(k+1)%6}),'玩法已变更')
    if(n){data.focus.pop();assert.ok(matchReason(t));assert.ok(policyMismatch())}
    tests++
   }
  }
  assert.deepEqual([tests,pt,ranks,items],[33,2267,244,850])
  data=defaults(3);data.focus=pick('SR',4)
  assert.equal(policyList(3).filter(t=>!matchReason(t)).length,0)
  openRule(policyList(3)[0]);newRule(true)
  assert.equal(matchReason(rule),'')
  assert.equal(policySave(),true,msg)
  assert.equal(policyList(3).filter(t=>!matchReason(t)).length,1)
  assert.equal(policyList(0).some(t=>t.variant===2),false)
  const old={...rule,id:'preset-3-2',name:'旧版四人',v:2}
  assert.equal(readPolicies([packPolicy(old)])[old.id].v,2)

  // A Token Collection draft keeps a single track and derives EX random from Expert.
  data=defaults(0)
  selectTokenTrack(2)
  selectTokenTrack(1)
  assert.deepEqual(data.songs,[1])
  const charts=tokenCharts(byTrack.get(1))
  assert.equal(charts.length,6)
  assert.equal(charts[4].is_random,true)
  assert.equal(charts[4].live_setting_id,charts[3].live_setting_id)
  assert.equal(charts[5].difficulty,6)

  data=defaults(1)
  for(const id of dailyTracks){
   data.songs=[['1','t'+id]]
   const pool=scorePools(data)
   assert.equal(pool.length,1)
   assert.equal(pool[0].technical_fixed,true)
   assert.equal(pool[0].difficulty,5)
   assert.equal(pool[0].phase,1)
   data.song_pool_mode='merged'
   assert.equal(scorePools(data)[0].phase,0)
   data.song_pool_mode='phased'
   assert.equal(scorePools(data)[0].phase,1)
  }
  assert.equal(wholeSong(defaults(4)),true)
  assert.equal(wholeSong(defaults(5)),false)
  const single=policyExample(3,3)
  assert.equal(tierCount(single,0),92)
  assert.equal(tierCount(single,1),10)
  assert.equal(single.rows.filter(r=>r[0]===1).length,43)
  assert.deepEqual(jpEntry(3,3).rank.filter(r=>r[2]==='s1'),[[1,500,'s1',3],[501,3000,'s1',1],[3001,10000,'s1',1]])
  assert.ok(jpEntry(3,3).pt.some(([pt,id])=>pt===36000&&id==='s1'))
  assert.ok(jpEntry(0,3).pt.some(([pt,id])=>pt===18000&&id==='s1'))


}
const source = script.slice(0, start) + '\n' + checkEditor.toString() + '\ncheckEditor()\n})()'
vm.runInNewContext(source, sandbox, {timeout: 10000})
