// Search, topic filters and "Load more" on the Writing page.
(function(){
  var items=[].slice.call(document.querySelectorAll('#posts li'));
  var search=document.getElementById('search'), more=document.getElementById('load-more');
  var chips=[].slice.call(document.querySelectorAll('.chip'));
  var step=12, limit=step, filter='';
  function draw(){
    var words=search.value.toLowerCase().trim(), matches=0;
    var wanted=filter?filter.split(','):null;
    items.forEach(function(li){
      var tags=li.dataset.tags.split('|');
      var ok=(!words||li.dataset.text.indexOf(words)>-1)&&(!wanted||wanted.some(function(t){return tags.indexOf(t)>-1;}));
      if(ok) matches++;
      li.hidden=!ok||matches>limit;
    });
    more.hidden=matches<=limit;
    document.getElementById('no-results').hidden=matches>0;
    document.getElementById('scripts').hidden=!!(words||filter);
  }
  chips.forEach(function(c){c.addEventListener('click',function(){
    filter=c.dataset.filter; limit=step;
    chips.forEach(function(o){o.setAttribute('aria-pressed',o===c);});
    draw();
  });});
  search.addEventListener('input',function(){limit=step;draw();});
  more.addEventListener('click',function(){limit+=24;draw();});
  draw();
})();
