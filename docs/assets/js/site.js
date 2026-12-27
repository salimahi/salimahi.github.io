// Phone menu, and opening the expandable row a link points to.
function openTarget(){
  var el=location.hash&&document.getElementById(location.hash.slice(1));
  if(!el) return;
  var d=el.querySelector(':scope > details');
  if(d) d.open=true;
  for(var n=el;n;n=n.parentElement){ if(n.tagName==='DETAILS') n.open=true; }
  el.scrollIntoView();
}
// Closing a film or podcast stops whatever was playing in it.
document.addEventListener('toggle',function(e){
  if(e.target.open) return;
  e.target.querySelectorAll('iframe').forEach(function(f){f.src=f.src;});
  e.target.querySelectorAll('audio,video').forEach(function(m){m.pause();});
},true);
document.addEventListener('DOMContentLoaded',function(){
  var h=document.querySelector('.site-header'),b=document.querySelector('.menu-toggle');
  function set(open){
    h.classList.toggle('open',open);
    b.setAttribute('aria-expanded',open);
    b.textContent=open?'Close':'Menu';
    document.body.style.overflow=open?'hidden':'';
  }
  if(h&&b){
    b.addEventListener('click',function(){set(!h.classList.contains('open'));});
    document.addEventListener('keydown',function(e){if(e.key==='Escape')set(false);});
  }
  openTarget();
});
window.addEventListener('hashchange',openTarget);

// Keep the footer copyright year current without rebuilding the site.
(function(){
  var year=document.querySelector('.site-footer .year');
  if(year) year.textContent=Math.max(new Date().getFullYear(), +year.textContent);
})();
