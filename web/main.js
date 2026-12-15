import { $, api, cache, esc, getSpec, icon, main, modal, showDialog, state, toast, button, saveText } from './ui.js';
import {gallery} from './gallery.js';
import {dataPage,historyPage} from './records.js';
import {editor} from './editor.js';

const nav={gallery:'图型库',plot:'绘图工作台',data:'数据管理',history:'导出记录'};
let epoch=0;
let dispose;
async function route(){
  const current=++epoch;
  if(modal.open)modal.close();
  if(dispose){dispose();dispose=null}
  let [page,id]=location.hash.slice(1).split('/');
  if(page==='replay'&&id)page='plot';
  if(!Object.hasOwn(nav,page))page='gallery';
  if(page==='plot'&&getSpec(id))state.lastPlot=id;
  $('#nav').innerHTML=Object.entries(nav).map(([key,name])=>`
    <a href="#${key==='plot'?key+'/'+state.lastPlot:key}" ${key===page?'aria-current="page"':''}>${icon(key)}${name}</a>`).join('');
  document.title=nav[page]+' · GFP Studio';
  window.scrollTo(0,0);
  if(page==='gallery'){gallery();return}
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
      state.assign=null;
      document.title=spec.name+' · GFP Studio';
      dispose=editor(spec,config,initial);
    }
  }catch(e){failure(e)}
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
  showDialog('使用说明',`
    <h3>从研究问题选择图型</h3><p>按研究方向筛选，或按 <kbd>/</kbd> 搜索。切换到清单视图查看输入要求，导出的图型清单会采用当前筛选结果。</p>
    <a class="link" href="/api/atlas.pdf" download>${icon('book',16)} 下载完整科研图谱 PDF</a>
    <h3>先预览，再导入数据</h3><p>每个图型都有合成示例，可在工作台下载。CSV 表格按标注的物理量和列顺序读取，网格支持 NPY、CSV、BIN，时间剖面还支持 SEG-Y / SU。上传上限为每份 32 MiB。</p>
    <h3>论文方法对比</h3><p>将同网格、同单位的结果按顺序放入对比面板。首幅用作指标基准，所有面板共用一个色限和一条色标。选择附加残差图可生成同一基准下的误差组图。按物理范围裁剪时，指标只统计选区中的采样点。独立误差图按预测值在前、参考值在后的顺序读取。</p>
    <a class="link" href="#plot/multi_method_comparison">打开多方法对比 ${icon('arrow',16)}</a>
    <h3>查看审查与复现参数</h3><p>工作台展示坐标、色限与审查信息。导出保存 PNG 和 PDF，可选 SVG。复现清单含配置、计算指标、数据摘要和版本。分享前请确认其中的数据文件名可公开。</p>
    <p>图型统计按可渲染的科研用途计数，配色和文件格式不重复计算。三维体与切片浏览使用 Python 包内的 CIGVis 工作流。</p>`);
}
async function init(){
  $('#mcp').innerHTML=icon('plug',17)+'<span>MCP 配置</span>';
  $('#mcp').onclick=mcp;$('#help').innerHTML=icon('help',21);$('#help').onclick=help;
  $('.skip').onclick=e=>{e.preventDefault();main.focus()};
  state.catalog=await api('catalog');
  state.specs=state.catalog.figures;
  state.favorites=new Set(cache('favorites',[]).filter(id=>getSpec(id)));
  addEventListener('hashchange',route);
  addEventListener('keydown',e=>{
    if(e.key==='/'&&!modal.open&&$('#search')&&e.target.tagName!=='INPUT'){
      e.preventDefault();$('#search').focus();
    }
  });
  await route();
}
init().catch(failure);
