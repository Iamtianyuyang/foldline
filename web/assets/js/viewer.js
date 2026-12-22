import { $, datasetLabel, esc, fmt, icon, modal } from './ui.js';

export function metrics(report) {
  const rows=report.metadata.metrics;
  if(!rows)return '';
  return `<div class="metric-table" id="measure-panel" hidden><table><caption>对比指标 · 基准为 ${esc(rows[0].reference)} · ${esc(rows[0].unit)}（相对 L2 无量纲）</caption>
    <thead><tr><th>方法</th><th>RMSE</th><th>MAE</th><th>偏差</th><th>最大绝对误差</th><th>相对 L2</th></tr></thead>
    <tbody>${rows.map(row=>`<tr><td>${esc(row.method)}</td>
    ${['rmse','mae','bias','max_abs','relative_l2'].map(k=>'<td>'+fmt(row[k])+'</td>').join('')}</tr>`).join('')}</tbody></table>
    <p class="metric-note">${esc(report.metadata.metrics_definition)}</p></div>`;
}
function audit(report){
  const a=report.axes[0];
  const range=a.clim?` · 色限 [${a.clim.map(fmt).join(', ')}]`:'';
  const meta=report.metadata;
  return `<div class="audit-detail" id="review-panel" hidden>
      <div class="checks">${report.checks.map(item=>`<span>${icon('check',15)}${esc(item)}</span>`).join('')}</div>
      ${report.warnings.map(msg=>'<p class="error">'+esc(msg)+'</p>').join('')}
      ${a.polar?'':`<p>首图范围　${esc(a.x)} [${a.xlim.map(fmt).join(', ')}] · ${esc(a.y)} [${a.ylim.map(fmt).join(', ')}]${range}</p>`}
      ${meta.formula?`<p>误差定义　${esc(meta.formula)}</p>`:''}
      ${meta.peak_hz!=null?`<p>峰值频率　${fmt(meta.peak_hz)} Hz</p>`:''}
      ${report.sources.map(src=>`<p>${src.synthetic?'合成示例':esc(datasetLabel(src))}　${src.shape.join(' × ')} · ${esc(src.dtype)} · [${fmt(src.minimum)}, ${fmt(src.maximum)}]</p>`).join('')}
    </div>${metrics(report)}`;
}

export function viewer(signal){
  const canvas=$('#canvas'), paper=$('#paper'), readout=$('#readout'), image=$('#paper img');
  let zoom=1, dx=0, dy=0, drag, axes=[];
  let panel=null;
  const auditBox=$('#audit'),summary=$('#summary'),drawing=$('#drawing');
  const showPanel=next=>{
    panel=next;
    const review=panel==='review',measures=panel==='measure';
    $('#review-panel').hidden=!review;
    $('#details').setAttribute('aria-expanded',review);
    if($('#measure-panel')){
      $('#measure-panel').hidden=!measures;
      $('#measurements').setAttribute('aria-expanded',measures);
    }
    auditBox.hidden=!panel;
    auditBox.scrollTop=0;
  };
  const redraw=()=>{
    readout.textContent='';
    paper.style.transform=`translate(${dx}px,${dy}px) scale(${zoom})`;
    $('#percent').textContent=Math.round(zoom*100)+'%';
    canvas.classList.toggle('can-pan',zoom>1);
    $('#zoomin').disabled=zoom>=4;
    $('#zoomout').disabled=zoom<=.5;
  };
  const reset=()=>{zoom=1;dx=dy=0;redraw()};
  const scale=amount=>{
    zoom=Math.min(4,Math.max(.5,zoom*amount));
    if(zoom<=1)dx=dy=0;
    redraw();
  };
  $('#zoomout').onclick=()=>scale(1/1.2);
  $('#zoomin').onclick=()=>scale(1.2);
  $('#fit').onclick=reset;
  $('#percent').onclick=reset;
  canvas.ondblclick=()=>zoom>1?reset():scale(2);
  canvas.onwheel=e=>{
    if(!e.ctrlKey)return;
    e.preventDefault();scale(e.deltaY>0?1/1.15:1.15);
  };
  canvas.onpointerdown=e=>{
    if(zoom<=1||!e.isPrimary||e.button!==0)return;
    drag={x:e.clientX-dx,y:e.clientY-dy};
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=null};
  canvas.onpointerleave=()=>{readout.textContent=''};
  const coordinate=(p,[start,end],type)=>type==='log'?Math.exp(Math.log(start)+p*Math.log(end/start)):start+p*(end-start);
  canvas.onpointermove=e=>{
    if(paper.hidden||canvas.getAttribute('aria-busy')==='true')return;
    if(drag){
      const limit=(val,max)=>Math.max(-max,Math.min(max,val));
      dx=limit(e.clientX-drag.x,image.offsetWidth*zoom/2);
      dy=limit(e.clientY-drag.y,image.offsetHeight*zoom/2);
      redraw();return;
    }
    const b=image.getBoundingClientRect();
    const u=(e.clientX-b.x)/b.width,v=(e.clientY-b.y)/b.height;
    readout.textContent='';
    for(const a of axes){
      const [x,y,w,h]=a.bounds;
      if(a.polar||u<x||v<y||u>x+w||v>y+h||a.y==='Method')continue;
      const px=coordinate((u-x)/w,a.xlim,a.xlabel_scale);
      const py=coordinate(1-(v-y)/h,a.ylim,a.ylabel_scale);
      readout.textContent=`${a.x}  ${fmt(px)}　${a.y}  ${fmt(py)}`;
      break;
    }
  };
  const expand=$('#expand');
  const focus=active=>{
    drawing.classList.toggle('focus-mode',active);
    expand.setAttribute('aria-pressed',active);
    expand.title=active?'退出专注预览 (Esc)':'专注预览';
    expand.setAttribute('aria-label',expand.title);
    expand.innerHTML=icon(active?'shrink':'expand',17);
    for(const el of [$('#top'),$('#dock'),$('#inspector'),$('.skip')])el.inert=active;
    document.body.classList.toggle('focused',active);
    reset();
  };
  expand.onclick=()=>focus(!drawing.classList.contains('focus-mode'));
  signal.addEventListener('abort',()=>{if(drawing.classList.contains('focus-mode'))focus(false)});
  addEventListener('keydown',e=>{
    if(e.key==='Escape'&&!modal.open&&drawing.classList.contains('focus-mode'))focus(false);
  },{signal});
  redraw();
  return (src,report)=>{
    axes=report.axes;
    image.src=src;
    paper.hidden=false;
    const warnings=report.warnings.length;
    summary.innerHTML=`<button id="details" type="button" aria-controls="review-panel" class="${warnings?'attention':''}" title="图件审查">
      ${icon(warnings?'info':'watch',16)}<span>${warnings?warnings+' 条提示':'图件审查'}</span>
      ${icon('up',13)}</button>
      ${report.metadata.metrics?`<button id="measurements" type="button" aria-controls="measure-panel">
      ${icon('table',16)}对比指标 ${icon('up',13)}</button>`:''}`;
    auditBox.innerHTML=audit(report);
    $('#extras').replaceChildren();
    $('#details').onclick=()=>showPanel(panel==='review'?null:'review');
    if($('#measurements'))$('#measurements').onclick=()=>showPanel(panel==='measure'?null:'measure');
    showPanel(panel==='measure'&&!report.metadata.metrics ? null : panel);
  };
}
