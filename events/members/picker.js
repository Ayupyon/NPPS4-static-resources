'use strict'
const $=id=>document.getElementById(id)
const {cards,people,tags,series,images,duos,zh,en,centers,growth,limitGrowth,skillLevels}=JSON.parse($('data').textContent)
const html=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))
const fmt=n=>n.toLocaleString('en-US')
const paths={
 globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2Q4 12 12 22Q20 12 12 2Z',
 search:'M21 21l-5-5 M18 10a8 8 0 1 0-16 0 8 8 0 1 0 16 0',
 filter:'M3 6h4m4 0h10M3 18h10m4 0h4M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0M3 12h10m4 0h4M17 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 help:'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M9 9a3 3 0 0 1 6 0c0 2-3 2.5-3 5m0 3v.1',
 database:'M4 6a8 3.5 0 1 0 16 0 8 3.5 0 1 0-16 0M4 6v12c0 4.3 16 4.3 16 0V6M4 12c0 4.3 16 4.3 16 0',
 reset:'M3 5v6h6M3.5 10a8.5 8.5 0 1 1 1.3 7',
 close:'M5 5l14 14M5 19L19 5',check:'M5 12l4.5 4.5L19 7',right:'M9 5l7 7-7 7',left:'M15 5l-7 7 7 7',
 down:'M5 9l7 7 7-7',asc:'M6 20V4m-4 4 4-4 4 4m3 12h9m-9-6h6m-6-6h3',
 desc:'M6 4v16m-4-4 4 4 4-4m3-12h9m-9 6h6m-6 6h3',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 list:'M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12',
 card:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM7 15l3-4 3 3 2-2 3 4M16 8v.1',
 duo:'M2 5h20v14H2zM12 5v14M2 15l5-5 5 5 4-4 6 6M17 8h.1',
 zoom:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 Smile:'M12 21 3 12C-2 5 7 0 12 7c5-7 14-2 9 5Z',
 Pure:'M12 1Q14 9 23 12 14 14 12 23 10 14 1 12 10 10 12 1Z',
 Cool:'M15 2Q6 11 21 17A10 10 0 1 1 15 2Z',
 All:'M12 1l3 7 8 1-6 6 2 7-7-4-7 4 2-7-6-6 8-1Z'
}
function icon(name,size=18){
 const solid=['Smile','Pure','Cool','All'].includes(name)
 return `<svg aria-hidden="true" viewBox="0 0 24 24" width="${size}" height="${size}" fill="${solid?'currentColor':'none'}" stroke="${solid?'none':'currentColor'}" stroke-width="${name==='check'?3:1.8}" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`
}
document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon))
const attribute=name=>`<span class="attr" title="${name}">${icon(name,15)}</span>`
const tick=`<span class="check">${icon('check',14)}</span>`
const teamNames=['',"μ's",'Aqours','虹咲','Liella!']
const names={
 1:'高坂穗乃果 果皇',2:'绚濑绘里 绘里里',3:'南小鸟 南琴梨 小鸟',4:'园田海未 海爷',5:'星空凛',6:'西木野真姬',7:'东条希 东條希',8:'小泉花阳',9:'矢泽妮可 矢澤妮可 妮可 nico 矢泽日香',
 101:'高海千歌',102:'樱内梨子',103:'松浦果南',104:'黑泽黛雅 黑泽黛亚',105:'渡边曜',106:'津岛善子 夜羽',107:'国木田花丸',108:'小原鞠莉',109:'黑泽露比',
 201:'上原步梦',202:'中须霞 中须佳纯',203:'樱坂雫 桜坂雫 小雫',204:'朝香果林',205:'宫下爱',206:'近江彼方',207:'优木雪菜',208:'艾玛 维尔德',209:'天王寺璃奈',212:'三船栞子',213:'钟岚珠',214:'米娅 泰勒',
 301:'涩谷香音',302:'唐可可',303:'岚千砂都',304:'平安名堇',305:'叶月恋',306:'樱小路希奈子',307:'米女芽衣',308:'若菜四季',309:'鬼冢夏美'
}
const alias=Object.fromEntries(Object.entries(names).map(([id,a])=>[people[id][0],a]))
const kinds={1:'通常卡',2:'活动卡',3:'特典卡',4:'练习用卡',5:'BOX 限定卡',6:'服装卡',7:'LIVE ARENA 对手'}
const triggers={0:'无',1:'时间',3:'节奏图标',4:'COMBO',5:'得分',6:'PERFECT',12:'星星 PERFECT',100:'连锁发动'}
const effects={'-1':'无',0:'技能经验获取',4:'判定强化（小）',5:'判定强化（大）',9:'体力回复',11:'分数增加',2000:'技能发动率上升',2100:'重复上一技能',2200:'PERFECT 加分',2300:'COMBO FEVER',2400:'属性值同步',2500:'技能等级上升',2600:'属性值上升'}
const colors=['Smile','Pure','Cool','All'],rarities=['N','R','SR','SSR','UR']
const locales=['zh-CN','ja','en']
function localName(jp,cn,english,lang=language){
 return (lang==='en'?english:lang==='zh-CN'?cn:jp)||jp
}
const personName=(id,lang)=>localName(people[id][0],zh.people[id],people[id][1],lang)
const cardName=(c,lang)=>personName(c.who,lang)
const cardTitle=(c,lang)=>localName(c.title,zh.titles[c.id],c.en,lang)
const skillName=(c,lang)=>localName(c.skill,zh.skills[c.sid],en.skills[c.sid],lang)
const tagName=(id,lang)=>localName(tags[id],zh.tags[id],en.tags[id],lang)
const seriesName=(id,lang)=>localName(series[id][0],zh.series[id],series[id][2],lang)
const addedTitles=new Set(zh.added.titles),addedSkills=new Set(zh.added.skills)
function translationHint(added,original){
 return language==='zh-CN'&&added?` title="中文补译 · ${html(original)}"`:''
}
function memberBio(id){
 const [,,,school,birth,cv,enSchool,enBirth,enCv]=people[id]
 return [localName(school,zh.schools[school],enSchool),localName(birth,null,enBirth),localName(cv,zh.cv[id],enCv)]
}
const leaderName=(c,lang=language)=>centers[lang].name[c.lead+'_'+c.rate]||''
function leaderEffect(type,rate,lang=language){
 return type?centers[lang].description[type].replace('{{effect_value}}',rate):T('无',lang)
}
function leaderText(c,lang=language){
 const strings=centers[lang]
 let text=leaderEffect(c.lead,c.rate,lang)
 for(const [id,attr,rate] of c.extra){
   const values=[tagName(id,lang),strings.target[attr],rate]
   text+=strings.extra[1].replace(/%s|%%/g,token=>token==='%%'?'%':values.shift())
 }
 return text
}
function leaderHTML(c){
 const text=html(leaderText(c))
 return text.replace(/(＋.*)$/, '<span class="leaderExtra">$1</span>')
}
const eventFocusMode=parent!==window && location.protocol==='blob:'
const common=['1','2','3','5']
const initialKinds=eventFocusMode?['2']:common
let eventTeam
if(eventFocusMode)document.documentElement.classList.add('event-focus')
// The minimum rank distinguishes an idolized-only member from a single-art
// practice card or Arena opponent. Two group cards have two art IDs at rank 2.
const idolizedOnly=c=>c?.rank===2
const labels={rarity:'稀有度',color:'属性',team:'团队',who:'角色',sub:'小队',year:'年级',tag:'特殊分组',album:'套卡',kind:'卡片种类',trigger:'技能发动条件',effect:'技能效果',lead:'主唱技能',bonus:'额外主唱技能',sid:'技能 ID',lid:'主唱技能 ID',rate:'主唱提升比例',threshold:'发动阈值'}
const searchablePickers=new Set(['who','sub','tag','album','bonus'])
const norm=t=>String(t??'').normalize('NFKC').toLowerCase().replace(/[’‘]/g,"'").replace(/μ['’]?s|muse/g,'缪斯').replace(/虹ヶ咲/g,'虹咲').replace(/編/g,'篇').replace(/後半/g,'后半').replace(/水着/g,'泳装').replace(/\s+/g,'')
const unique=a=>[...new Set(a)]
const options={},counts={},maps={},searchText={}
function optionLabel(k,v,lang=language){
 if(k==='who')return [personName(v,lang),T(teamsById[v],lang),v].join(' · ')
 if(k==='lead'&&v!=='0')return +v<10?centers[lang].target[v]:leaderEffect(+v,12,lang)
 if((k==='tag'||k==='bonus')&&v!=='0')return tagName(v,lang)
 if(k==='album'&&v!=='0'){
   const whole=v.startsWith('s'),id=whole?v.slice(1):v
   const prefix=T(teamNames[series[id][1]]||'其他',lang)+' · '
   const name=seriesName(id,lang)
   return prefix+(whole?name.replace(/\s*(前半|\(1\/2\)|Part\s*1)$/i,'')+' · '+T('整套',lang):name)
 }
 return T(maps[k][v],lang)
}
function register(key,entries){
 options[key]=entries.map(([v,title,more])=>({v:String(v),title,search:norm(title+' '+(more||'')+' '+v)}))
 maps[key]=Object.fromEntries(options[key].map(x=>[x.v,x.title]))
 for(const o of options[key])o.search+='|'+locales.map(lang=>norm(optionLabel(key,o.v,lang))).join('|')
 counts[key]={}
}
function same(key,a){register(key,a.map(v=>[v,v]))}
same('rarity',rarities); same('color',colors); same('team',[...teamNames.slice(1),'其他'])
labels.subSource='小队来源'
same('sub',['Printemps','lily white','BiBi','CYaRon！','AZALEA','Guilty Kiss','DiverDiva','A・ZU・NA','QU4RTZ','R3BIRTH','CatChu!','KALEIDOSCORE','5yncri5e!','无小队标签'])
same('subSource',['原始标签','补充分类','无适用小队'])
same('year',['1年生','2年生','3年生','无年级'])
register('kind',[...common,...Object.keys(kinds).filter(id=>!common.includes(id))].map(id=>[id,kinds[id]]))
register('trigger',Object.entries(triggers))
register('effect',Object.entries(effects).sort(([a],[b])=>(a==='0')-(b==='0') || a-b))
register('lead',[[0,'无'],...Object.keys(centers.ja.description).map(v=>[v,centers.ja.description[v]])])
const personIds=unique(cards.map(c=>c.who)).sort((a,b)=>a-b)
const teamsById=Object.fromEntries(cards.map(c=>[c.who,c.team]))
register('who',personIds.map(id=>[id,people[id][0]+' · '+teamsById[id]+' · '+id,[people[id][1],people[id][2],alias[people[id][0]]].join(' ')]))
// 角色分组只决定选择哪些角色 ID，团队、分组标签和卡片本身保持原值。
function rosterName(c){
 if(c.team!=='其他'&&c.name===c.team)return '整团卡'
 if(c.subTeam||c.team!=='其他')return c.subTeam||c.team
 if(c.tag.includes(12))return 'A-RISE'
 if(c.tag.includes(13))return 'Saint Snow'
 if(c.tag.includes(146))return 'Sunny Passion'
 if(c.tag.includes(50))return '转入生'
 return c.kind===4||c.kind===7?kinds[c.kind]:'其他'
}
const rosterOrder=[...teamNames.slice(1),'A-RISE','Saint Snow','Sunny Passion','转入生','整团卡',kinds[4],kinds[7],'其他']
const squads=rosterOrder.map(name=>({name,members:[]}))
const memberById=new Map()
const portraits=new Map()
for(const c of cards){
 const old=portraits.get(c.who)
 const cached=images['i'+c.no]
 if(!old||(cached&&(!images['i'+old.no]||c.no>old.no)))portraits.set(c.who,c)
}
for(const id of personIds){
 const card=portraits.get(id),name=card.name
 const group=squads[rosterOrder.indexOf(rosterName(card))]
 let member=group.members.find(m=>m.name===name)
 if(!member){
  member={name,group:group.name,card,ids:[],key:String(id),search:norm([group.name,name,zh.people[id],people[id][1],people[id][2],alias[name],...locales.map(l=>T(group.name,l))].join('|'))}
  group.members.push(member)
 }
 member.ids.push(String(id))
 memberById.set(String(id),member)
}
// Follow MemberAvatar.vue for the online source. Keep the same asset visible while waiting.
const cardIcons=JSON.parse($('card-icons').textContent)
const memberArtHost='https://card.ganbaru.by/'
function iconImage(card,holder='initial'){
 const offline=cardIcons[card.icon]
 const backup=offline
  ?`<span class="${holder} pendingIcon" style="background-image:url(${offline})" aria-hidden="true"></span>`
  :`<span class="${holder}">${html(cardName(card).slice(0,1))}</span>`
 const online=navigator.onLine!==false||!offline
 const src=online?memberArtHost+'asset/'+card.icon:offline
 return backup+`<img loading="${online?'lazy':'eager'}" decoding="async" referrerpolicy="no-referrer" alt="" data-icon="${html(card.icon)}"
  onload="this.previousElementSibling.hidden=true"
  onerror="this.onerror=null;const local=cardIcons[this.dataset.icon];if(local&&this.src!==local)this.src=local;else this.hidden=true"
  src="${html(src)}">`
}
const chosenMembers=ids=>unique([...ids].map(id=>memberById.get(id)))
function chosenName(m,ids){
 const selectedIds=m.ids.filter(id=>ids.has(id))
 const label=cardName(m.card)+(teamNames.includes(m.group)?'':' · '+T(m.group))
 if(selectedIds.length===m.ids.length)return label
 return label+(selectedIds.length===1?' · ID '+selectedIds[0]:' · '+T('部分版本'))
}
const pairAliases={23:74,24:105,25:90,26:86,27:97,28:103,29:80,30:83,54:132,55:133,56:108,148:117,149:126,150:141}
const alternateIds=new Set(Object.values(pairAliases))
const specialGroups={
 '成员组合':[23,24,25,26,27,28,29,30,31,32,33,34,35,36,38,39,40,53,54,55,56,57,58,148,149,150,151,
   ...Array.from({length:72},(_,i)=>71+i).filter(id=>!alternateIds.has(id))],
 '歌曲组合':[37],
 '联动作品':[70,144,145,147],
 '特殊身份':[12,13,146,50,51,52,0]
}
const specialGroupByTag=new Map(Object.entries(specialGroups).flatMap(([name,ids])=>ids.map(id=>[String(id),name])))
register('tag',[...specialGroupByTag].map(([id,name])=>{
 const alias=pairAliases[id],terms=locales.map(lang=>T(name,lang))
 if(alias)terms.push(alias,...locales.map(lang=>tagName(alias,lang)))
 return [id,id==='0'?'无成员标签':tags[id],terms.join('|')]
}))
register('bonus',[[0,'无额外主唱技能'],...Object.entries(tags).filter(([id])=>cards.some(c=>c.extra.some(e=>e[0]===+id)))])
const numberChoices=(values,suffix='')=>unique(values).sort((a,b)=>a-b).map(v=>[v,String(v)+suffix])
register('sid',numberChoices(cards.map(c=>c.sid).filter(Boolean)))
register('lid',numberChoices(cards.map(c=>c.lid).filter(Boolean)))
register('rate',numberChoices(cards.map(c=>c.rate).filter(Boolean),'%'))
register('threshold',numberChoices(cards.filter(c=>c.trigger).map(c=>skillLevels[c.sid][0][0])))
const setMap={},sets=[]
for(const [id,[name,group,en]] of Object.entries(series)){
 const base=name.replace(/\s*(前半|後半)$/,'').trim()
 const key=group+'|'+base
 if(base!==name)(setMap[key]??=[]).push(id)
}
const merged={}
for(const [id,[name,group,en]] of Object.entries(series)){
 const base=name.replace(/\s*(前半|後半)$/,'').trim(),pair=setMap[group+'|'+base]
 const prefix=(teamNames[group]||'其他')+' · '
 if(pair?.length===2&&pair.some(k=>series[k][0].endsWith('前半'))&&pair.some(k=>series[k][0].endsWith('後半'))&&pair.includes(id)){
   const whole='s'+pair[0]
   merged[id]=whole
   if(pair[0]===id)sets.push([whole,prefix+base+' · 整套',en])
 }
 sets.push([id,prefix+name,en])
}
register('album',[[0,'未收录套卡'],...sets])
const byId=new Map(),byNo=new Map(),duoById=new Map()
for(const views of duos)for(const uid of views[0].ids)duoById.set(uid,views)
for(const c of cards){
 byId.set(c.id,c);byNo.set(c.no,c)
 c.sub||='无小队标签';c.year||='无年级'
 c.bonus=c.extra.map(x=>x[0])
 c.threshold=c.trigger?skillLevels[c.sid][0][0]:null
 c.album=unique([...c.album,...c.album.map(id=>merged[id]).filter(Boolean)])
 c.fields={}
 for(const k in options){
   const a=Array.isArray(c[k])?(c[k].length?c[k]:[0]):[c[k]]
   c.fields[k]=a.map(String)
   for(const v of c.fields[k])counts[k][v]=(counts[k][v]||0)+1
 }
 const terms=[c.name,alias[c.name],people[c.who][2],c.rarity,c.color]
 for(const lang of locales){
  terms.push(cardName(c,lang),cardTitle(c,lang),skillName(c,lang),leaderName(c,lang),
    ...[c.team,c.sub,c.year,kinds[c.kind],effects[c.effect],triggers[c.trigger]].map(x=>T(x,lang)),
    ...c.tag.map(id=>tagName(id,lang)),...c.album.filter(id=>series[id]).map(id=>seriesName(id,lang)))
 }
 searchText[c.id]=unique(terms.filter(Boolean).map(norm)).join('|')
}
const sortNames=['相册编号','稀有度','属性','角色',...['Lv.1','未觉醒满级','觉醒满级'].flatMap(v=>colors.slice(0,3).map(a=>v+' · '+a))]
function renderLanguage(){
 translatePage()
 if(eventFocusMode)$('query').placeholder=$('query').placeholder.replace('ID:132','ID:79')
 $('order').innerHTML=sortNames.map((v,i)=>`<option value="${i}">${v.split(' · ').map(s=>T(s)).join(' · ')}</option>`).join('')
 $('order').value=String(order)
}
$('language').onchange=e=>{
 language=e.target.value
 try{localStorage.setItem(languageKey,language)}catch{}
 const positions=['side','results','detail'].map(id=>[id,$(id).scrollTop,$(id).scrollLeft])
 renderLanguage();renderFilters();renderPills();renderPage(true)
 for(const [id,top,left] of positions)$(id).scrollTo(left,top)
 markSection()
}
let filters={kind:new Set(initialKinds)},found=[],selected=null,page=0,size=24,order=0,dir=-1,view='tiles',level=2,artIndex=0,direct=false
// Keep the original preset index for switching between rarities. Numeric
// previews are independent of sorting, filters and artwork.
let customLevel=null,skillLevel=1,limitCurve=1
let pickKey,draft,choiceVisible=[],beforeDirect=null,advanced=false,alternateCount=0
const groupTitle=(key,tools='')=>`<div class="groupTitle row"><h3>${T(labels[key])}</h3>${tools}</div>`
function group(key){
 const items=options[key].map(({v,title})=>`<button class="chip ${key==='color'?v:''}" data-toggle="${key}" data-v="${html(v)}" aria-pressed="${!!filters[key]?.has(v)}">${key==='color'?attribute(v):''}${html(T(title))}</button>`)
 return groupTitle(key,`<button class="push ${!filters[key]?'active':''}" data-remove="${key}">${T('不限')}</button>`)+`<div class="facet" data-facet="${key}">${items.join('')}</div>`
}
function choice(k){
 const a=filters[k]
 let s=!a?T('不限'):a.size===1?optionLabel(k,[...a][0]):picked(a.size)
 if(k==='who'){
  const people=a&&chosenMembers(a)
  s=!people?T('按团体选择'):people.length===1?chosenName(people[0],a):picked(people.length)
 }
 return `<button class="openChoice ${a?'selected':''}" data-pick="${k}">${T(labels[k])}<small>${html(s)}</small>${icon('right')}</button>`
}
function commonOnly(){return filters.kind?.size===4&&common.every(k=>filters.kind.has(k))}
function markSection(){
 const side=$('side'),groups=$('filters').children
 let current=0
 for(const i of [2,3,4])if(side.scrollTop>=groups[i].offsetTop-3)current=i
 if(side.scrollTop>0&&side.scrollTop+side.clientHeight>=side.scrollHeight-2)current=4
 for(const b of $('shortcuts').children)b.toggleAttribute('aria-current',+b.dataset.section===current)
}
$('side').onscroll=markSection
$('shortcuts').onclick=e=>{
 const i=e.target.dataset.section
 if(i!=null)$('side').scrollTop=$('filters').children[i].offsetTop
}
function renderFilters(){
 const tools=`<button data-preset="common" class="push ${commonOnly()?'active':''}" title="${T('通常、活动、特典、BOX 限定')}">${T('常用')}</button><button data-invert="kind">${T('反选')}</button>`
 const kind=options.kind.map(({v,title})=>`<div class="kindRow row"><button class="kind" data-toggle="kind" data-v="${v}" aria-pressed="${!filters.kind||filters.kind.has(v)}">${tick}${T(title)}<small>${fmt(counts.kind[v])}</small></button><button class="only" data-only="${v}" aria-label="${T('只看')} ${T(title)}">${T('仅选')}</button></div>`).join('')
 const ability=['trigger','effect','lead','bonus']
 const other=['subSource','sid','lid','rate','threshold']
 $('filters').innerHTML=[
  group('rarity'),group('color'),group('team')+group('year')+['who','sub','tag','album'].map(choice).join(''),
  groupTitle('kind',tools)+kind,
  `<h3>${T('技能筛选')}</h3>`+ability.map(choice).join('')+`<button class="more" id="more" aria-expanded="${advanced}">${T('更多条件')}${icon(advanced?'close':'down',15)}</button>${advanced?other.map(choice).join(''):''}`
 ].map(s=>`<section class="group">${s}</section>`).join('')
 markSection()
}
function renderPills(){
 const pills=[]
 if(direct){
   pills.push('<button data-clear-query>'+T('全库编号直达 · 返回原筛选')+' '+icon('close')+'</button>')
 }else{
   for(const [k,a] of Object.entries(filters)){
     if(k==='kind'&&!eventFocusMode&&commonOnly())continue
     if(k==='who'&&a.size){
       const members=chosenMembers(a)
       if(members.length>3)pills.push(`<button data-remove="who">${T('角色')} · ${picked(members.length)} ${icon('close')}</button>`)
       else for(const m of members)pills.push(`<button data-remove="who" data-member="${m.key}">${html(chosenName(m,a))} ${icon('close')}</button>`)
     }else if(!a.size||a.size>3){
       pills.push(`<button data-remove="${k}">${T(labels[k])} · ${picked(a.size)} ${icon('close')}</button>`)
     }else for(const v of a){
       const prefix=['tag','bonus','lead','threshold','rate','sid','lid'].includes(k)?T(labels[k])+' · ':''
       pills.push(`<button data-remove="${k}" data-v="${html(v)}">${prefix}${html(optionLabel(k,v))} ${icon('close')}</button>`)
     }
   }
   if($('query').value.trim())pills.push(`<button data-clear-query>${html($('query').value)} ${icon('close')}</button>`)
 }
 $('pills').innerHTML=pills.join('')
}
let grouped=false,expanded=new Set(),visiblePeople=[]
function memberControl(m){
 const n=m.ids.filter(id=>draft.has(id)).length
 const state=n===0?'false':n===m.ids.length?'true':'mixed'
 const avatar=`<span class="memberPhoto${m.card.kind===7?' arenaPhoto':''}">${iconImage(m.card,'letter')}</span>`
 const total=m.ids.reduce((sum,id)=>sum+counts.who[id],0)
 const sub=n&&n<m.ids.length?T('部分版本'):cardCount(total)
 return `<button class="person" data-person="${m.key}" aria-pressed="${state}" title="${html(cardName(m.card))} · ${T('角色 ID')} ${m.ids.join('、')}">
  ${avatar}<span class="personInfo"><strong>${html(cardName(m.card))}</strong><small>${sub}</small></span>${tick}</button>`
}
function showGroups(words){
 const exact=words.length&&squads.find(g=>g.members.length&&locales.some(l=>norm(T(g.name,l))===words.join('')))
 visiblePeople=squads.map(g=>exact&&g!==exact?[]:g.members.filter(m=>words.every(w=>m.search.includes(w))))
 const visible=visiblePeople.flat()
 choiceVisible=visible.flatMap(m=>m.ids.map(v=>({v})))
 const chosen=chosenMembers(draft)
 $('choiceCount').textContent=picked(chosen.length)
 $('choiceList').innerHTML=visiblePeople.map((members,i)=>{
  if(!members.length)return ''
  const group=squads[i],isOpen=expanded.has(i)
  const chosenCount=members.filter(m=>m.ids.some(id=>draft.has(id))).length
  const full=members.every(m=>m.ids.every(id=>draft.has(id)))
   const caption=chosenCount?picked(chosenCount)+' / '+members.length:members.length+tr(i<8?' 人':' 项',i<8?' 人':' 件','')
  return `<section class="roster" data-roster="${i}">
    <div class="row rosterTop">
     <button data-expand="${i}" aria-expanded="${isOpen}" aria-controls="members-${i}">
      ${icon(isOpen?'down':'right',15)}<strong>${html(T(group.name))}</strong>
      <small class="${chosenCount?'hasChoice':''}">${caption}</small>
     </button>
     <button class="action" data-group-all="${i}" aria-label="${T(full?'取消全选':'全选')} ${html(T(group.name))}">${T(full?'取消全选':'全选')}</button>
    </div>
    <div class="members" id="members-${i}" ${isOpen?'':'hidden'}>${isOpen?members.map(memberControl).join(''):''}</div>
   </section>`
 }).join('')||'<div class="empty">'+T('没有匹配角色')+'</div>'
}
function refreshGroups(button){
 const list=$('choiceList'),top=list.scrollTop
 const key=button.getAttributeNames().find(k=>k.startsWith('data-'))
 const selector='['+key+'="'+button.getAttribute(key)+'"]'
 showChoices()
 list.scrollTop=top
 list.querySelector(selector)?.focus({preventScroll:true})
}
function togglePeople(members){
 const ids=members.flatMap(m=>m.ids)
 const full=ids.every(id=>draft.has(id))
 for(const id of ids)if(full)draft.delete(id);else draft.add(id)
}
function preferredGroups(){
 const chosen=chosenMembers(draft)
 const start=new Set(chosen.map(m=>rosterOrder.indexOf(m.group)))
 for(const team of filters.team||[])if(team!=='其他')start.add(rosterOrder.indexOf(team))
 return start
}
function setMode(byTeam){
 grouped=byTeam
 $('options').classList.toggle('byTeam',grouped)
 $('personMode').hidden=pickKey!=='who'
 for(const b of $('personMode').children)b.setAttribute('aria-pressed',grouped===(b.dataset.mode==='group'))
 $('optionQuery').value=''
 $('optionQuery').parentElement.hidden=!searchablePickers.has(pickKey)
 $('optionQuery').placeholder=T(grouped?'搜索团体、角色名或别名':pickKey==='who'?'输入角色 ID 或搜索角色名':pickKey==='album'?'搜索套卡名称、团队或系列 ID':'搜索选项')
 if(grouped)expanded=preferredGroups()
 showChoices()
 $('choiceList').scrollTop=0
 if(grouped&&expanded.size){
   const first=$('choiceList').querySelector('[aria-expanded=true]')
   if(first)first.scrollIntoView({block:'nearest'})
 }
}
$('personMode').onclick=e=>{
 const mode=e.target.dataset.mode
 if(mode&&(mode==='group')!==grouped)setMode(mode==='group')
}
let category='全部'
$('specialCategories').onclick=e=>{
 const next=e.target.dataset.category
 if(!next)return
 category=next
 for(const b of $('specialCategories').children)b.setAttribute('aria-pressed',b.dataset.category===category)
 showChoices()
 $('choiceList').scrollTop=0
}
function openPicker(key){
 pickKey=key;draft=new Set(filters[key]||[])
 category='全部'
 $('specialCategories').hidden=key!=='tag'
 $('choiceList').classList.toggle('special',key==='tag')
 if(key==='tag')$('specialCategories').innerHTML=['全部',...Object.keys(specialGroups)].map(name=>
   `<button class="chip" data-category="${name}" aria-pressed="${name===category}">${T(name)}</button>`).join('')
 $('optionName').textContent=T(labels[key])
 $('options').showModal()
 setMode(key==='who')
 if(grouped)$('personMode').firstElementChild.focus()
 else if(searchablePickers.has(key))$('optionQuery').focus()
 else $('choiceList').querySelector('button')?.focus()
}
function showChoices(){
 const words=$('optionQuery').value.trim().split(/\s+/).filter(Boolean).map(norm)
 if(grouped)return showGroups(words)
 const id=pickKey==='who'&&words.length===1&&words[0].match(/^(?:id:?)?(\d+)$/)
 choiceVisible=options[pickKey].filter(o=>{
   if(pickKey==='tag'&&category!=='全部'&&specialGroupByTag.get(o.v)!==category)return false
   return id?o.v===id[1]:words.every(w=>o.search.includes(w))
 })
 $('choiceList').innerHTML=choiceVisible.map(o=>`<button class="choice" data-opt="${html(o.v)}" aria-pressed="${draft.has(o.v)}">${tick}${html(optionLabel(pickKey,o.v))}<small>${cardCount(counts[pickKey][o.v]||0)}</small></button>`).join('')||'<div class="empty">'+T('没有匹配选项')+'</div>'
 $('choiceCount').textContent=picked(draft.size)
}
$('optionQuery').oninput=()=>{
 if(grouped)expanded=$('optionQuery').value.trim()?new Set(squads.keys()):preferredGroups()
 showChoices();$('choiceList').scrollTop=0
}
$('choiceList').onclick=e=>{
 if(grouped){
  const b=e.target.closest('button')
  if(!b)return
  const {person,expand,groupAll}=b.dataset
  if(expand!=null){
   if(expanded.has(+expand))expanded.delete(+expand);else expanded.add(+expand)
  }else if(person)togglePeople([memberById.get(person)])
  else if(groupAll!=null)togglePeople(visiblePeople[+groupAll])
  refreshGroups(b)
  if(expand!=null&&expanded.has(+expand)){
   const row=$('members-'+expand).parentElement
   if(row.offsetHeight<=$('choiceList').clientHeight)row.scrollIntoView({block:'nearest'})
   else row.scrollIntoView({block:'start'})
  }
  return
 }
 const b=e.target.closest('[data-opt]');if(!b)return
 const v=b.dataset.opt
 if(draft.has(v))draft.delete(v);else draft.add(v)
 b.setAttribute('aria-pressed',draft.has(v));$('choiceCount').textContent=picked(draft.size)
}
document.querySelectorAll('[data-bulk]').forEach(b=>b.onclick=()=>{
 const mode=b.dataset.bulk
 for(const o of choiceVisible){
  if(mode==='clear'||(mode==='invert'&&draft.has(o.v)))draft.delete(o.v)
  else draft.add(o.v)
 }
 showChoices()
})
$('confirm').onclick=()=>{
 if(pickKey!=='tag'&&draft.size===options[pickKey].length)delete filters[pickKey];else filters[pickKey]=draft
 $('options').close();change()
}
$('unlimit').onclick=()=>{delete filters[pickKey];$('options').close();change()}

function sortVal(c){
 if(order===0)return c.no
 if(order===1)return rarities.indexOf(c.rarity)
 if(order===2)return colors.indexOf(c.color)
 if(order===3)return c.who
 return c.stats[Math.floor((order-4)/3)]?.[2+(order-4)%3]
}
function compare(a,b){
 const x=sortVal(a),y=sortVal(b)
 if((x==null)!==(y==null))return x==null?1:-1
 return dir*(x-y)||rarities.indexOf(a.rarity)-rarities.indexOf(b.rarity)||a.no-b.no
}
function matchWord(c,w){
 if(['合卡','双人合卡','ペア','ペアカード','pair'].includes(w))return duoById.has(c.id)
 const sid=w.match(/^(技能|主唱|skill|leader):(\d+)$/)
 if(sid)return c[['技能','skill'].includes(sid[1])?'sid':'lid']===+sid[2]
 return searchText[c.id].includes(w)
}
function search(){
 const q=$('query').value.normalize('NFKC').trim()
 const key=q.match(/^(?:(unit_id|id|no\.?|#)\s*:?\s*)?(\d+)$/i)
 const old=direct;direct=!!key
 alternateCount=0
 if(direct&&!old)beforeDirect={page,id:selected?.id,artIndex,top:$('results').scrollTop}
 if(key){
  const lookup=['id','unit_id'].includes(key[1]?.toLowerCase())?byId:byNo
  const hit=lookup.get(Number(key[2]));found=hit?[hit]:[]
 }else{
  const words=q.split(/\s+/).filter(Boolean).map(norm)
  const checks=Object.entries(filters)
  const matches=(c,fields)=>fields.every(([k,a])=>c.fields[k].some(x=>a.has(x)))&&words.every(w=>matchWord(c,w))
  found=cards.filter(c=>matches(c,checks)).sort(compare)
  if(!found.length&&filters.kind){
    const other=checks.filter(([k])=>k!=='kind')
    alternateCount=cards.filter(c=>matches(c,other)).length
  }
 }
 const restore=!direct&&old&&!q&&beforeDirect
 page=restore?Math.min(last(),restore.page):0
 if(restore){selected=byId.get(restore.id);artIndex=restore.artIndex}
 renderPills();renderPage(!!restore)
 if(restore)$('results').scrollTop=restore.top
}
function change(){
 if(direct){$('query').value='';beforeDirect=null}
 renderFilters();search()
}
function reset(){
 filters={kind:new Set(initialKinds)}
 if(eventFocusMode&&eventTeam)filters.team=new Set([eventTeam])
 $('query').value='';beforeDirect=null;order=0;dir=-1;$('order').value='0'
 $('side').scrollTop=0;change()
}
function controls(e){
 const b=e.target.closest('button')
 if(!b)return
 const {pick,toggle,v,remove,preset,invert,only}=b.dataset
 if(pick)return openPicker(pick)
 if(b.id==='more'){advanced=!advanced;renderFilters();if(advanced)$('side').scrollTop=$('side').scrollHeight;return}
 if(b.hasAttribute('data-clear-query')){$('query').value='';search();return}
 if(only)filters.kind=new Set([only])
 else if(preset)filters.kind=new Set(common)
 else if(invert){
   const all=options[invert].map(x=>x.v)
   filters[invert]=new Set(all.filter(v=>filters[invert]&&!filters[invert].has(v)))
   if(filters[invert].size===all.length)delete filters[invert]
 }else if(toggle){
   const a=filters[toggle]??new Set(toggle==='kind'?options.kind.map(x=>x.v):[])
   if(a.has(v))a.delete(v);else a.add(v)
   filters[toggle]=a
   if((a.size===0&&(toggle!=='kind'||eventFocusMode))||a.size===options[toggle].length)delete filters[toggle]
 }else if(remove){
   const a=filters[remove]
   if(remove==='kind'&&(!v||a?.size===1)){
     if(eventFocusMode)delete filters.kind
     else filters.kind=new Set(common)
   }
   else if(remove==='who'&&b.dataset.member){
     memberById.get(b.dataset.member).ids.forEach(id=>a.delete(id))
     if(!a.size)delete filters.who
   }else if(v&&a?.size>1)a.delete(v);else delete filters[remove]
 }else return
 change()
}
$('filters').onclick=controls;$('pills').onclick=controls
$('clear').onclick=reset
$('guide').onclick=()=>$('help').showModal()
$('find').onsubmit=e=>{
 e.preventDefault();search()
 if(found.length===1&&compact())openDrawer('detail')
}
$('query').oninput=e=>{if(!e.isComposing)search()}
$('query').oncompositionend=()=>search()
$('order').onchange=e=>{order=+e.target.value;search()}
$('dir').onclick=()=>{dir*=-1;search()}
$('views').onclick=e=>{
 const b=e.target.closest('[data-view]');if(!b)return
 view=b.dataset.view
 $('views').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b))
 renderPage(true);reveal()
}
const cardURL=c=>'https://card.ganbaru.by/card/v4/'+c+'.png'
function face(c){
 return `<span class="face ${c.color}${c.kind===7?' arenaFace':''}">${iconImage(c)}${attribute(c.color)}</span>`
}
const rarity=c=>`<span class="rarity ${c.rarity}">${c.rarity}</span>`
const last=()=>Math.max(0,Math.ceil(found.length/size)-1)
function tile(c){
 const title=[cardName(c),cardTitle(c),language==='zh-CN'&&addedTitles.has(c.id)?'中文补译 · '+c.title:'',c.color,T(kinds[c.kind]),T(c.sub),T(c.subSource),'ID '+c.id].filter(Boolean).join(' · ')
 return `<button class="tile ${c.color}" data-id="${c.id}" aria-label="No.${c.no} ${html(cardName(c))} ${c.rarity} ${c.color}" aria-pressed="${c===selected}" title="${html(title)}">
   <span class="row">${rarity(c)}<span class="no">No.${c.no}</span></span>${face(c)}
   <strong>${html(cardName(c))}</strong><span class="caption">${html(cardTitle(c)||T(kinds[c.kind]))}</span>
 </button>`
}
function table(rows){
 const idx=order<4?2:Math.floor((order-4)/3)
 return `<table><thead><tr><th>${T('头像')}</th><th>${T('相册 / ID')}</th><th>${T('角色 / 种类')}</th><th>${T('小队 / 来源')}</th><th>${T('属性')}</th><th>${T('等级')}</th><th>HP</th><th>Smile</th><th>Pure</th><th>Cool</th><th>${T('技能 / 主唱')}</th></tr></thead><tbody>${rows.map(c=>{
   const stats=c.stats[idx]||c.stats[0]
   return `<tr data-id="${c.id}" aria-selected="${selected===c}"><td>${face(c)}</td><td>No.${c.no}<small>ID ${c.id}</small></td>
   <td><button class="ellipsis">${html(cardName(c))}</button><small>${T(kinds[c.kind])}</small></td>
   <td>${html(T(c.sub))}<small>${T(c.subSource)}</small></td><td>${rarity(c)}<small>${c.color}</small></td>
   <td>Lv.${stats[0]}</td>${stats.slice(1).map(n=>'<td>'+n+'</td>').join('')}<td>${T(effects[c.effect])}<small>${leaderHTML(c)}</small></td></tr>`
 }).join('')}</tbody></table>`
}
function renderPage(keep=false){
 const rows=found.slice(page*size,(page+1)*size)
 if(!rows.includes(selected)){selected=rows[0]||null;artIndex=idolizedOnly(selected)?1:0}
 $('count').textContent=cardCount(found.length)
 $('dir').innerHTML=icon(dir===1?'asc':'desc')
 $('dir').title=T(dir===1?'升序':'降序')
 $('dir').setAttribute('aria-label',$('dir').title)
 $('results').innerHTML=!rows.length?
 `<div class="empty">${icon('search',38)}<h3>${T(direct?'此编号没有对应卡片':'没有符合条件的卡片')}</h3>
 <span>${T(direct?'纯数字查相册编号，内部编号请用 ID:数字':alternateCount?'请在「卡片种类」中勾选其他符合条件的种类。':'请检查关键词，或移除部分条件。')}</span>
 <button id="recover" class="primary">${T(direct?'返回原筛选':'重置筛选')}</button></div>`:
 view==='tiles'?'<div class="tiles">'+rows.map(tile).join('')+'</div>':table(rows)
 if(!keep)$('results').scrollTop=0
 renderPager();detail()
 if(eventFocusMode)markEventFocus()
}
function renderPager(){
 const end=last()
 const anchors=unique([0,1,2,page-1,page,page+1,end-2,end-1,end].filter(i=>i>=0&&i<=end)).sort((a,b)=>a-b)
 const jump=(p,content,label)=>`<button data-page="${p}" aria-label="${label}" ${p===page?'aria-current="page"':''} ${p<0||p>end?'disabled':''}>${content}</button>`
 const number=p=>jump(p,p+1,tr('第 '+(p+1)+' 页',(p+1)+' ページ','Page '+(p+1)))
 const links=anchors.map((p,i)=>{
   const gap=i?p-anchors[i-1]-1:0
   const between=gap===1?number(p-1):gap>1?'<span aria-hidden="true">…</span>':''
   return between+number(p)
 }).join('')
 $('pager').innerHTML=!found.length?'':`<div class="row pageLinks">
   ${jump(page-1,icon('left',16),T('上一页'))}${links}${jump(page+1,icon('right',16),T('下一页'))}
 </div><div class="row pageTools">
   <select id="size" aria-label="${T('每页张数')}">${[24,48,96].map(n=>`<option ${n===size?'selected':''} value="${n}">${n} / ${T('页')}</option>`).join('')}</select>
   <label class="jump" for="jump">${T('跳至')}</label><input id="jump" inputmode="numeric" enterkeyhint="go" aria-label="${T('输入页码后回车')}" value="${page+1}">
 </div>`
}
$('pager').onclick=e=>{
 const b=e.target.closest('[data-page]');if(!b)return
 page=+b.dataset.page;renderPage()
}
$('pager').onchange=e=>{
 if(e.target.id==='size'){
  size=+e.target.value;page=Math.floor(found.indexOf(selected)/size);renderPage();reveal()
 }
}
$('pager').onkeydown=e=>{
 if(e.target.id==='jump'&&e.key==='Enter'){
  const p=Number(e.target.value)
  if(Number.isInteger(p)&&p>=1&&p<=last()+1){page=p-1;renderPage()}
  else e.target.value=page+1
 }
}
function reveal(){
 $('results').querySelector('[data-id="'+selected?.id+'"]')?.scrollIntoView({block:'nearest',inline:'nearest'})
}
function selectCard(c,scroll=false){
 if(!c)return
 const newPage=Math.floor(found.indexOf(c)/size)
 selected=c;artIndex=idolizedOnly(c)?1:0
 if(newPage!==page){page=newPage;renderPage()}
 else{
  $('results').querySelectorAll('[data-id]').forEach(e=>e.setAttribute(view==='tiles'?'aria-pressed':'aria-selected',+e.dataset.id===c.id))
  detail()
 }
 if(scroll)reveal()
}
$('results').onclick=e=>{
 if(e.target.closest('#recover')){
   if(!direct)reset()
   else{$('query').value='';search()}
   return
 }
 const b=e.target.closest('[data-id]')
 if(b){selectCard(byId.get(+b.dataset.id));if(compact())openDrawer('detail')}
}

function maxCardLevel(c){
 const base=growth[c.pattern].length
 return c.rarity==='UR'&&base===100?base+limitGrowth[1].length-1:base
}
function statsAt(c,lv,curve=limitCurve){
 if(!Number.isInteger(lv)||lv<1||lv>maxCardLevel(c))return null
 // Base rows start at Lv.1. Both limit tables include Lv.100 at offset 0.
 const diff=lv>100?limitGrowth[curve][lv-100]:growth[c.pattern][lv-1]
 return c.stats.at(-1).slice(1).map((n,i)=>n-diff[i])
}
function previewLevel(c,skill){
 if(skill)return c.sid?Math.min(skillLevel,skillLevels[c.sid].length):0
 return customLevel==null?c.stats[Math.min(level,c.stats.length-1)][0]:Math.min(customLevel,maxCardLevel(c))
}
function levelControls(c,skill){
 const title=T(skill?'技能':'基础属性')
 if(skill&&!c.sid)return `<h3>${title}</h3>`
 const cap=skill?skillLevels[c.sid].length:maxCardLevel(c)
 const lv=previewLevel(c,skill),id=skill?'skillLevel':'cardLevel'
 const options=skill?[1,8,16]:c.stats.map(row=>row[0])
 const label=T(skill?'技能等级':'卡片等级'),range=label+' · 1–'+cap
 const buttons=options.map((n,i)=>`<button ${skill?'data-skill-level="'+n+'"':'data-level="'+i+'"'} aria-pressed="${lv===n}" ${n>cap?'disabled title="'+range+'"':''}>Lv.${n}</button>`)
 return `<div class="row levelHead"><h3>${title}</h3>
  <div class="row level push">${buttons.join('')}
   <label class="levelField" title="${range}">
    <input id="${id}" type="number" inputmode="numeric" enterkeyhint="done" min="1" max="${cap}" step="1" value="${lv}" aria-label="${label}" aria-describedby="${id}Error" ${cap===1?'disabled':''}>
    <span aria-hidden="true">/ ${cap}</span>
   </label>
  </div></div>
  <div class="levelError" id="${id}Error" role="alert" hidden></div>`
}
function skillInfo(c,lv){
 if(!c.sid)return T('无技能')
 const [n,chance,amount,duration,limit,exp]=skillLevels[c.sid][lv-1]
 const when=({0:'',1:tr('每 '+n+' 秒',n+'秒ごと','Every '+n+' s'),
  3:tr('每 '+n+' 个节奏图标','リズムアイコン'+n+'個ごと','Every '+n+' icons'),
  4:tr('每 '+n+' COMBO',n+'コンボごと','Every '+n+' combo'),
  5:tr('每 '+n+' 分',n+'点ごと','Every '+n+' pts.'),
  6:tr('每 '+n+' 个 PERFECT','PERFECT '+n+'回ごと','Every '+n+' PERFECTs'),
  12:tr('每 '+n+' 个星星 PERFECT','スターPERFECT '+n+'回ごと','Every '+n+' star PERFECTs'),
  100:T('连锁发动')})[c.trigger]
 const value=c.effect===0?(exp?' +'+exp:''):
   [2000,2600].includes(c.effect)?' ×'+amount:
   [2100,2400].includes(c.effect)?'':amount?' '+amount:''
 return [when,c.trigger?chance+tr('% 概率','%の確率','% chance'):'',T(effects[c.effect])+value,
  duration?duration+tr(' 秒','秒',' s'):'',
  limit?tr('最多 '+limit+' 次','最大'+limit+'回','Up to '+limit+' times'):''].filter(Boolean)
  .map(text=>`<span class="skillPart">${html(text)}</span>`).join(' · ')
}
function renderStats(c,lv){
 const [hp,...vals]=statsAt(c,lv)
 const max=Math.max(...vals,1)
 const idx=c.stats.findIndex(row=>row[0]===lv)
 const caption=['初始',idolizedOnly(c)?'觉醒':'未觉醒满级','觉醒满级'][idx]
 const curve=lv>100?`<select id="limitCurve" aria-label="${T('突破曲线')}" title="${T('突破曲线')}">
   ${Object.keys(limitGrowth).map(id=>`<option value="${id}" ${limitCurve===+id?'selected':''}>${T('突破曲线')} ${id}</option>`).join('')}</select>`:''
 $('statResult').innerHTML=`<div class="meters">${vals.map((n,i)=>`<span>${colors[i]}</span><i><span class="${colors[i]}" style="width:${100*n/max}%"></span></i><b>${n}</b>`).join('')}</div>
 <p class="row"><span>HP　<b>${hp}</b></span><span class="push faint">${curve}${caption?T(caption)+' · ':''}Lv.${lv}</span></p>`
}
function renderSkill(c,lv){
 const boosted=lv>c.skillCap
 $('skillResult').innerHTML=`${c.sid?`<div class="row skillName">
   <strong${translationHint(addedSkills.has(c.sid),c.skill)}>${html(skillName(c))}</strong>
   <span class="push faint">Lv.${lv} · ID ${c.sid}</span></div>`:''}
   <p>${boosted?`<span class="boosted">${T('临时提升')}</span> `:''}${skillInfo(c,lv)}</p>`
}
// Repaint only the numbers while typing. Replacing the input loses focus and
// prevents entering two- or three-digit levels on mobile keyboards.
function refreshLevel(skill){
 const c=selected,lv=previewLevel(c,skill)
 const input=$(skill?'skillLevel':'cardLevel')
 if(input){
   if(input!==document.activeElement)input.value=lv
   for(const b of input.closest('.level').querySelectorAll('button')){
    const target=skill?+b.dataset.skillLevel:c.stats[+b.dataset.level][0]
    b.setAttribute('aria-pressed',target===lv)
   }
 }
 if(skill)renderSkill(c,lv)
 else renderStats(c,lv)
}
function editLevel(input){
 const skill=input.id==='skillLevel',n=input.valueAsNumber
 const valid=/^\d+$/.test(input.value)&&input.validity.valid
 const error=$(input.id+'Error')
 input.setAttribute('aria-invalid',!valid)
 error.hidden=valid
 if(!valid){
   error.textContent=tr('请输入 1–'+input.max+' 的整数','1～'+input.max+' の整数を入力してください','Enter a whole number from 1 to '+input.max)
   return
 }
 if(skill)skillLevel=n
 else customLevel=n
 refreshLevel(skill)
}
function rankControls(c){
 const hasTwoImages=c.art[0]!==c.art[1]
 if(idolizedOnly(c)){
   return `<div class="row rankToggle">
    <button data-art="1" disabled aria-pressed="true" aria-label="${T('仅觉醒')}" title="${T('仅觉醒')}">${T('觉醒')}</button>
    ${hasTwoImages?`<button class="action" data-switch-art>${T('切换卡面')}</button>`:''}
   </div>`
 }
 return hasTwoImages?`<div class="row rankToggle"><button data-art="0" aria-pressed="${!artIndex}">${T('通常')}</button><button data-art="1" aria-pressed="${!!artIndex}">${T('觉醒')}</button></div>`:''
}
function pairButton(c){
 const duo=duoById.get(c.id)
 if(!duo)return ''
 const partner=byId.get(duo[0].ids.find(id=>id!==c.id))
 return `<button id="viewPair" aria-label="${T('查看合卡')}" aria-haspopup="dialog" aria-controls="pairDialog">
   ${icon('duo',17)}<strong>${T('查看合卡')}</strong>
   <span class="ellipsis">No.${partner.no} ${html(cardName(partner))}</span>${icon('right',14)}
 </button>`
}
function showZoom(img){
 $('big').alt=img.alt
 $('big').src=img.src
 $('zoom').showModal()
}
function renderPair(index){
 const views=duoById.get(selected.id)
 const shared=views.length===1
 const view=views[index]
 const pair=view.ids.map(id=>byId.get(id))
 $('pairModes').hidden=shared
 $('sharedLabel').hidden=!shared
 for(const b of $('pairModes').children)b.setAttribute('aria-pressed',+b.dataset.pairRank===index)
 $('pairNames').innerHTML=pair.map(c=>`<div class="pairMember ${c.color}">
  <div class="row">${attribute(c.color)}<strong>${html(cardName(c))}</strong>${c===selected?'<small>'+T('当前')+'</small>':''}</div>
  <span>No.${c.no} · ID ${c.id}</span></div>`).join('')
 const stage=$('pairStage')
 stage.classList.toggle('shared',shared)
 stage.innerHTML=`<span class="faint">${T('正在加载合卡…')}</span>
   <button id="pairZoom" aria-label="${T('放大合卡')}" hidden><img id="pairImage" alt=""><span>${icon('zoom',17)}</span></button>`
 const img=$('pairImage')
 img.alt=pair.map(c=>'No.'+c.no+' '+cardName(c)).join(' × ')+' · '+T(shared?'共用插图':index?'觉醒合卡':'通常合卡')
 img.onload=()=>{
   if(!img.isConnected)return
   stage.firstElementChild.hidden=true
   $('pairZoom').hidden=false
 }
 img.onerror=()=>{
   if(!img.isConnected)return
   stage.innerHTML=`<div class="fail">${T('合卡图片加载失败，请检查网络。')}<button class="action" id="pairRetry">${T('重新加载')}</button></div>`
   $('pairRetry').onclick=()=>renderPair(index)
 }
 $('pairZoom').onclick=()=>showZoom(img)
 img.src=images[view.key]||'https://card.ganbaru.by/'+view.path
}
$('pairModes').onclick=e=>{
 const rank=e.target.closest('[data-pair-rank]')?.dataset.pairRank
 if(rank!=null)renderPair(+rank)
}
$('pairDialog').onclose=()=>$('pairStage').replaceChildren()
// Temporary artwork is scoped to one artwork ID and this document only.
const localCardArt=new Map()
function localPreviewButton(id,anchor){
 const button=document.createElement('button')
 button.className='action';button.type='button'
 button.id='localPreview';button.textContent='临时预览本地卡面'
 const file=document.createElement('input')
 file.type='file';file.hidden=true;file.accept='image/png,image/jpeg,image/webp'
 button.onclick=()=>file.click()
 file.onchange=async()=>{
  const chosen=file.files[0]
  if(!chosen)return
  try{
   if(!['image/png','image/webp','image/jpeg'].includes(chosen.type))throw Error()
   const url=await new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result);reader.onerror=reject
    reader.readAsDataURL(chosen)
   })
   const img=new Image()
   img.src=url
   await img.decode()
   if(!anchor.isConnected)return
   localCardArt.set(id,url)
   detail()
  }catch{
   file.value=''
   button.textContent='图片无法打开，请重选'
  }
 }
 anchor.append(button,file)
}
function detail(){
 const c=selected,idx=found.indexOf(c)
 const top=`<div class="panelTitle row"><span>${icon('card')}</span><h2>${T('卡片详情')}</h2><span class="push faint">${c?fmt(idx+1)+' / '+fmt(found.length):''}</span>
 <button class="navbtn" data-step="-1" aria-label="${T('上一张')}" ${idx<1?'disabled':''}>${icon('left',15)}</button><button class="navbtn" data-step="1" aria-label="${T('下一张')}" ${idx<0||idx===found.length-1?'disabled':''}>${icon('right',15)}</button><button id="closeDetail" class="mobile" aria-label="${T('关闭详情')}">${icon('close')}</button></div>`
 if(!c){$('detail').innerHTML=top+'<div class="empty">'+T('请选择一张卡片')+'</div>';return}
 const [school,birth,cv]=memberBio(c.who)
 const albums=c.album.filter(v=>series[v])
 const id=c.art[artIndex],local=eventFocusMode&&localCardArt.get(id)
 const src=local||images['c'+id]||cardURL(id)
 $('detail').innerHTML=top+`
 <div class="stage ${c.color}">
   <div class="art" id="art"><img id="cardimg" alt="${html(cardName(c))} No.${c.no}" src="${src}">
   <button id="expand" aria-label="${T('放大卡面')}" title="${T('放大卡面')}">${icon('zoom',16)}</button></div>
   ${pairButton(c)}
 </div>
 ${rankControls(c)}
 <div id="profile">
   <div class="row"><h2>${html(cardName(c))}</h2><span class="push faint">No.${c.no} · ID ${c.id}</span></div>
   <p${translationHint(addedTitles.has(c.id),c.title)}>${html(cardTitle(c)||T(c.usage))}</p>
   <div class="row tags"><span class="badge ${c.rarity}">${c.rarity}</span><span class="badge colored ${c.color}">${attribute(c.color)} ${c.color}</span><span class="badge">${T(kinds[c.kind])}</span><span class="badge">${html(T(c.team))}</span></div>
   <p id="squad">${T('小队')}　<strong>${html(T(c.sub))}</strong> <span class="badge ${c.subSource==='补充分类'?'supplement':''}">${T(c.subSource)}</span></p>
   <div id="statBlock" class="stats">${levelControls(c,false)}<div id="statResult" aria-live="polite"></div></div>
   <div id="skillBlock" class="notes">${levelControls(c,true)}<div id="skillResult" aria-live="polite"></div></div>
   <div class="notes"><div class="row"><h3>${T('主唱技能')}</h3><span class="push faint">${c.lid?'ID '+c.lid:''}</span></div>
   ${c.lead?'<strong>'+html(leaderName(c))+'</strong>':''}<p id="leaderEffect">${leaderHTML(c)}</p></div>
   <div class="notes"><h3>${T('社员资料')}</h3><p>${html([T(c.team),T(c.year)].join(' · '))}</p>
   <p>${T('原始小队')}　${html(c.originalSub||T('无'))}</p>
   ${c.subReason?'<p>'+html([c.subTeam!==c.team?T(c.subTeam):'',T(c.subReason)].filter(Boolean).join(' · '))+'</p>':''}
   <p>${html([school,birth,cv?'CV '+cv:''].filter(Boolean).join(' · '))}</p>
   <p>${T('内部 ID')}　${c.id}　·　${T('角色 ID')}　${c.who}</p>
   <p>${T('卡面 ID')}　${id}　·　${T(c.usage)}</p></div>
   <div class="notes"><h3>${T('所属套卡')}</h3>${albums.map(id=>`<p><button class="action" data-album="${id}"${translationHint(zh.series[id],series[id][0])}>${html(seriesName(id))} ${icon('right',14)}</button></p>`).join('')||'<p>'+T('未收录套卡')+'</p>'}</div>
 </div>`
 if(eventFocusMode)syncEventFocus()
 const img=$('cardimg')
 img.onerror=()=>{
  if(!img.isConnected)return
  $('art').innerHTML=`<div class="fail">${face(c)}<span>${T('卡面未能加载')}</span><button class="action" id="retry">${T('重新加载')}</button></div>`
  if(eventFocusMode){
   const fallback=$('art').querySelector('.fail')
   $('retry').previousElementSibling.textContent=T('卡面未能加载')+' · '+id
   localPreviewButton(id,fallback)
  }
 }
 if(eventFocusMode){
  if(local){
   const note=document.createElement('div')
   note.className='localNote';note.textContent='本地预览 · 卡面 '+id+' · 不保存'
   const clear=document.createElement('button')
   clear.type='button';clear.className='action';clear.textContent='恢复原图'
   clear.onclick=()=>{localCardArt.delete(id);detail()}
   note.append(clear)
   $('art').closest('.stage').after(note)
  }else{
   setTimeout(()=>{
    if(img.isConnected&&!img.complete){
     const slow=document.createElement('div')
     slow.className='localNote';slow.textContent='卡面 '+id+' 加载较慢'
     $('art').closest('.stage').after(slow)
     localPreviewButton(id,slow)
     img.addEventListener('load',()=>slow.remove(),{once:true})
     img.addEventListener('error',()=>slow.remove(),{once:true})
    }
   },4500)
  }
  img.onload=()=>img.classList.add('ready')
  if(img.complete&&img.naturalWidth)img.onload()
 }
 if(img.complete&&!img.naturalWidth)img.onerror()
 refreshLevel(false);refreshLevel(true);$('detail').scrollTop=0
}
$('detail').oninput=e=>{
 if(e.target.matches('.levelField input'))editLevel(e.target)
}
$('detail').onchange=e=>{
 if(e.target.id==='limitCurve'){
   limitCurve=+e.target.value
   renderStats(selected,previewLevel(selected,false))
 }
}
$('detail').addEventListener('focusin',e=>{
 const input=e.target
 if(!input.matches('.levelField input'))return
 const saved={level,customLevel,skillLevel}
 input.select()
 input.onblur=()=>{
   if(!input.isConnected)return
   if(input.getAttribute('aria-invalid')==='true'){
     level=saved.level;customLevel=saved.customLevel;skillLevel=saved.skillLevel
     $(input.id+'Error').hidden=true
     input.removeAttribute('aria-invalid')
     refreshLevel(input.id==='skillLevel')
   }
   input.value=previewLevel(selected,input.id==='skillLevel')
 }
})
$('detail').onkeydown=e=>{
 const input=e.target
 if(!input.matches('.levelField input'))return
 if(e.key==='Escape'||e.key==='Enter'){
   e.preventDefault();e.stopPropagation()
   if(e.key==='Escape')input.setAttribute('aria-invalid','true')
   else if(input.getAttribute('aria-invalid')==='true'){input.select();return}
   input.blur()
 }
}
$('detail').onclick=e=>{
 const b=e.target.closest('button')||e.target.closest('#cardimg')
 if(!b||b.disabled)return
 const {art,step,level:lv,album}=b.dataset
 if(b.hasAttribute('data-switch-art')){artIndex=1-artIndex;detail()}
 if(art!=null){artIndex=+art;detail()}
 if(step)selectCard(found[found.indexOf(selected)+Number(step)],true)
 if(lv!=null){level=+lv;customLevel=null;refreshLevel(false)}
 if(b.dataset.skillLevel!=null){skillLevel=+b.dataset.skillLevel;refreshLevel(true)}
 if(album){
  filters={album:new Set([album])};$('query').value='';beforeDirect=null;closeDrawer();change()
 }
 if(b.id==='viewPair'){
  const views=duoById.get(selected.id)
  renderPair(views.length===1?0:artIndex)
  $('pairDialog').showModal()
 }
 if(b.id==='expand'||b.id==='cardimg')showZoom($('cardimg'))
 if(b.id==='retry')detail()
 if(b.id==='closeDetail')closeDrawer()
}
const compact=()=>matchMedia(eventFocusMode?'(max-width:939px)':'(max-width:1120px)').matches
function openDrawer(id){
 closeDrawer();$(id).classList.add('open');$('shade').hidden=false
 $('center').inert=true
 $(id==='side'?'closeSide':'closeDetail').focus({preventScroll:true})
}
function closeDrawer(){
 $('shade').hidden=true;$('center').inert=false
 $('side').classList.remove('open');$('detail').classList.remove('open')
}
$('openSide').onclick=()=>openDrawer('side')
$('closeSide').onclick=$('shade').onclick=closeDrawer
$('apply').onclick=()=>{closeDrawer();if(found.length===1)openDrawer('detail')}
for(const q of [eventFocusMode?'(max-width:939px)':'(max-width:1120px)','(max-width:815px)'])matchMedia(q).addEventListener('change',closeDrawer)
document.querySelectorAll('dialog').forEach(d=>d.onclick=e=>{
 if(e.target.closest('[data-dismiss]'))d.close()
 if(e.target===d){
  const r=d.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close()
 }
})
document.addEventListener('keydown',e=>{
 if(document.querySelector('dialog[open]'))return
 if(e.key==='Escape'&&!$('shade').hidden){closeDrawer();return}
 if(e.target.matches('input,select')||e.altKey||e.ctrlKey||e.metaKey)return
 if(e.key==='/'){e.preventDefault();closeDrawer();$('query').focus()}
 if((e.key==='ArrowRight'||e.key==='ArrowLeft')&&!$('side').classList.contains('open')){
   const next=found[found.indexOf(selected)+(e.key==='ArrowRight'?1:-1)]
   if(next){e.preventDefault();selectCard(next,true)}
 }
})
// The event editor reuses the catalog. A preview never changes the saved lineup.
let eventPort=null,eventMulti=true,eventIds=[]
function markEventFocus(){
 for(const tile of $('results').querySelectorAll('[data-id]')){
  const i=eventIds.indexOf(Number(tile.dataset.id))
  const slot=tile.querySelector('.face')
  if(!slot)continue
  const old=slot.querySelector('.eventTick')
  if(i<0){old?.remove();continue}
  const tag=old||document.createElement('span')
  tag.className='eventTick'
  tag.textContent='✓ '+(i+1)
  tag.setAttribute('aria-label','焦点卡 '+(i+1))
  if(!old)slot.append(tag)
 }
}
function syncEventFocus(){
 if(!selected||!$('profile'))return
 let pick=$('eventFocusPick')
 if(!pick){
  pick=document.createElement('button')
  pick.type='button';pick.id='eventFocusPick'
  $('detail').querySelector('.panelTitle').after(pick)
  pick.onclick=()=>{
   if(!eventPort||!selected||!byId.has(selected.id))return
   pick.disabled=true
   eventPort.postMessage({id:selected.id,no:selected.no,action:eventIds.includes(selected.id)?'remove':'add'})
  }
 }
 const i=eventIds.indexOf(selected.id)
 const replace=eventIds.findIndex(id=>!eventMulti||byId.get(id)?.who===selected.who)
 pick.className=i>=0?'eventChosen':'primary'
 pick.disabled=!eventPort||!byId.has(selected.id)
 pick.textContent=i>=0?'✓ 已选为焦点卡 '+(i+1)+' · 移除':
  replace>=0?'替换焦点卡 '+(replace+1)+' · No.'+byId.get(eventIds[replace]).no:
  eventMulti?'＋ 加入焦点卡':'设为焦点卡'
}
if(eventFocusMode){
 const target=location.origin==='null'?'*':location.origin
 window.addEventListener('message',function connectFocus(event){
  if(event.source!==parent||event.origin!==location.origin||event.data!=='npps4-focus-v2'||!event.ports[0])return
  window.removeEventListener('message',connectFocus)
  eventPort=event.ports[0]
  eventPort.onmessage=({data})=>{
   if(!Array.isArray(data?.focus))return
   eventIds=data.focus.filter(id=>byId.has(id))
   eventMulti=data.multi!==false
   const nextTeam=data.team===1||data.team===2?teamNames[data.team]:''
   // Applying a card or saving a draft must not undo a manual library filter.
   if(data.reset||nextTeam!==eventTeam){
    eventTeam=nextTeam
    customLevel=null;level=2;skillLevel=1;closeDrawer();reset()
   }
   if(eventIds.includes(data.preview)){
    const c=byId.get(data.preview)
    if(found.includes(c))selectCard(c,true)
    else{$('query').value='ID:'+c.id;search()}
    if(compact())openDrawer('detail')
   }
   syncEventFocus();markEventFocus()
  }
 })
 parent.postMessage('npps4-focus-ready',target)
}
renderLanguage()
if(!eventFocusMode){renderFilters();search()}
