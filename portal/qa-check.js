async (mobile)=>{
 const q=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)], w=innerWidth,err=[],rect=e=>e.getBoundingClientRect();
 const a=q("article"), nav=q(".md-sidebar--primary"),head=q('article h1'),trail=q('.chapter-trail');
 if(!a||!head||!trail)throw Error("layout");
 if(document.documentElement.scrollWidth>w+1)err.push("wide:"+document.documentElement.scrollWidth)
 if(Math.abs(rect(head).left-rect(trail).left)>1||Math.abs(rect(head).right-rect(trail).right)>1||rect(head).right>w+1||rect(head).left<-1)err.push('heading')
 if(!q('.md-search__input')||!q('.course-home')||!q('.tutorial-home')||!nav.querySelector('a'))err.push('navigation')
 if(!mobile&&(!rect(nav).width||rect(nav).right>rect(a).left+2))err.push('sidebar')
 const links=all('a[href]'),tables=all('article table'),blocks=all('article pre'),diagrams=all('article .mermaid'),images=all('article img')
 let wide=0;
 for(let e of [...tables,...blocks,...diagrams,...images]){
   if(!e.getClientRects().length)continue
   const r=rect(e)
   if(e.matches('img')&&e.complete&&!e.naturalWidth)err.push('image')
   if(e.matches('.mermaid')&&r.height<10)err.push('diagram')
   if(!r.width||!r.height)err.push('empty:'+e.tagName)
   if(r.right>w+1||r.left<-1||e.scrollWidth>e.clientWidth+2){
    let t=e;
    while(t!==a&&t&&(!['auto','scroll'].includes(getComputedStyle(t).overflowX)||t.scrollWidth<=t.clientWidth))t=t.parentElement
    if(!t||t===a)err.push('overflow:'+e.tagName)
    else {wide++;t.scrollLeft=20;if(!t.scrollLeft)err.push('scroll:'+e.tagName);t.scrollLeft=0}
   }
 }
 for(let e of all('article pre code')){
   if(e.scrollWidth>e.clientWidth+2&&e.clientWidth>0){wide++;e.scrollLeft=20;if(!e.scrollLeft)err.push('codeScroll');e.scrollLeft=0}
 }
 for(let l of links){
  if(!l.href||l.protocol==='javascript:')err.push("link");
  if(l.pathname===location.pathname&&l.hash&&!document.getElementById(decodeURIComponent(l.hash.substring(1))))err.push('target:'+l.hash)
 }
 if(mobile){
   let btn=q('.md-header label[for="__drawer"]'),d=q('#__drawer')
   if(!btn||!rect(btn).width)err.push("menu")
   else {btn.click();if(!d.checked||!rect(nav).width)err.push("drawer");q('label.md-overlay').click();if(d.checked)err.push("close")}
 }
 return [w,links.length,tables.length,blocks.length,diagrams.length,wide,[...new Set(err)]]
}
