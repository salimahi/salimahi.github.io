// Click (or press Enter on) a picture in the text to see it large; click again for full size.
(function(){
  var images=[].slice.call(document.querySelectorAll('.prose img, .post-image')).filter(function(i){return !i.closest('a,summary');});
  if(!images.length||!window.HTMLDialogElement) return;
  var box=document.createElement('dialog');
  box.className='lightbox';
  box.setAttribute('aria-label','Enlarged picture');
  box.innerHTML='<button type="button" class="btn">Close</button><div><img alt=""></div>';
  document.body.appendChild(box);
  var big=box.querySelector('img');
  box.querySelector('button').addEventListener('click',function(){box.close();});
  big.addEventListener('click',function(){box.classList.toggle('full');});
  box.addEventListener('click',function(e){if(e.target===box||e.target===big.parentNode) box.close();});
  box.addEventListener('close',function(){box.classList.remove('full');document.body.style.overflow='';});
  images.forEach(function(img){
    img.classList.add('zoomable');
    img.tabIndex=0;
    img.setAttribute('role','button');
    img.setAttribute('aria-label',(img.alt?img.alt+'. ':'')+'Enlarge picture');
    function open(){big.src=img.currentSrc||img.src;big.alt=img.alt;document.body.style.overflow='hidden';box.showModal();}
    img.addEventListener('click',open);
    img.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}});
  });
})();
