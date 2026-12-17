import { $,api,button,commands,datasetLabel,empty,esc,fmt,getSpec,icon,main,modal,showDialog,sizeOf,stamp,state,toast } from './ui.js';
import {uploadDialog} from './import.js';
export {uploadDialog};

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
function confirmRemove(kind,row,done){
  const data=kind==='datasets';
  showDialog(data?'移除数据':'删除导出记录',`<p>${data?'将移除本机工作区中的数据副本，已导出的图件会保留，使用此数据的配置将无法直接重绘。':'将同时删除此条记录和工作区内的对应图件。已下载的文件会保留。'}</p>
    <p class="instruction">${esc(data?datasetLabel(row):row.config.title||getSpec(row.config.figure).name)}</p>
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
    '变量':d.key,'工作表':d.sheet,'字段':d.headers?.join(' · '),'单位':d.units,
    '原始体维度':d.volume?.shape.join(' × '),'原始体大小':d.volume&&sizeOf(d.volume.size),
    '切片位置':d.volume&&('轴 '+d.volume.axis+' · 索引 '+d.volume.index),
    '纵轴 × 横轴':d.volume?.display_axes.map(n=>'轴 '+n).join(' × '),
    '读取选项':JSON.stringify(d.volume?.options??d.options),'数据 ID':d.id,
    [d.volume?'切片 SHA-256':'SHA-256']:d.sha256};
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
      <p class="subtle">普通文件保存副本，三维体仅保存选中的切片。绘图前请核对单位、轴序和采样。</p>
      ${state.datasets.length?`<ul class="recordlist">${state.datasets.map(d=>`
        <li><span class="file-icon">${icon('data',23)}</span><div class="grow"><h2>${esc(datasetLabel(d))}</h2>${dataInfo(d)}</div>
        <span class="range">${fmt(d.minimum)} — ${fmt(d.maximum)}${d.sample_interval_s?` · Δt ${d.sample_interval_s} s`:''}</span>
        <time>${stamp(d.created)}</time>
        <button class="btn" data-info="${d.id}">查看详情</button>
        <button class="icon-btn" data-delete="${d.id}" aria-label="删除数据">${icon('trash')}</button></li>`).join('')}</ul>`:`<button class="empty upload-empty" id="new-dataset">${icon('upload',32)}
        <strong>从本机导入数据</strong><span>科学数组、地震道集、表格或三维数据体切片</span></button>`}`;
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
