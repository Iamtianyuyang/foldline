// Local-only UI primitives. User strings are always escaped before interpolation.
const paths = {
 undo:'M9 4 3.5 9.5 9 15M4 9.5h10a6 6 0 0 1 0 12h-3',
 redo:'m15 4 5.5 5.5L15 15m5-5.5H10a6 6 0 0 0 0 12h3',
 panel:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm9 0v16m3-12h1m-1 4h1',
 expand:'M14.5 4H20v5.5M20 4l-6.25 6.25M9.5 20H4v-5.5M4 20l6.25-6.25',
 shrink:'M20 4l-6 6m0-5v5h5M4 20l6-6m-5 0h5v5',
 fit:'M3 8V5h4m10 0h4v3m0 8v3h-4M7 19H3v-3M7 9h10v6H7z',
 sheet:'M5 3h10l4 4v14H5zM14 3v5h5M8 16l2-3 2 2 2-3 2 4',
 swap:'M3 8h17l-4-4m5 12H4l4 4',
 watch:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM7.5 12l3.1 3 6-6.5',
 brush:'m11 13 7-10a2 2 0 0 1 3 3l-10 9M4 16c.8-4 6-4.2 7-1 .9 3.1-2.6 5.6-9 5 1.3-1 1.8-2.6 2-4Z',
 save:'M12 15V3m-4.5 4.5L12 3l4.5 4.5M7 10H5a1.5 1.5 0 0 0-1.5 1.5v8A1.5 1.5 0 0 0 5 21h14a1.5 1.5 0 0 0 1.5-1.5v-8A1.5 1.5 0 0 0 19 10h-2',
 table:'M3 5h18v14H3zM3 10h18M9 10v9m6-9v9M3 14.5h18',
 up:'m6 15 6-6 6 6',
 info:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM12 11v6m0-10v.4',
 gallery: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 list: 'M3 5h1m4 0h13M3 12h1m4 0h13M3 19h1m4 0h13',
 plot: 'M3 19v-15m0 15h18M6 14h2l3-8 3 10 2-6 2 3h3',
 data: 'M4 6v12c0 4 16 4 16 0V6M4 6c0-4 16-4 16 0s-16 4-16 0M4 12c0 4 16 4 16 0',
 history: 'M3 11a9 9 0 1 1 2 6M3 5v6h6m3-4v5l3 2',
 plug: 'M12 7l5-5m0 10 5-5m-9-2 6 6-4 4c-5 5-11-1-6-6zm-6 12-5 5m1-5 4 4',
 help: 'M21.5 12A9.5 9.5 0 1 1 2.5 12a9.5 9.5 0 1 1 19 0M9 9a3 3 0 1 1 5 2.2c-1.5 1-2 1.2-2 2.6m0 3.4v.1',
 star:'m12 2 3 6.5 7 1-5 5 1.2 7L12 18l-6.2 3.5 1.2-7-5-5 7-1Z',
 search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
 layers:'m2 7 10-5 10 5-10 5zm0 5 10 5 10-5M2 17l10 5 10-5',
 wave:'M2 12h3l3-7 4 15 4-17 3 9h3',
 rings:'M3 19Q2 9 12 4t9 9q-1 7-9 8-5 0-5-5 0-6 6-8 5-1 4 5-1 4-4 4-4 1-1-4l1-1',
 quake:'m2 19 5-7 2 2 4-9 4 8 1-2 4 8H2ZM7 5 5 3m13 2 2-2',
 bars:'M4 19v-6M9 19V8m5 11V4m5 15V9',
 bolt:'M14 2 4 14h7l-1 8 10-12h-7z',
 well:'M4 3v18m16 0V3M7 6l6 3-4 2 8 2-7 3 3 2',
 globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
 compare:'M12 3v18M8 5H3v14h5m8-14h5v14h-5M3 14l5-4m8 4 5-4',
 gauge:'M3 18a10 10 0 1 1 18 0H3ZM12 14l4-5M5 12h1m6-6v1m6 5h1',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 upload:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',
 cross:'M5 5l14 14M5 19 19 5', arrow:'M4 12h16m-6-6 6 6-6 6',
 back:'M20 12H4m6-6-6 6 6 6', chevron:'m6 9 6 6 6-6', next:'m9 6 6 6-6 6',
 check:'m4 12 5 5L20 6', plus:'M12 4v16M4 12h16', minus:'M4 12h16',
 copy:'M9 9h12v12H9zM5 15H3V3h12v2',
 file:'M5 2h9l5 5v15H5zm9 0v6h5M8 12h8m-8 4h6',
 trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15m-9 4v7m4-7v7',
 size:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 refresh:'M20 8a9 9 0 1 0 1 7M20 3v6h-6', flip:'M4 7h16l-4-4M20 17H4l4 4',
 palette:'M12 2a10 10 0 1 0 0 20c4 0-1-6 4-6 9 0 7-14-4-14M7 9h.2M12 6h.2m4.8 3h.2M6 14h.2',
 shield:'M12 2 4 5v7q1 7 8 10 7-3 8-10V5zm-4 10 3 3 5-6',
 tune:'M3 7h5m4 0h9M3 17h10m4 0h4M8 4h4v6H8zm5 10h4v6h-4z',
 book:'M12 6q-4-4-10-2v15q6-2 10 2 4-4 10-2V4q-6-2-10 2v15',
};
export const icon=(id,size=18)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[id]}"/></svg>`;
export const esc = v=>String(v??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
export const $ = (q,root=document)=>root.querySelector(q);
export const main = $('#content');
export const modal = $('#modal');
export const state = {favorites:new Set(), datasets:[], exports:[], specs:[], lastPlot:'shot_record'};
export const head = $('#document-head');
export const commands = $('#commands');
export const edits = $('#edits');
export const getSpec = id=>state.specs.find(s=>s.id===id);
export function cache(key, fallback){
  try {return JSON.parse(localStorage.getItem('gfp.'+key)) ?? fallback} catch {return fallback}
}
export function remember(key,value){
  try {localStorage.setItem('gfp.'+key,JSON.stringify(value))} catch {toast('浏览器未允许存储偏好，本次操作仅在当前页面生效')}
}
export const fmt = n => n==null?'未定义':Number(n.toPrecision(5)).toString();
export const stamp = time=>new Date(time).toLocaleString('zh-CN',{hour12:false});
export const datasetLabel = d=>[d.name,d.key??d.sheet,d.volume&&('轴 '+d.volume.axis+' · 索引 '+d.volume.index+(d.volume.options?.slice?.transpose?' · 转置':''))].filter(Boolean).join(' · ');
export const sizeOf = bytes=>bytes>=1024**3?(bytes/1024**3).toFixed(2)+' GiB':bytes>=1048576?(bytes/1048576).toFixed(2)+' MiB':Math.max(.1,bytes/1024).toFixed(1)+' KiB';
export const option=(v,text,selected)=>`<option value="${esc(v)}"${selected?' selected':''}>${esc(text)}</option>`;
export const button=(id,symbol,label,primary=false)=>`<button type="button" class="btn${primary?' primary':''}" id="${id}">${icon(symbol,17)}${label}</button>`;
export const empty=(symbol,title,desc)=>`<div class="empty">${icon(symbol,38)}<h2>${esc(title)}</h2><p>${esc(desc)}</p></div>`;

export async function api(path, method='GET',body,extra={},signal){
  const response=await fetch('/api/'+path,{method,headers:{'X-GFP':'studio',...extra},body:body instanceof File?body:JSON.stringify(body),signal});
  if(response.status===204)return;
  const text=await response.text();
  let data;
  try{data=JSON.parse(text)}catch{throw new Error(response.status===413?'文件或请求过大':text.slice(0,240)||'本地服务未响应')}
  if(!response.ok)throw new Error(data.error||'请求失败');
  return data;
}
let notice;
export function toast(message){
  const host=$('#notices');
  host.textContent=message;
  clearTimeout(notice);
  notice=setTimeout(()=>{host.textContent=''},4000);
}
export function showDialog(title,body,wide=false){
  modal.className=wide?'wide':'';
  modal.innerHTML=`<div class="modalhead"><h2 id="modal-title">${esc(title)}</h2><button class="icon-btn" id="close" aria-label="关闭">${icon('cross')}</button></div><div class="modalbody">${body}</div>`;
  $('#close').onclick=()=>modal.close();
  if(!modal.open)modal.showModal();
}
modal.addEventListener('click',e=>{
  if(e.target!==modal)return;
  const b=modal.getBoundingClientRect();
  if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)modal.close();
});
export function saveText(name,text,type){
  const link=document.createElement('a');
  link.download=name;
  link.href=URL.createObjectURL(new Blob([text],{type}));
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),3000);
}
