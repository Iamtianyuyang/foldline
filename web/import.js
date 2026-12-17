import { $,api,button,datasetLabel,esc,fmt,icon,modal,option,showDialog,sizeOf,state,toast } from './ui.js';
import {inputHint} from './gallery.js';

const seismic=['sgy','segy','su'];
const containers=['npz','mat','h5','hdf5','nc','nc4'];
const staged=['npy','xlsx',...containers,...seismic];
const extensions=['csv','tsv','txt','xyz','bin','dat',...staged];
const volumes=['npy','bin','dat',...seismic,...containers.filter(ext=>ext!=='npz')];
const rawSizes={float32:4,float64:8,int16:2,int32:4,uint16:2,uint8:1};
const maximum=64000000;
const unit=1024**3;
const list=shape=>shape.join(' × ');
const field=(label,name,items,value)=>`<label>${label}<select name="${name}" required>${items.map(([k,v])=>option(k,v,k===value)).join('')}</select></label>`;
const bytesOrder=[['','请选择'],['little','小端'],['big','大端']];
const header=checked=>`<label class="inline"><input name="header" type="checkbox" ${checked?'checked':''}>首行为表头</label>`;
function dimensions(raw){
  if(!raw||!/^\s*\d+(?:(?:\s*[,，×xX]\s*|\s+)\d+){0,2}\s*$/.test(raw))return [];
  const shape=raw.trim().split(/[,，×xX\s]+/).map(Number);
  return shape.every(n=>Number.isSafeInteger(n)&&n>0&&n<=4294967295)?shape:[];
}

function binaryFields(local){
  return `<label>文件维度${local?' · 三个正整数':' · 按存储顺序'}<input name="shape" autocomplete="off" placeholder="${local?'例如 1024, 4096, 2048':'例如 2000, 240'}" required></label>
    <div class="pair">
      ${field('数值类型','dtype',[['','请选择'],...Object.keys(rawSizes).map(k=>[k,k])],'')}
      ${field('字节序','endianness',bytesOrder,'')}
      ${field('内存顺序','order',[['','请选择'],['C','C · 行优先'],['F','F · 列优先']],'')}
      <label>偏移字节<input name="offset" type="number" required min="0" max="4294967295" value="0"></label>
    </div><p class="note" id="byte-check"></p>`;
}

function textFields(ext,hasHeader){
  const flex=['txt','dat','xyz'].includes(ext);
  return (flex?field('分隔符','delimiter',[['auto','自动识别'],['whitespace','空白字符'],['comma','逗号'],['tab','制表符'],['semicolon','分号']],'auto'):'')+
    header(hasHeader)+(ext==='xyz'?'<p class="note">按原列读取数值，不进行插值或重排。</p>':'');
}
function seismicFields(info,local){
  const {trace_count:n,sample_count:m,sample_interval_s:dt}=info;
  const label=n?`${n.toLocaleString('zh-CN')} 道 · 每道 ${m} 点${dt?' · Δt '+fmt(dt*1000)+' ms':''}`:esc(info.notice);
  const forced=local||n*m>maximum;
  return `<p class="note">${label}</p><div class="pair">
      ${field('字节序','endian',bytesOrder,info.endian??'')}
      ${forced?'<div class="fixed-mode">选取三维切片</div>':field('读取范围','seismicMode',[['full','全部道'],['plane','三维切片']],'full')}
    </div><div id="seismic-shape" ${forced?'':'hidden'}>
      <label>测线数、每线道数、每道样本数<input name="shape" placeholder="例如 400, 600, ${m||2000}" autocomplete="off" ${forced?'required':'disabled'}></label>
      <p class="note">按文件道序排列，每条测线的道数须相同。请确认测线和道的对应关系。</p>
    </div>`;
}

