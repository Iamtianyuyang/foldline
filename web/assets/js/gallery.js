import { $, icon, esc, state, main, commands, head, cache, remember, empty, saveText, button } from './ui.js';

const groups = {
  '地震勘探':'wave', '频谱与信号':'bars', '重力与磁法':'rings', '电法与电磁':'bolt',
  '地震学':'quake', '测井与岩石物理':'well', '测地与观测系统':'globe',
  '反演与评价':'compare','计算性能':'gauge'
};
let category = '', query = '', view = cache('galleryView','grid');
export function inputHint(s){
  if(s.id==='seismic_time_slice')return '测线 Y × 道 X · km';
  if(s.columns.length)return s.columns.join(' · ');
  const labels={map:'北向 × 东向 · km',depth:'深度 × 距离 · km',time:'时间 (s) × 距离 (km)'};
  if(s.id==='multi_method_comparison')return '2–4 个同网格矩阵，时间域或深度域';
  if(s.id==='error_map')return '预测值与参考值，时间域或深度域';
  if(s.id==='horizontal_gradient')return labels.map+' · TMI (nT)';
  if(s.id==='fk_spectrum')return labels.time+' · 振幅矩阵';
  return labels[s.layout]+' · '+s.quantity;
}
function filter(id,symbol,title,n){
  return `<button type="button" class="filter" aria-pressed="${id===category}" data-category="${id}">${icon(symbol)}${title}<span>${n}</span></button>`;
}
function filters(){
  const counts=Object.fromEntries(state.catalog.groups);
  return `${filter('','layers','全部图型',state.specs.length)}
    ${filter('favorites','star','我的收藏',state.favorites.size)}
    <h2>研究方向</h2>
    ${Object.entries(groups).map(([k,i])=>filter(k,i,k,counts[k])).join('')}
`;
}
function figures(){
  const words=query.toLowerCase().trim().split(/\s+/);
  return state.specs.filter(s=>{
    if(category==='favorites'?!state.favorites.has(s.id):category&&s.group!==category)return false;
    const fields=[s.name,s.en,s.id,s.group,s.purpose,s.note,inputHint(s)].join(' ').toLowerCase();
    return words.every(q=>fields.includes(q));
  });
}
function showFigures(){
  const items=figures();
  const list=view==='list';
  $('#count').textContent=items.length+' 种 · 预览均为合成示例';
  $('#heading').textContent=category==='favorites'?'我的收藏':category||'科研图型库';
  $('#results').className='figures '+view;
  $('#results').innerHTML=items.map((s,index)=>`<article class="figure-item">
      <a href="#plot/${s.id}" aria-label="${s.name}">
        <div class="thumb"><img alt="" src="/assets/thumbs/${s.id}.webp" ${index>7?'loading="lazy"':''}></div>
        <div class="caption"><h2>${s.name}</h2><span lang="en">${s.en}</span></div>
        ${list?`<div class="description">${s.purpose}<p>${inputHint(s)}</p></div>`:''}
      </a>
      <button class="icon-btn favorite" data-star="${s.id}" aria-pressed="${state.favorites.has(s.id)}" aria-label="收藏${s.name}" title="${state.favorites.has(s.id)?'取消收藏':'收藏图型'}">${icon('star',19)}</button>
    </article>`).join('')||empty('search',category==='favorites'&&!query?'尚未收藏图型':'没有匹配的图型',
      category==='favorites'&&!query?'点击图型旁的星标即可收藏。':'请尝试更短的关键词，或选择其他研究方向。');
  $('#clear').hidden=!query;
  $('.searchbox kbd').hidden=!!query;
  document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===view));
  $('#csv').disabled=!items.length;
}
function downloadCatalog(){
  const rows=[['研究方向','图型','英文名','标识符','研究用途','数据要求','说明'],...figures().map(s=>
    [s.group,s.name,s.en,s.id,s.purpose,inputHint(s),s.note])];
  const text=rows.map(row=>row.map(v=>'"'+v.replaceAll('"','""')+'"').join(',')).join('\r\n');
  saveText('GFP-图型清单.csv','\ufeff'+text,'text/csv;charset=utf-8');
}
export function gallery(){
  main.className='library';
  head.innerHTML=`<div class="searchbox">${icon('search',17)}
    <input id="search" type="search" aria-label="搜索图型" placeholder="搜索图型、关键词或物理量" value="${esc(query)}">
    <kbd>/</kbd><button class="icon-btn" id="clear" aria-label="清空搜索">${icon('cross',15)}</button></div>`;
  commands.innerHTML=`<button class="btn" id="csv" title="导出图型清单" aria-label="导出图型清单">${icon('download',17)}<span>导出清单</span></button>`;
  main.innerHTML=`<aside class="rail"><div id="filters">${filters()}</div>
    <div class="railfoot"><div class="engine">${icon('layers',15)}本地工作区 <span>v${state.catalog.version}</span></div></div></aside>
    <section class="catalog">
      <div class="gallery-toolbar">
        <div class="titleline"><h1 id="heading">科研图型库</h1><span id="count" aria-live="polite"></span></div>
        <div class="segmented view-toggle" role="group" aria-label="图型展示">
          <button data-view="grid" class="icon-btn" title="网格视图" aria-label="网格视图">${icon('gallery',17)}</button>
          <button data-view="list" class="icon-btn" title="清单视图" aria-label="清单视图">${icon('list',19)}</button>
        </div>
      </div>
      <div id="results"></div>
    </section>`;
  showFigures();
  $('#search').oninput=e=>{query=e.target.value;showFigures()};
  $('#clear').onclick=()=>{query='';$('#search').value='';showFigures();$('#search').focus()};
  $('#csv').onclick=downloadCatalog;
  $('#filters').onclick=e=>{
    const target=e.target.closest('button');
    if(!target)return;
    category=target.dataset.category;
    document.querySelectorAll('[data-category]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.category===category));
    showFigures();window.scrollTo(0,0);
  };
  $('.view-toggle').onclick=e=>{
    const b=e.target.closest('button');
    if(b){view=b.dataset.view;remember('galleryView',view);showFigures()}
  };
  $('#results').onclick=e=>{
    const b=e.target.closest('[data-star]');
    if(!b)return;
    const key=b.dataset.star;
    if(state.favorites.has(key))state.favorites.delete(key);else state.favorites.add(key);
    remember('favorites',[...state.favorites]);
    $('[data-category="favorites"] span').textContent=state.favorites.size;
    b.setAttribute('aria-pressed',state.favorites.has(key));
    b.title=state.favorites.has(key)?'取消收藏':'收藏图型';
    if(category==='favorites')showFigures();
  };
}
