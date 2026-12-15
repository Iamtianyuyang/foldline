import { $,api,esc,fmt,icon,main,option,state,toast,button,showDialog } from './ui.js';
import {inputHint} from './gallery.js';
import {uploadDialog,exportDone} from './records.js';
import {viewer} from './viewer.js';

const mapSelect=(key,label,values,current)=>`<label>${label}
  <select name="${key}" id="${key}">${values.map(([v,name])=>option(v,name,v===current)).join('')}</select></label>`;
const num=(key,label,n,min,max,step='any')=>`<label>${label}<input type="number" name="${key}" step="${step}" min="${min}" max="${max}" value="${n??''}" required></label>`;
const utility=(id,svg,label)=>`<button type="button" class="icon-btn" id="${id}" title="${label}" aria-label="${label}">${icon(svg,17)}</button>`;
const heading=(symbol,title)=>`<h2>${icon(symbol,17)}${title}</h2>`;

// Drafts only live in this tab. Switching to the data library never loses edits.
const drafts=new Map();

export function editor(spec,saved,initial){
  const key=spec.id;
  const comparison=key==='multi_method_comparison',errorMap=key==='error_map',pair=comparison||errorMap;
  const grid=spec.layout!=='table';
  const methodRows=comparison||key==='performance'||key==='convergence';
  const clip=grid&&!!spec.palette&&key!=='fk_spectrum';
  const life=new AbortController();
  const demo=()=>structuredClone(spec.demo);
  let cfg=structuredClone(saved??drafts.get(key)??spec.demo), timer, version=0, preview, exporting=false;
  const isDemo=()=>cfg.source==='demo';
  const setSource=(source)=>{
    cfg={...demo(),source,title:cfg.title,svg:cfg.svg,width:cfg.width,dpi:cfg.dpi,error_mode:cfg.error_mode};
    if(!isDemo()){
      cfg.datasets=Array.from({length:pair?2:1},()=> '');
      if(comparison)cfg.methods=['Reference','Method A'];
      cfg.sampling=grid?{dx:null,dy:null,x0:null,y0:null,order:'yx'}:null;
    }
    cfg.palette=defaultPalette();
  };
  const signed=()=>errorMap?cfg.error_mode!=='absolute':spec.signed&&cfg.field!=='velocity';
  const defaultPalette=()=>signed()===spec.signed?spec.palette:'viridis';
  const dataset=id=>state.datasets.find(d=>d.id===id);
  const nameField=i=>`<label>${key==='performance'&&i===0?'基准方法':comparison?'面板 '+String.fromCharCode(65+i):'方法 '+(i+1)}<input maxlength="20" name="method-${i}" value="${esc(cfg.methods[i])}" required></label>`;
  function selected(i,id){
    cfg.datasets[i]=id;
    const data=dataset(id);
    if(!data)return;
    if(data.sample_interval_s && cfg.sampling){
      if(pair)cfg.vertical='time';
      if(cfg.vertical==='time')cfg.sampling.dy=data.sample_interval_s;
    }
    if(comparison)cfg.methods[i]=data.name.replace(/\.[^.]+$/,'').slice(0,20);
    if(key==='performance')cfg.methods=Array.from({length:Math.min(8,data.shape[0])},(_,i)=>i===0?'Baseline':('Method '+i));
  }
  if(initial){setSource('data');selected(0,initial)}
  function sources(){
    if(isDemo()){
      const n=comparison?cfg.methods.length:errorMap?2:1;
      return `<div class="note">${esc(spec.purpose)}</div><div class="samples">${Array.from({length:n},(_,i)=>`<a class="link" href="/api/examples/${key}/${i}" download>${icon('download',14)}${n===1?'下载示例 '+(grid?'NPY':'CSV'):errorMap?['预测值','参考值'][i]:'示例 '+String.fromCharCode(65+i)}</a>`).join('')}</div>
       ${methodRows?`<div class="pair">${cfg.methods.map((_,i)=>nameField(i)).join('')}</div>`:''}`;
    }
    return `<p class="note">${esc(inputHint(spec))}</p>${cfg.datasets.map((id,i)=>{
      const d=dataset(id);
      const name=errorMap?['预测值 P','参考值 R'][i]:(comparison?'输入 '+String.fromCharCode(65+i)+(i===0?' · 基准':''):'数据文件');
      return `<div class="slot"><div class="row-label">${name}</div>
        <div class="file-chooser"><select aria-label="${name}" name="file-${i}" required>
        ${option('','请选择数据',!d)}${state.datasets.map(file=>option(file.id,file.name+'  ·  '+file.shape.join(' × '),id===file.id)).join('')}</select>
        <button class="btn" type="button" data-import="${i}" title="导入数据" aria-label="导入数据 ${i+1}">${icon('upload',16)}</button></div>
        ${d?`<div class="note">${esc(d.dtype)} · 范围 ${fmt(d.minimum)} ~ ${fmt(d.maximum)} ${d.sample_interval_s?' · Δt '+d.sample_interval_s+' s':''}</div>`:
          id?'<p class="error">原始数据已移除，请重新选择。</p>':''}
        ${comparison?nameField(i):''}</div>`;
    }).join('')}${methodRows&&!comparison?`<div class="pair">${cfg.methods.map((_,i)=>nameField(i)).join('')}</div>`:''}`;
  }
  function physical(){
    if(!grid)return '';
    const temporal=cfg.vertical==='time',map=spec.layout==='map';
    const s=cfg.sampling;
    const fieldOptions=[['amplitude','振幅 (a.u.)'],['pressure','压力 (Pa)']];
    if(pair)fieldOptions.push(['velocity','速度 (m/s)']);
    return `<section>${heading('tune','物理坐标')}
      ${isDemo()?`<p class="note">${map?'北向 × 东向':temporal?'时间 × 距离':'深度 × 距离'}，间距 Δx = ${s.dx} km，${map?'Δy':temporal?'Δt':'Δz'} = ${s.dy} ${temporal?'s':'km'}。原点 (${s.x0}, ${s.y0})。</p>`:`
      ${pair?mapSelect('vertical','纵轴',[['depth','深度 (km)'],['time','时间 (s)']],cfg.vertical):''}
      ${(pair||['shot_record','wavefield_snapshot','seismic_section'].includes(key))?mapSelect('field','输入物理量',fieldOptions,cfg.field):''}
      ${mapSelect('order','文件维度顺序',[['yx','纵轴 × 横轴 (Y, X)'],['xy','横轴 × 纵轴 (X, Y)']],s.order)}
      <div class="pair">${num('dx','Δx (km)',s.dx,1e-9,1e6)}
       ${num('dy',map?'Δy (km)':temporal?'Δt (s)':'Δz (km)',s.dy,1e-9,1e6)}
       ${num('x0','横轴原点 (km)',s.x0,-1e8,1e8)}${num('y0',temporal?'时间原点 (s)':'纵轴原点 (km)',s.y0,-1e8,1e8)}</div>
      ${pair?'<p class="note">两轴原点为首个采样中心。所有文件应具有相同的物理范围、坐标顺序与单位。</p>':''}`}
     ${key==='wiggle'?`<div class="pair">${num('skip','抽道间隔',cfg.skip,1,10000,1)}${num('gain','增益',cfg.gain,.05,8)}</div>`:''}
     </section>`;
  }
  function controls(){
    const available=state.catalog.palettes[signed()?'diverging':'sequential'];
    const palettes=[...new Set([defaultPalette(),...available,...available.map(v=>v.endsWith('_r')?v.slice(0,-2):v+'_r')])];
    const wide=comparison||['well_logs','impedance','performance'].includes(key);
    const widths=wide?[[7,'双栏 · 7″']]:[[3.5,'单栏 · 3.5″'],[5.5,'1.5 栏 · 5.5″'],[7,'双栏 · 7″']];
    $('#settings').innerHTML=`
    <section>${heading('data','数据来源')}
      <div class="segmented source">${['demo','data'].map((v,i)=>`<button type="button" data-source="${v}" aria-pressed="${cfg.source===v}">${i?'我的数据':'合成示例'}</button>`).join('')}</div>
      ${sources()}
      ${comparison?`<div class="actions">
        ${cfg.methods.length<4?button('add','plus','增加面板'):''}
        ${cfg.methods.length>2?button('remove-panel','minus','移除末幅'):''}</div>`:''}
      ${errorMap?mapSelect('error_mode','误差定义',[['signed','有符号误差'],['absolute','绝对误差'],['relative','相对误差']],cfg.error_mode):''}
      ${spec.note?`<p class="note">${esc(spec.note)}</p>`:''}
    </section>
    ${physical()}
    ${pair?`<section>${heading('compare','分析范围')}
      ${comparison?mapSelect('residuals','附加残差图',[['','不附加'],['signed','有符号误差'],['absolute','绝对误差'],['relative','相对误差']],cfg.residuals??''):''}
      ${cfg.residuals?`<p class="note">每幅与首图对比，组图使用独立的全局色限。${cfg.residuals==='relative'?'相对误差为 (P − R) / max(|R|, 1e−10)。':''}</p>`:''}
      <label class="inline"><input type="checkbox" name="roi" ${cfg.region?'checked':''}>按物理坐标裁剪</label>
      ${cfg.region?`<div class="pair">${['横向起点 (km)','横向终点 (km)',...(cfg.vertical==='time'?['起始时间 (s)','终止时间 (s)']:['起始深度 (km)','终止深度 (km)'])].map((t,i)=>num('roi-'+i,t,cfg.region[i],-1e8,1e8)).join('')}</div>
        <p class="note">所有面板、色限与指标使用相同的选区。</p>`:''}
      <label class="inline profile"><input type="checkbox" name="profile" ${cfg.profile_at!=null?'checked':''}>提取横向曲线与残差</label>
      ${cfg.profile_at!=null?num('profile_at',cfg.vertical==='time'?'取线时刻 (s)':'取线深度 (km)',cfg.profile_at,-1e8,1e8):''}
      <p class="note">位置取最近的采样中心，曲线与数值表随图件导出。</p>
    </section>`:''}
    <section>${heading('palette','图件样式')}
      <label>图题<input type="text" name="title" maxlength="80" value="${esc(cfg.title)}" placeholder="留空则不显示"></label>
      ${spec.palette?mapSelect('palette',signed()?'色图 · 对称色限':'色图',palettes.map(v=>[v,v]),cfg.palette):''}
      ${grid&&spec.palette?`<label class="inline"><input type="checkbox" name="fixed" ${cfg.clim?'checked':''}>锁定主图色限</label>`:''}
      ${cfg.clim?(signed()
        ?num('limit','绝对上限（正负对称）',cfg.clim[1],0,1e80)
        :`<div class="pair">${num('min','色限下界',cfg.clim[0],-1e80,1e80)}${num('max','色限上界',cfg.clim[1],-1e80,1e80)}</div>`):''}
      ${clip&&!cfg.clim?num('percentile',signed()?'绝对值截幅百分位 (%)':'上百分位 (%) · 下限取补数',cfg.percentile,90,100):''}
      <div class="pair">${mapSelect('width','版面宽度',widths,cfg.width)}
        ${mapSelect('dpi','分辨率',[[300,'300 dpi'],[450,'450 dpi'],[600,'600 dpi']],cfg.dpi)}</div>
      <p class="note">默认导出 PNG、PDF 和复现参数</p>
      <label class="inline"><input name="svg" type="checkbox" ${cfg.svg?'checked':''}>同时导出 SVG</label>
    </section>`;
  }
  main.className='editor';
  main.innerHTML=`<div class="plot-header"><a class="icon-btn" href="#gallery" aria-label="返回图型库">${icon('back',20)}</a>
    <h1>${spec.name}</h1><span class="plot-en">${spec.en}</span>
    <div class="actions">${utility('reset','refresh','重置为合成示例')}${button('export','download','导出图件',true)}</div></div>
    <div class="desk"><div id="drawing">
      <div class="paperbar"><strong id="status" role="status"></strong>
        <div class="zoom">${utility('zoomout','minus','缩小')}<button id="percent" title="实际显示比例">100%</button>${utility('zoomin','plus','放大')}
        <span></span>${utility('fit','size','适应窗口')}${utility('expand','gallery','专注预览')}</div></div>
      <div id="canvas"><div id="paper" hidden><img alt="${spec.name}预览" draggable="false"></div><div id="overlay" hidden></div>
      <output id="readout"></output></div>
      <div id="audit"></div>
    </div>
    <form id="settings" aria-label="绘图设置"></form></div>`;
  controls();
  const form=$('#settings'), display=viewer(life.signal),overlay=$('#overlay'),status=$('#status'),save=$('#export');
  let centres,lastRange;
  function showError(message){
    overlay.hidden=false;
    overlay.textContent=message;
    $('#paper').hidden=true;$('#audit').innerHTML='';
    save.disabled=true;status.textContent='等待输入';
    $('#readout').textContent='';
  }
  async function draw(v){
    preview=new AbortController();
    try{
      const result=await api('preview','POST',cfg,{},preview.signal);
      if(v!==version)return;
      display('data:image/png;base64,'+result.image,result.report);
      centres=result.report.metadata.grid_centres;
      lastRange=result.report.axes[0]?.clim;
      if(result.residual_image){
        const meta=result.report.metadata.residuals;
        const link=document.createElement('button');
        link.className='link';
        link.textContent='查看残差图';
        link.onclick=()=>showDialog('残差对比',`<img class="profile-preview" alt="残差对比图" src="data:image/png;base64,${result.residual_image}"><p>基准为 ${esc(meta.metadata.reference)}。${esc(meta.metadata.formula)}，色限 [${meta.axes[0].clim.map(fmt).join(', ')}]。</p>`,true);
        $('.audit-title').insertBefore(link,$('#details'));
      }
      if(result.profile_image){
        const meta=result.report.metadata.profile;
        const link=document.createElement('button');
        link.className='link';
        link.textContent='查看曲线 · '+fmt(meta.actual)+' '+meta.unit;
        link.onclick=()=>showDialog('横向曲线与残差',`<img class="profile-preview" alt="对比曲线图" src="data:image/png;base64,${result.profile_image}"><p>取样位置 ${fmt(meta.actual)} ${meta.unit}，虚线标记对应位置。完整数据随图件导出。</p>`,true);
        $('.audit-title').insertBefore(link,$('#details'));
      }
      status.textContent=(isDemo()?'合成示例':'导入数据')+' · '+result.report.figure_size.map(x=>+x.toFixed(2)).join(' × ')+' in';
      save.disabled=false;overlay.hidden=true;
    }catch(e){if(v===version)showError(e.message)}
  }
  function update(delay=260){
    const v=++version;
    clearTimeout(timer);preview?.abort();save.disabled=true;
    if(!form.checkValidity()||cfg.datasets.some(id=>!dataset(id))){
      const invalid=form.querySelector(':invalid');
      showError(invalid?.tagName==='SELECT'?'请选择每一份输入数据，或从本机导入。':'请填写完整、有效的参数后查看预览。');
      return;
    }
    status.textContent='正在生成预览…';
    overlay.hidden=true;
    timer=setTimeout(()=>draw(v),delay);
  }
  function rebuild(){controls();update(50)}
  form.onsubmit=e=>e.preventDefault();
  form.oninput=e=>{
    const input=e.target,k=input.name;
    const v=input.type==='number'?(input.value===''?null:Number(input.value)):input.type==='checkbox'?input.checked:input.value;
    if(k==='fixed'){
      cfg.clim=v?(lastRange?.map(n=>Number(n.toPrecision(12)))??[null,null]):null;rebuild();return;
    }
    if(k==='limit'){cfg.clim=[v===null?null:-v,v];update();return}
    if(k==='min'||k==='max'){cfg.clim[k==='min'?0:1]=v;update();return}
    if(k==='residuals'){cfg.residuals=v||null;rebuild();return}
    if(k==='roi'){
      cfg.region=v?(centres?.map(n=>Number(n.toPrecision(15)))??[null,null,null,null]):null;rebuild();return;
    }
    if(k==='profile'){
      cfg.profile_at=v?(centres?Number(((centres[2]+centres[3])/2).toPrecision(10)):0):null;rebuild();return;
    }
    if(k.startsWith('roi-')){cfg.region[+k.slice(4)]=v;update();return}
    if(k.startsWith('file-')){selected(+k.slice(5),v);rebuild();return}
    if(k.startsWith('method-'))cfg.methods[+k.slice(7)]=v;
    else if(['dx','dy','x0','y0','order'].includes(k))cfg.sampling[k]=v;
    else cfg[k]=['dpi','width'].includes(k)?Number(v):v;
    if(k==='vertical'){cfg.sampling.dy=null;cfg.sampling.y0=null;cfg.region=null;cfg.profile_at=null;centres=null;rebuild();return}
    if(['field','error_mode'].includes(k)){
      cfg.clim=null;lastRange=null;cfg.palette=defaultPalette();cfg.percentile=signed()?99:100;rebuild();return;
    }
    if(k==='svg'||k==='dpi')return;
    update();
  };
  form.onclick=e=>{
    const b=e.target.closest('button');
    if(!b)return;
    if(b.dataset.source){
      if(b.dataset.source===cfg.source)return;
      centres=lastRange=null;setSource(b.dataset.source);rebuild();
    }else if(b.dataset.import!=null){
      uploadDialog(d=>{if(!life.signal.aborted){selected(+b.dataset.import,d.id);rebuild()}},spec);
    }else if(b.id==='add'){
      cfg.methods.push('Method '+String.fromCharCode(64+cfg.methods.length));
      if(!isDemo())cfg.datasets.push('');rebuild();
    }else if(b.id==='remove-panel'){
      cfg.methods.pop();if(!isDemo())cfg.datasets.pop();rebuild();
    }
  };
  $('#reset').onclick=()=>{if(!exporting){cfg=demo();centres=lastRange=null;rebuild();$('#fit').click()}};
  save.onclick=async()=>{
    if(exporting||save.disabled)return;
    exporting=true;save.disabled=true;save.textContent='正在导出…';form.inert=true;
    try{
      const row=await api('exports','POST',cfg);
      if(!life.signal.aborted)exportDone(row);else toast('图件已保存至导出记录');
    }catch(e){toast(e.message)}
    finally{exporting=false;save.disabled=false;save.innerHTML=icon('download',17)+'导出图件';form.inert=false}
  };
  update(0);
  return ()=>{drafts.set(key,structuredClone(cfg));version++;clearTimeout(timer);preview?.abort();life.abort()};
}