function selector(ext,info){
  if(ext==='xlsx'||containers.includes(ext)){
    const sheets=ext==='xlsx',choices=info.choices;
    const items=choices.map(c=>[c.key,c.key+(c.shape?' · '+list(c.shape):'')]);
    if(choices.length>1)items.unshift(['',sheets?'请选择工作表':'请选择变量']);
    return field(sheets?'工作表':'数组变量',sheets?'sheet':'key',items,items[0][0])+(sheets?header(false):'');
  }
  const a=info.choices[0];
  return `<p class="note">${list(a.shape)} · ${esc(a.dtype)} · ${a.order==='F'?'F 列优先':'C 行优先'}</p>`;
}
function planeFields(isSeismic){
  const axes=isSeismic?['测线 · 轴 0','道位置 · 轴 1','时间 · 轴 2']:['轴 0','轴 1','轴 2'];
  return `<div class="pair">
      ${field('固定轴','axis',axes.map((v,i)=>[String(i),v]),'0')}
      <label>切片索引 · 从 0 起<input name="index" type="number" value="0" min="0" required></label>
    </div>
    <div class="slice-slider"><span>0</span><input type="range" id="slice-range" aria-label="切片位置" min="0" step="1"><span id="last-index"></span></div>
    ${isSeismic?'':'<label class="inline"><input type="checkbox" name="transpose">交换横纵轴</label>'}
    <p id="output-shape" class="note" aria-live="polite"></p>`;
}
function bindFormat(form,file,ext,info,local,hasHeader){
  const raw=ext==='bin'||(local&&ext==='dat'),seis=seismic.includes(ext);
  const e=form.elements,format=$('#format',form),slices=$('#slice-fields',form);
  if(raw)format.innerHTML=binaryFields(local);
  else if(seis)format.innerHTML=seismicFields(info,local);
  else if(staged.includes(ext))format.innerHTML=selector(ext,info);
  else if(ext==='dat')format.innerHTML=field('DAT 文件内容','datMode',[['','请选择'],['text','文本表格'],['binary','裸二进制']],'')+'<div id="dat-fields"></div>';
  else format.innerHTML=textFields(ext,hasHeader);

  const getShape=()=>e.shape&&!e.shape.disabled?dimensions(e.shape.value):
    info.choices?.find(c=>!e.key||c.key===e.key.value)?.shape??[];
  const binary=()=>raw||e.datMode?.value==='binary';
  let previous='';
  function update(target){
    if(target===e.datMode&&target){
      $('#dat-fields',form).innerHTML=target.value==='binary'?binaryFields(false):target.value==='text'?textFields(ext,hasHeader):'';
    }
    if(target===e.seismicMode&&target){
      const visible=target.value==='plane';
      $('#seismic-shape',form).hidden=!visible;
      e.shape.disabled=!visible;e.shape.required=visible;
    }
    const shape=getShape(),isPlane=shape.length===3;
    if(e.shape&&!e.shape.disabled){
      const volume=local||seis;
      let problem=!shape.length||volume&&!isPlane?volume?'请填写三个正整数。':'请填写一至三个正整数。':'';
      if(!problem&&seis&&info.trace_count&&(shape[0]*shape[1]!==info.trace_count||shape[2]!==info.sample_count))
        problem='线数 × 每线道数需等于总道数，样本数须与道头一致。';
      if(binary()){
        const bytes=shape.reduce((a,b)=>a*b,1)*(rawSizes[e.dtype.value]||0)+Number(e.offset.value);
        const known=shape.length&&e.dtype.value;
        $('#byte-check',form).textContent=known?(bytes===file.size?
          '文件大小匹配 · '+sizeOf(bytes):
          `预期 ${bytes.toLocaleString('zh-CN')} 字节 · 实际 ${file.size.toLocaleString('zh-CN')} 字节`):'';
        if(known&&bytes!==file.size)problem='计算的字节数与文件大小不同，请核对维度、类型和偏移。';
      }
      e.shape.setCustomValidity(problem);
    }
    if(!isPlane){slices.replaceChildren();previous='';return}
    if(!e.axis)slices.innerHTML=planeFields(seis);
    const axis=Number(e.axis.value),limit=shape[axis]-1,range=$('#slice-range',form);
    const signature=shape.join(',')+':'+axis;
    e.index.max=range.max=String(limit);
    if(signature!==previous)e.index.value=String(Math.floor(shape[axis]/2));
    previous=signature;
    if(target===range)e.index.value=range.value;
    else range.value=e.index.value;
    $('#last-index',form).textContent=limit;
    const axes=[0,1,2].filter(i=>i!==axis);
    if(e.transpose?.checked||(seis&&axis!==2))axes.reverse();
    const plane=axes.map(i=>shape[i]);
    const order=seis?(axis===2?'测线 × 道':'时间 × '+(axis===0?'道':'测线')):`纵轴 ${axes[0]} · 横轴 ${axes[1]}`;
    const problem=plane[0]*plane[1]>maximum?'此切片超过 6400 万个值，请换一个轴。':'';
    e.axis.setCustomValidity(problem);
    $('#output-shape',form).textContent=problem||`${list(plane)} · ${order}`;
  }
  update();
  return {
    update,options(){
      const out={};
      if(e.header)out.header=e.header.checked;
      for(const k of ['key','sheet','delimiter','dtype','order','endianness','endian'])
        if(e[k])out[k]=e[k].value;
      if(e.offset)out.offset=Number(e.offset.value);
      if(e.shape&&!e.shape.disabled)out.shape=getShape();
      if(e.axis){
        out.slice={axis:Number(e.axis.value),index:Number(e.index.value)};
        if(e.transpose?.checked)out.slice.transpose=true;
      }
      return out;
    },
  };
}

