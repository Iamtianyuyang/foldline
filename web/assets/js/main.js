import { $, api, cache, esc, getSpec, icon, main, head, commands, edits, modal, showDialog, state, toast, button, saveText } from './ui.js';
import {gallery} from './gallery.js';
import {dataPage,historyPage} from './records.js';
import {editor} from './editor.js';

const nav={plot:'绘图工作台',gallery:'图型库',data:'数据管理',history:'导出记录'};
const short={plot:'绘图',gallery:'图型库',data:'数据',history:'记录'};
let epoch=0;
let dispose, focusSearch=false;
async function route(){
  const current=++epoch;
  if(modal.open)modal.close();
  if(dispose){dispose();dispose=null}
  let [page,id]=location.hash.slice(1).split('/');
  if(page==='replay'&&id)page='plot';
  if(!page)page='plot';
  if(!Object.hasOwn(nav,page))page='gallery';
  document.body.dataset.page=page;
  head.replaceChildren(); commands.replaceChildren(); edits.replaceChildren();
  if(page==='plot'&&getSpec(id))state.lastPlot=id;
  $('#nav').innerHTML=Object.entries(nav).map(([key,name])=>`
    <a href="#${key==='plot'?key+'/'+state.lastPlot:key}" aria-label="${name}" title="${name}" ${key===page?'aria-current="page"':''}>${icon(key,21)}<span>${short[key]}</span></a>`).join('');
  document.title=nav[page]+' · 层迹 Foldline';
  window.scrollTo(0,0);
  if(page==='gallery'){
    gallery();
    if(focusSearch)$('#search').focus();
    focusSearch=false;
    return;
  }
  focusSearch=false;
  main.className='';main.innerHTML='<p class="busy">正在读取工作区…</p>';
  try{
    if(page==='history'){
      state.exports=await api('exports');
      if(epoch===current)historyPage();
    }else{
      state.datasets=await api('datasets');
      if(epoch!==current)return;
      if(page==='data'){dataPage();return}
      let config,initial=state.assign;
      if(location.hash.startsWith('#replay/')){
        if(!/^[a-f0-9]{32}$/.test(id))throw new Error('无效记录');
        config=(await api('exports/'+id)).config;
        initial=null;
        if(epoch!==current)return;
      }
      const spec=getSpec(config?.figure??id??state.lastPlot);
      if(!spec)throw new Error('图型不存在');
      state.lastPlot=spec.id;
      $('#nav [aria-current]').href='#plot/'+spec.id;
      state.assign=null;
      document.title=spec.name+' · 层迹 Foldline';
      dispose=editor(spec,config,initial);
    }
  }catch(e){if(epoch===current)failure(e)}
}
function failure(error){
  main.innerHTML=`<div class="empty"><h2>加载失败</h2><p>${esc(error.message)}</p>
    ${button('again','refresh','重新加载')}</div>`;
  $('#again').onclick=()=>location.reload();
}
async function mcp(){
  showDialog('MCP 配置','<p class="busy">正在检查本机绘图引擎…</p>');
  const box=$('.modalbody');
  try{
    const data=await api('status');
    if(!box.isConnected)return;
    const config=JSON.stringify(data.mcp,null,2);
    box.innerHTML=`<p>在支持 stdio 的客户端中合并以下配置。启动的进程将使用当前工作区。</p>
      <pre id="mcp-config">${esc(config)}</pre>
      <div class="actions">${button('copy','copy','复制配置',true)}${button('config-file','download','保存 JSON')}</div>
      <h3>调用示例</h3><p>用 <code>list_figures</code> 查图，调用 <code>describe_figure</code> 核对单位和列顺序。下面的参数适用于 <code>preview_figure</code> 和 <code>render_figure</code>。</p>
      <pre>{"figure":"multi_method_comparison","source":"demo"}</pre>
      <p>本机数据可以直接在「数据管理」中导入，也可以放入工作区的 <code>inbox</code> 文件夹再调用 <code>import_dataset</code>。通过 <code>list_datasets</code> 获取数据 ID。</p>
      <dl><dt>工作区</dt><dd>${esc(data.workspace)}</dd><dt>绘图环境</dt><dd>Python ${data.engine.python} · Matplotlib ${data.engine.matplotlib} · ${data.engine.cigvis?'CIGVis '+data.engine.cigvis:'二维兼容模式'}</dd></dl>`;
    $('#copy').onclick=async()=>{try{await navigator.clipboard.writeText(config);$('#copy').textContent='已复制'}catch{toast('请手动复制配置文本，或保存 JSON。')}};
    $('#config-file').onclick=()=>saveText('gfp-mcp.json',config,'application/json');
  }catch(e){box.textContent=e.message}
}
function help(){
  showDialog('层迹 Foldline · 使用说明',`
    <h3>从单炮记录开始</h3><p>在「样式」调整色图和版面，在「数据」导入文件或下载示例。点击顶部的侧栏图标收起设置，点击画布下方的展开图标专注看图，按 <kbd>Esc</kbd> 退出。撤销与重做保留本次编辑的最近 40 步。</p>
    <h3>图型库</h3><p>按研究方向筛选，或按 <kbd>/</kbd> 搜索。切换到清单视图查看输入要求，导出的图型清单会采用当前筛选结果。</p>
    <a class="link" href="/api/atlas.pdf" download>${icon('book',16)} 下载完整科研图谱 PDF</a>
    <h3>先预览，再导入数据</h3><p>每个图型都有合成示例，可在工作台下载。普通文件上限 1 GiB，支持科学数组、地震道集、文本表格与 Excel。在多变量文件里选择数组或工作表，再按图型核对列顺序和单位。</p>
    <h3>从三维体提取切片</h3><p>在「导入数据」选择「三维数据体」。从本机打开 NPY、BIN、二进制 DAT、SEG-Y、SU、HDF5、MAT v7.3 或 NetCDF，按轴和索引取一张切片。每份数组或切片最多 6400 万个值。垂直剖面和水平时间切片分别绘图。</p>
    <h3>论文方法对比</h3><p>将同网格、同单位的结果按顺序放入对比面板。首幅用作指标基准，所有面板共用一个色限和一条色标。在「分析」中选择附加残差图可生成同一基准下的误差组图。按物理范围裁剪时，指标只统计选区中的采样点。独立误差图按预测值在前、参考值在后的顺序读取。</p>
    <a class="link" href="#plot/multi_method_comparison">打开多方法对比 ${icon('arrow',16)}</a>
    <h3>查看审查与复现参数</h3><p>点击画布下方的「图件审查」核对坐标与色限，按「对比指标」查看误差统计。导出保存 PNG 和 PDF，可选 SVG。复现清单含配置、计算指标、数据摘要和版本。分享前请确认其中的数据文件名可公开。</p>
    <p>图型统计按可渲染的科研用途计数，配色和文件格式不重复计算。交互式三维场景使用 Python 包内的 CIGVis 工作流。</p>`);
}
async function init(){
  $('#mcp').innerHTML=icon('plug',20)+'<span>MCP</span>';
  $('#mcp').onclick=mcp;$('#help').innerHTML=icon('help',20)+'<span>帮助</span>';$('#help').onclick=help;
  $('.skip').onclick=e=>{e.preventDefault();main.focus()};
  state.catalog=await api('catalog');
  state.specs=state.catalog.figures;
  $('.logo').onclick=e=>{e.preventDefault();location.hash='plot/'+state.lastPlot};
  state.favorites=new Set(cache('favorites',[]).filter(id=>getSpec(id)));
  addEventListener('hashchange',route);
  addEventListener('keydown',e=>{
    if(e.key==='/'&&!modal.open&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest('input,select,textarea,[contenteditable]')){
      e.preventDefault();
      if($('#search'))$('#search').focus();
      else{focusSearch=true;location.hash='gallery'}
    }
  });
  await route();
}
init().catch(failure);
