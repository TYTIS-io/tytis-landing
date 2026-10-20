// Center short sections in the space below the sticky header. Keep the start of
// long sections visible, rather than landing halfway through their content.
function layoutTop(element) {
 let top=0;
 for(let node=element;node;node=node.offsetParent) top+=node.offsetTop;
 return top;
}

function sectionFor(hash) {
 if(!hash||hash==='#') return null;
 try {
  const element=document.getElementById(decodeURIComponent(hash.slice(1)));
  return element?.matches('section')?element:null;
 } catch {return null;}
}

async function alignSection(section,animate,isCurrent) {
 // Load destination images before measuring, including off-screen lazy images.
 await Promise.all([...section.querySelectorAll('img')].map(image=>{
  image.loading='eager';
  return image.decode().catch(()=>{});
 }));
 await document.fonts.ready;
 await new Promise(requestAnimationFrame);
 if(!section.isConnected||!isCurrent()) return;
 const header=document.querySelector('.header');
 const topInset=(header?.getBoundingClientRect().bottom??0)+24;
 const available=Math.max(0,window.innerHeight-topInset-24);
 const video=section.querySelector('video');
 const style=getComputedStyle(section);
 const top=video?layoutTop(video):layoutTop(section)+parseFloat(style.paddingTop)+section.clientTop;
 const height=video?video.offsetHeight:section.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom);
 const centered=height<=available;
 const destination=top-topInset-(centered?(available-height)/2:0);
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 window.scrollTo({top:Math.max(0,destination),behavior:animate&&!reduced?'smooth':'instant'});
}

export function installSectionNavigation() {
 let request=0;
 const navigate=(section,animate)=>{
  const current=++request;
  void alignSection(section,animate,()=>current===request);
 };
 const onClick=event=>{
  if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey) return;
  const link=event.target.closest('a[href^="#"]');
  if(!link||link.hasAttribute('download')||(link.target&&link.target!=='_self')) return;
  const hash=link.getAttribute('href');
  const section=sectionFor(hash);
  if(!section) {++request;return;} // Preserve native home and skip-to-content links.
  event.preventDefault();
  if(location.hash!==hash) history.pushState(history.state,'',hash);
  section.tabIndex=-1;
  section.focus({preventScroll:true});
  navigate(section,true);
 };
 const onHashChange=()=>{
  const section=sectionFor(location.hash);
  if(section) navigate(section,false);
  else ++request;
 };
 document.addEventListener('click',onClick);
 window.addEventListener('hashchange',onHashChange);
 // React has mounted the targets; handle bookmarked section URLs as well.
 onHashChange();
 return ()=>{
  ++request;
  document.removeEventListener('click',onClick);
  window.removeEventListener('hashchange',onHashChange);
 };
}
