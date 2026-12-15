import { $,api,button,commands,empty,esc,fmt,getSpec,icon,main,modal,showDialog,sizeOf,stamp,state,toast } from './ui.js';
import {inputHint} from './gallery.js';

export const linkedFile=(row,file,title,primary=false)=>`<a class="btn${primary?' primary':''}" href="/api/exports/${row.id}/${file}" download>${icon('download',15)}${title}</a>`;
export function links(row){
  const labels={'figure.png':'PNG','figure.pdf':'PDF','figure.svg':'SVG','manifest.json':'复现参数','metrics.csv':'指标 CSV',
    'residuals.png':'残差 PNG','residuals.pdf':'残差 PDF','residuals.svg':'残差 SVG',
    'profile.csv':'曲线 CSV','profile.png':'曲线 PNG','profile.pdf':'曲线 PDF','profile.svg':'曲线 SVG'};
  return row.report.files.filter(k=>k in labels).map(k=>linkedFile(row,k,labels[k])).join('');
}
export function exportDone(row){
  showDialog('图件已导出',`
    <p class="subtle">${esc(getSpec(row.config.figure).name)} · ${row.config.dpi} dpi · ${row.config.width} 英寸 · ${row.config.source==='demo'?'合成示例':'导入数据'}</p>
    <img class="success-preview" src="/api/exports/${row.id}/preview.png" alt="导出结果">
    <div class="actions">${links(row)}</div>
    <div class="foot-actions"><a class="link" href="#history">查看导出记录</a>${linkedFile(row,'bundle.zip','下载完整 ZIP',true)}</div>`);
}
function dataInfo(d){
  return `<div class="data-stats"><span>${d.shape.join(' × ')}</span> · ${esc(d.dtype)} · ${sizeOf(d.size)}</div>`;
}
function formatFields(ext){
  if(ext==='csv')return `<label class="inline"><input name="header" type="checkbox" checked>首行为表头</label>`;
  if(ext==='bin')return `<label>数组形状（按文件顺序）<input name="shape" placeholder="例如 2000, 240" required></label>
    <div class="pair"><label>数据类型<select name="dtype" required><option value="">请选择</option>${['float32','float64','int16','int32','uint16','uint8'].map(x=>'<option>'+x+'</option>').join('')}</select></label>
    <label>内存顺序<select name="order" required><option value="">请选择</option><option value="C">C · 行优先</option><option value="F">F · 列优先</option></select></label>
    <label>字节序<select name="endianness" required><option value="">请选择</option><option value="little">小端</option><option value="big">大端</option></select></label>
    <label>偏移字节<input name="offset" type="number" value="0" min="0" required></label></div>`;
  if(['segy','sgy','su'].includes(ext))return `<label>字节序<select name="endian" required><option value="">请选择</option><option value="big">大端</option><option value="little">小端</option></select></label>
    <p>读取文件头采样间隔，归一为时间 × 道。请另行确认道间距和坐标原点。</p>`;
  return '';
}
export function uploadDialog(done,spec){
  showDialog('导入数据',`
    ${spec?`<p class="instruction">${esc(spec.name)} · ${esc(inputHint(spec))}</p>`:''}
    <form id="uploader">
      <label class="droparea" id="drop">${icon('upload',27)}
        <strong id="filename">选择文件或拖放到此处</strong>
        <span>NPY、CSV、BIN、SEG-Y、SU · 每份上限 32 MiB</span>
        <input type="file" id="pick" required accept=".npy,.csv,.bin,.segy,.sgy,.su">
      </label>
      <div id="format"></div>
      <p class="subtle">数据保存在本机。网格按物理采样填写，表格各列需与图型要求同序、同单位。</p>
      <p class="error" id="upload-error" role="alert"></p>
      <div class="foot-actions"><button class="btn" type="button" id="cancel">取消</button><button id="send" class="btn primary" disabled>检查并导入</button></div>
    </form>`);
  const form=$('#uploader'),pick=$('#pick'),drop=$('#drop'),error=$('#upload-error'),send=$('#send');
  let file,ext;
  const choose=async f=>{
    if(!f)return;
    file=f;
    ext=f.name.split('.').at(-1).toLowerCase();
    $('#filename').textContent=file.name+' · '+sizeOf(file.size);
    $('#format').innerHTML=formatFields(ext);
    error.textContent=!['csv','bin','segy','sgy','su','npy'].includes(ext)?'不支持该文件格式。':file.size>33554432?'单个文件最大为 32 MiB。':'';
    send.disabled=!!error.textContent;
    if(ext==='csv'){
      const first=(await file.slice(0,8192).text()).split(/\r?\n/)[0];
      if(f===file&&form.elements.header)form.elements.header.checked=first.split(',').some(v=>Number.isNaN(Number(v)));
    }
  };
  pick.onchange=()=>choose(pick.files[0]);
  drop.ondragover=e=>{e.preventDefault();drop.classList.add('drag')};
  drop.ondragleave=()=>drop.classList.remove('drag');
  drop.ondrop=e=>{
    e.preventDefault();drop.classList.remove('drag');
    if(e.dataTransfer.files.length!==1){error.textContent='请一次导入一份文件。';return}
    pick.files=e.dataTransfer.files;choose(pick.files[0]);
  };
  $('#cancel').onclick=()=>modal.close();
  form.onsubmit=async e=>{
    e.preventDefault();
    if(!file||send.disabled)return;
    const options=Object.fromEntries(new FormData(form));
    if(ext==='csv')options.header=form.elements.header.checked;
    if(ext==='bin'){
      options.shape=options.shape.trim().split(/[,，x×\s]+/).map(Number);
      options.offset=Number(options.offset);
      if(!options.shape.every(n=>Number.isInteger(n)&&n>0)||options.shape.length>2){error.textContent='请填写一至两个正整数。';return}
    }
    send.disabled=true;send.textContent='正在检查…';
    try{
      const info=await api('datasets?name='+encodeURIComponent(file.name),'POST',file,
        {'X-GFP-Options':JSON.stringify(options),'Content-Type':'application/octet-stream'});
      if(!state.datasets.some(x=>x.id===info.id))state.datasets.unshift(info);
      if(form.isConnected&&modal.open){modal.close();done(info)}
      toast('已导入 '+info.name+' · '+info.shape.join(' × '));
    }catch(err){error.textContent=err.message;send.disabled=false;send.textContent='重新导入'}
  };
}
function confirmRemove(kind,row,done){
  const data=kind==='datasets';
  showDialog(data?'移除数据':'删除导出记录',`<p>${data?'将移除本机工作区中的数据副本，已导出的图件会保留，使用此数据的配置将无法直接重绘。':'将同时删除此条记录和工作区内的对应图件。已下载的文件会保留。'}</p>
    <p class="instruction">${esc(data?row.name:row.config.title||getSpec(row.config.figure).name)}</p>
    <div class="foot-actions"><button class="btn" id="cancel">取消</button><button class="btn danger" id="remove">确认删除</button></div>`);
  $('#cancel').onclick=()=>modal.close();
  $('#remove').onclick=async()=>{
    try{await api(kind+'/'+row.id,'DELETE');modal.close();done();toast('已删除')}
    catch(e){toast(e.message)}
  };
}
function info(d){
  const fields={'数组形状':d.shape.join(' × '),'数据类型':d.dtype,'数值范围':fmt(d.minimum)+' — '+fmt(d.maximum),
    '文件大小':sizeOf(d.size),'导入时间':stamp(d.created),'采样间隔':d.sample_interval_s&&d.sample_interval_s+' s',
    '字段':d.headers?.join(' · '),'读取选项':JSON.stringify(d.options),'数据 ID':d.id,'SHA-256':d.sha256};
  showDialog('数据详情',`<h3>${esc(d.name)}</h3>
    <dl>${Object.entries(fields).filter(([,v])=>v).map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
    <div class="foot-actions">${button('assign','plot','选择图型',true)}</div>`);
  $('#assign').onclick=()=>{
    state.assign=d.id;modal.close();location.hash='gallery';toast('请选择图型，已准备好导入的数据');
  };
}
export function dataPage(){
  const draw=()=>{
    main.className='records';
    commands.innerHTML=button('upload','upload','导入数据',true);
    main.innerHTML=`<div class="section-head"><div class="titleline"><h1>数据管理</h1><span>${state.datasets.length} 份</span></div></div>
      <p class="subtle">本地保存导入的副本。绘图前请核对物理单位、坐标顺序和采样间隔。</p>
      ${state.datasets.length?`<ul class="recordlist">${state.datasets.map(d=>`
        <li><span class="file-icon">${icon('data',23)}</span><div class="grow"><h2>${esc(d.name)}</h2>${dataInfo(d)}</div>
        <span class="range">${fmt(d.minimum)} — ${fmt(d.maximum)}${d.sample_interval_s?` · Δt ${d.sample_interval_s} s`:''}</span>
        <time>${stamp(d.created)}</time>
        <button class="btn" data-info="${d.id}">查看详情</button>
        <button class="icon-btn" data-delete="${d.id}" aria-label="删除数据">${icon('trash')}</button></li>`).join('')}</ul>`:`<button class="empty upload-empty" id="new-dataset">${icon('upload',32)}
        <strong>从本机导入数据</strong><span>NPY、CSV、BIN、SEG-Y 或 SU · 每份最多 32 MiB</span></button>`}`;
    $('#upload').onclick=()=>uploadDialog(draw);
    $('#new-dataset')?.addEventListener('click',()=>$('#upload').click());
    main.querySelectorAll('[data-info]').forEach(b=>b.onclick=()=>info(state.datasets.find(d=>d.id===b.dataset.info)));
    main.querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>{
      const d=state.datasets.find(x=>x.id===b.dataset.delete);
      confirmRemove('datasets',d,()=>{state.datasets=state.datasets.filter(x=>x!==d);draw()});
    });
  };
  draw();
}
export function historyPage(){
  main.className='records';
  commands.innerHTML=`<a class="btn primary" href="#gallery">${icon('plus',17)}新建图件</a>`;
  main.innerHTML=`<div class="section-head"><div class="titleline"><h1>导出记录</h1><span>${state.exports.length} 项</span></div></div>
    <p class="subtle">浏览器和 MCP 的导出记录保存在同一工作区。打开原配置可以调整参数并重新绘图。</p>
    ${state.exports.length?`<ul class="recordlist exports">${state.exports.map(row=>`
    <li><button data-open="${row.id}" class="mini" aria-label="查看图件"><img alt="" loading="lazy" src="/api/exports/${row.id}/preview.png"></button>
      <div class="grow"><h2>${esc(row.config.title||getSpec(row.config.figure).name)}</h2>
        <p>${esc(getSpec(row.config.figure).name)} · ${row.config.source==='demo'?'合成示例':'导入数据'} · ${row.config.dpi} dpi</p>
        <time>${stamp(row.created)}</time></div>
      <div class="actions"><a class="btn" href="#replay/${row.id}">${icon('plot',16)}重新绘图</a>
        ${linkedFile(row,'bundle.zip','完整 ZIP')}
        <button class="icon-btn" data-delete="${row.id}" aria-label="删除导出记录">${icon('trash')}</button></div></li>`).join('')}</ul>`:empty('history','还没有导出记录','选择图型后，在绘图工作台中导出第一张图。')}`;
  main.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>exportDone(state.exports.find(d=>d.id===b.dataset.open)));
  main.querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>{
    const d=state.exports.find(x=>x.id===b.dataset.delete);
    confirmRemove('exports',d,()=>{state.exports=state.exports.filter(x=>x!==d);historyPage()});
  });
}
