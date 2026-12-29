const fs=require('fs'),assert=require('assert'),vm=require('vm'),{parseHTML}=require('linkedom');
const src=fs.readFileSync('Tender-Desk.html','utf8');
const db={};
function boot(){
 const {document}=parseHTML(src);
 // Linkedom models select.value as read-only. Simulate the native selection setter.
 for(const el of document.querySelectorAll('select')){
 let value=el.firstElementChild.getAttribute('value')??el.firstElementChild.textContent;
 Object.defineProperty(el,'value',{get(){return value},set(v){value=v}})
 }
 const ctx=vm.createContext({document,URL,Blob,console,localStorage:{setItem:(k,v)=>db[k]=v,getItem:k=>db[k]},setTimeout:()=>1,clearTimeout(){}})
 vm.runInContext(document.querySelector('script').textContent,ctx);
 return {el:id=>document.getElementById(id),ctx,document};
}
let {el,ctx,document}=boot()
assert.equal(document.querySelectorAll('.entry').length,71)
assert(el('detail').textContent.includes("17 Dec 2026"))
el('watch').click()
el('only').click()
assert.equal(document.querySelectorAll('.entry').length,1)
el('only').click()
el('next').click()
assert(el('detail').textContent.includes("Acoustic emission"))
el('back').click()
el('note').value="Checked PDF";el('note').oninput()
document.querySelector('[data-result="Confirmed"]').click()
assert.equal(document.querySelectorAll('.entry').length,70)
el('status').value="Confirmed";el('status').oninput()
assert.equal(el('note').value,"Checked PDF")
assert.equal(boot().document.querySelectorAll('.entry').length,70)
document.querySelector('[data-result="Pending"]').click()
el('reset').click()
assert.equal(document.querySelectorAll('.entry').length,71)
el('query').value='gpu server';el('query').oninput()
assert.equal(document.querySelectorAll('.entry').length,1)
el('reset').click()
for(let i=0;i<71;i++){
 assert.equal(document.querySelectorAll('.pane a').length,2)
 assert(document.querySelector('.pane.new a').href.includes('.pdf#page='))
 if(i<70)el("next").click()
}
vm.runInContext("importRows([{...archive[0],original:'javascript:alert(1)',title:'<img src=x>',review:['Confirmed','Good',''],watched:true}])",ctx)
assert.equal(document.querySelectorAll('.entry').length,1)
assert.equal(document.querySelectorAll('.pane a').length,1)
assert.equal(el('note').value,'Good')
assert.equal(document.querySelectorAll('img').length,0)
assert.throws(()=>vm.runInContext("importRows([{event:'abc'}])",ctx))
console.log('Viewer passed · 71 comparisons, source links, search, navigation, watchlist, notes, confirm/reopen, persistence, import and input escaping.')


const newer=boot(),id=newer.el,dom=newer.document;
assert.equal(dom.querySelector('.cell.origin b').textContent,'11')
assert.equal(dom.querySelector('.cell.revised b').textContent,'17')
assert.equal(dom.querySelectorAll('.span').length,7)
assert.equal(dom.querySelector('.shift').textContent,'6 days later')
assert.equal(dom.querySelector('.pane.new mark').textContent.trim(),'17-12-2026 at 15:00 hours')
id('queue').click()
assert(dom.body.classList.contains('listing'))
dom.querySelectorAll('.entry')[1].click()
assert(!dom.body.classList.contains('listing'))
assert(id('detail').textContent.includes('Acoustic emission'))
const press=key=>{const ev=new dom.defaultView.Event('keydown');ev.key=key;dom.dispatchEvent(ev)}
press('k')
assert(id('detail').textContent.includes('FTIR'))
press('j')
assert(id('detail').textContent.includes('Acoustic emission'))
id('type').value='Beam size';id('type').oninput()
assert.equal(dom.querySelectorAll('.entry').length,2)
assert.equal(dom.querySelector('.calendar'),null)
assert(dom.querySelector('.new .reading').textContent.includes('110'))
assert(dom.querySelector('.new .reading').innerHTML.includes('<mark>'))
id('query').value='no_matches_qzzz';id('query').oninput()
assert(id('showAll'))
id('showAll').click()
assert.equal(dom.querySelectorAll('.entry').length,71)
dom.querySelector('[data-result="Dismissed"]').click()
assert(dom.querySelector('#toast button'))
dom.querySelector('#toast button').click()
assert(dom.querySelector('.status').textContent.includes('Pending'))
for(let n=0;n<71;n++){
 const event=vm.runInContext('archive['+n+']',newer.ctx);
 for(const side of ['new','old']){
  const pane=dom.querySelector('.pane.'+side);
  if(!event[side].page){assert(pane.textContent.includes('No matching clause'));assert(!pane.querySelector('a').href.includes('#page='));continue}
  assert.equal(pane.querySelector('.reading').textContent,event[side].text)
  assert(pane.querySelector('a').href.endsWith('#page='+event[side].page))
 }
 if(n<70)id('next').click()
}
console.log("Redesign passed · calendar, all 141 excerpts and page anchors, mobile queue toggle, shortcuts, type filter, empty state, undo.")