async function guessHeader(file,ext){
  const text=(await file.slice(0,8192).text()).replace(/^\uFEFF/,'');
  const flex=['txt','xyz','dat'].includes(ext);
  const line=text.split(/\r?\n/).map(s=>s.trim()).find(s=>s&&(!flex||!/^(#|%|!|\/\/)/.test(s)));
  if(!line||line.includes('\0'))return false;
  const parts=(flex?line.replace(/\s+(#|%|!|\/\/).*$/,''):line).split(ext==='csv'?',':ext==='tsv'?'\t':/[\s,;]+/);
  // Never discard a partially numeric first record as a header by default.
  return parts.every(v=>v.trim()&&!/^[-+]?(nan|inf(inity)?)$/i.test(v)&&Number.isNaN(Number(v.replace(/[dD]/,'e'))));
}

export function uploadDialog(done,spec){
  showDialog('导入数据',`
    <form id="uploader">
      <div class="source segmented" role="group" aria-label="读取方式">
        <button type="button" id="file-mode" aria-pressed="true">普通文件</button>
        <button type="button" id="volume-mode" aria-pressed="false">三维数据体</button>
      </div>
      ${spec?`<p class="note">${esc(spec.name)} · ${esc(inputHint(spec))}</p>`:''}
      <fieldset id="import-fields">
        <div id="source-picker"></div>
        <div id="plane-layout">
          <div><div id="format"></div><div id="slice-fields"></div></div>
          <div id="plane-preview" hidden>
            <div class="plane-image">
              <img id="plane-image" alt="按所选索引读取的切片缩略图" hidden>
              <div id="plane-empty">${icon('layers',32)}<span>选择切片后可检查方向</span></div>
            </div>
            <p id="plane-stats" class="note"></p>
            ${button('preview-slice','plot','预览切片')}
          </div>
        </div>
      </fieldset>
      <p class="subtle" id="upload-note"></p>
      <p class="error" id="upload-error" role="alert"></p>
      <div id="upload-status" role="status" hidden><progress aria-label="导入进度"></progress><span></span></div>
      <div class="foot-actions">
        <button class="btn" type="button" id="cancel">取消</button>
        <button id="send" class="btn primary" disabled>检查并导入</button>
      </div>
    </form>`);
  const form=$('#uploader'),picker=$('#source-picker'),error=$('#upload-error'),send=$('#send');
  const status=$('#upload-status'),note=$('#upload-note'),fields=$('#import-fields');
  const plane=$('#plane-preview'),image=$('#plane-image'),stats=$('#plane-stats');
  let current,local=false,pending=false;
  function busy(message=''){
    pending=!!message;
    fields.disabled=pending;
    status.hidden=!pending;
    $('span',status).textContent=message;
    send.disabled=pending||!current?.format;
    send.textContent=local?'导入切片':'检查并导入';
    for(const id of ['#file-mode','#volume-mode'])$(id,form).disabled=pending;
  }
  const active=session=>session===current&&form.isConnected&&modal.open;
  function discard(){
    const old=current;
    current=null;
    if(!old)return;
    old.controller.abort();
    if(old.url)api(old.url,'DELETE').catch(()=>{});
  }
  function clearPreview(){
    image.hidden=true;image.removeAttribute('src');
    $('#plane-empty',form).hidden=false;
    stats.textContent='';
  }
  function reset(volume){
    discard();
    local=volume;
    const session=current={controller:new AbortController()};
    modal.classList.remove('wide');
    $('#file-mode',form).setAttribute('aria-pressed',String(!local));
    $('#volume-mode',form).setAttribute('aria-pressed',String(local));
    $('#format',form).replaceChildren();
    $('#slice-fields',form).replaceChildren();
    plane.hidden=true;
    clearPreview();
    error.textContent='';
    busy();
    if(local){
      note.textContent='支持 NPY、BIN、二进制 DAT、SEG-Y、SU、HDF5、MAT v7.3 和 NetCDF。只保存所选二维切片。';
      picker.innerHTML='<p class="note">正在读取本机文件列表…</p>';
      loadSources(session);
    }else{
      note.textContent='每份文件最多 1 GiB，选中的数组最多 6400 万个数值。更大的三维文件请用「三维数据体」。';
      picker.innerHTML=`<label class="droparea" id="drop">${icon('upload',27)}
        <strong id="filename">选择文件或拖放到此处</strong>
        <span>NPY · NPZ · MAT · HDF5 · NetCDF · BIN · SEG-Y · SU</span>
        <span>CSV · TSV · TXT · DAT · XYZ · XLSX</span>
        <input type="file" id="pick" accept="${extensions.map(x=>'.'+x).join(',')}">
      </label>`;
      const drop=$('#drop',form),pick=$('#pick',form);
      pick.onchange=()=>pick.files[0]&&choose(session,pick.files[0]);
      drop.ondragover=e=>{e.preventDefault();drop.classList.add('drag')};
      drop.ondragleave=()=>drop.classList.remove('drag');
      drop.ondrop=e=>{
        e.preventDefault();drop.classList.remove('drag');
        if(pending)return;
        if(e.dataTransfer.files.length!==1){error.textContent='请一次导入一份文件。';return}
        choose(session,e.dataTransfer.files[0]);
      };
    }
  }
  async function loadSources(session){
    try{
      const info=await api('volumes','GET',undefined,{},session.controller.signal);
      if(!active(session))return;
      picker.innerHTML=`${info.picker?`<button type="button" class="droparea" id="pick-volume">${icon('layers',28)}
        <strong>选择本机三维文件</strong><span>按索引读取，无需上传整个数据体</span></button>`:''}
        ${info.inbox.length?field(info.picker?'或从工作区 inbox 选择':'工作区 inbox','inbox',[['','选择文件'],...info.inbox.map(name=>[name,name])],''):'<p class="note">也可在工作区 inbox 放入数据文件，再重新打开此页。</p>'}
        ${!info.picker?'<p class="note">也可用命令行 import 从原路径直接选择切片。</p>':''}`;
      const pick=$('#pick-volume',form);
      if(pick)pick.onclick=()=>choose(session,{pick:true});
      if(form.elements.inbox)form.elements.inbox.onchange=e=>e.target.value&&choose(session,{name:e.target.value});
    }catch(err){if(active(session)){picker.replaceChildren();error.textContent=err.message}}
  }
  async function choose(session,selection){
    if(!active(session)||pending)return;
    const signal=session.controller.signal;
    error.textContent='';
    busy(local&&selection.pick?'请在系统窗口选择文件…':'正在读取文件信息…');
    let file=selection,info={},hasHeader=false;
    try{
      if(local){
        info=await api('volumes','POST',selection,{},signal);
        if(info.cancelled)return;
        file=info;
      }
      const ext=file.name.split('.').at(-1).toLowerCase();
      if(!extensions.includes(ext))throw new Error('不支持该文件格式，请核对扩展名。');
      if(!file.size)throw new Error('文件为空，请重新选择。');
      if(!local){
        if(file.size>unit)throw new Error(volumes.includes(ext)?
          '此文件超过 1 GiB，请切到「三维数据体」从本机选择文件。':'普通文件最大为 1 GiB。');
        if(staged.includes(ext)){
          busy('正在传输并读取文件头…');
          info=await api('datasets/probe?name='+encodeURIComponent(file.name),'POST',file,{'Content-Type':'application/octet-stream'},signal);
        }else if(ext!=='bin')hasHeader=await guessHeader(file,ext);
      }
      if(info.token)session.url=(local?'volumes/':'datasets/probe/')+info.token;
      if(!active(session)){
        if(session.url)api(session.url,'DELETE').catch(()=>{});
        return;
      }
      session.file=file;
      session.format=bindFormat(form,file,ext,info,local,hasHeader);
      picker.innerHTML=`<div class="chosen-file">${icon(local?'layers':'file',21)}
        <div><strong id="filename">${esc(file.name)}</strong><span>${sizeOf(file.size)}</span></div>
        <button type="button" class="link" id="replace-file">更换</button></div>`;
      $('#replace-file',form).onclick=()=>reset(local);
      if(local){
        modal.classList.add('wide');
        plane.hidden=false;
        note.textContent='按数组索引预览，单片最多 6400 万个值。导入后请填写物理采样和坐标原点。';
      }else{
        note.textContent='文件保存在本机。网格请核对轴序和采样，表格请核对列顺序与单位。';
      }
      busy();
      const first=$('input,select', $('#format',form));
      (first??$('#send',form)).focus({preventScroll:true});
    }catch(err){
      if(active(session)){
        error.textContent=err.message;
        const pick=$('#pick',form);
        if(pick)pick.value='';
        if(form.elements.inbox)form.elements.inbox.value='';
      }
    }finally{if(active(session))busy()}
  }
  function edit(event){
    if(!current?.format||pending)return;
    error.textContent='';
    current.format.update(event.target);
    clearPreview();
  }
  fields.oninput=edit;
  $('#file-mode',form).onclick=()=>{if(local)reset(false)};
  $('#volume-mode',form).onclick=()=>{if(!local)reset(true)};
  $('#cancel',form).onclick=()=>modal.close();
  modal.addEventListener('close',discard,{once:true});
  $('#preview-slice',form).onclick=async()=>{
    const session=current;
    if(pending||!session?.url||!form.reportValidity())return;
    const options=session.format.options();
    error.textContent='';
    clearPreview();
    busy('正在按索引读取切片…');
    try{
      const result=await api(session.url+'/preview','POST',options,{},session.controller.signal);
      if(!active(session))return;
      image.src='data:image/png;base64,'+result.image;
      image.hidden=false;
      $('#plane-empty',form).hidden=true;
      stats.textContent=`${list(result.shape)} · 第 0 行在${result.origin==='upper'?'上':'下'}方 · 范围 ${fmt(result.minimum)} 至 ${fmt(result.maximum)}`;
    }catch(err){if(active(session))error.textContent=err.message}
    finally{if(active(session))busy()}
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    const session=current;
    if(!session?.format||pending||send.disabled)return;
    const {file,url,controller}=session,options=session.format.options();
    error.textContent='';
    busy(options.slice?'正在提取并校验切片…':'正在读取数值并计算摘要…');
    try{
      const info=url?await api(url,'POST',options,{},controller.signal):
        await api('datasets?name='+encodeURIComponent(file.name),'POST',file,{'X-GFP-Options':JSON.stringify(options),'Content-Type':'application/octet-stream'},controller.signal);
      session.url=null;
      if(!state.datasets.some(x=>x.id===info.id))state.datasets.unshift(info);
      if(active(session)){
        current=null;
        modal.close();
        done(info);
        toast('已导入 '+datasetLabel(info)+' · '+list(info.shape));
      }
    }catch(err){
      if(active(session)){error.textContent=err.message;busy()}
    }
  };
  reset(false);
}
