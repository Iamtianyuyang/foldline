import { $, esc, icon, option } from './ui.js';
import { ramps } from './palettes.js';

const pageNames = {style:'样式', data:'数据', analysis:'分析'};

// Keep controls mounted on tab switches. Invalid fields on another tab still block export.
export function inspector(hasAnalysis, initial) {
  const shell = $('#inspector');
  const toggle = $('#panel-toggle');
  const strip = $('#sections');
  const menu = Object.keys(pageNames).filter(key => hasAnalysis || key !== 'analysis');
  strip.innerHTML = menu.map(key =>
    `<button type="button" id="tab-${key}" data-page="${key}" aria-controls="pane-${key}" role="tab">${pageNames[key]}</button>`
  ).join('');
  const tabs = [...strip.children];
  const offsets = {};
  const form = $('#settings');
  let active = initial;
  function select(page, keepScroll = false) {
    offsets[active] = form.scrollTop;
    active = menu.includes(page) ? page : 'style';
    tabs.forEach(btn => {
      const on = btn.dataset.page === active;
      btn.setAttribute('aria-selected',on);
      btn.tabIndex = on ? 0 : -1;
      $('#pane-' + btn.dataset.page).hidden = !on;
    });
    form.scrollTop = keepScroll ? form.scrollTop : offsets[active] || 0;
  }
  const setOpen = open => {
    shell.hidden = !open;
    toggle.setAttribute('aria-expanded', open);
    toggle.title = open ? '收起设置' : '显示设置';
    toggle.setAttribute('aria-label', toggle.title);
  };
  toggle.onclick = () => setOpen(shell.hidden);
  setOpen(true);
  strip.onclick = e => {
    const btn = e.target.closest('button');
    if (btn) select(btn.dataset.page);
  };
  strip.onkeydown = e => {
    const i = tabs.indexOf(e.target);
    if (i < 0) return;
    const index = {ArrowLeft:i-1, ArrowRight:i+1, Home:0, End:tabs.length-1}[e.key];
    if (index == null) return;
    e.preventDefault();
    const next = tabs[(index+tabs.length)%tabs.length];
    select(next.dataset.page);
    next.focus();
  };
  return {
    get active() { return active; },
    select, setOpen,
    restore() { select(active,true); },
  };
}

export function paletteField(palettes, palette, signed) {
  return `<div class="palette-field">
    <label for="palette">色图${signed ? '<span>对称色限</span>' : ''}</label>
    <div class="palette-row"><div class="palette-picker">
      <span class="ramp" aria-hidden="true"></span>
      <select name="palette" id="palette">${palettes.map(p => option(p,p,p===palette)).join('')}</select>
    </div>
    <button class="icon-btn" type="button" id="reverse" title="反转色图" aria-label="反转色图">${icon('swap',17)}</button></div>
  </div>`;
}

export function paintScale(form) {
  const palette = $('#palette', form)?.value;
  if (palette) {
    const reverse = palette.endsWith('_r');
    const stops = ramps[reverse ? palette.slice(0, -2) : palette];
    if (stops) $('.ramp',form).style.backgroundImage = `linear-gradient(${reverse ? '270' : '90'}deg,${stops.join(',')})`;
  }
  const bar = $('#clip-slider',form);
  if (bar) {
    bar.value = form.elements.percentile.value;
    bar.style.setProperty('--progress', (Number(bar.value)-90)*10+'%');
    bar.setAttribute('aria-valuetext', bar.value+'%');
  }
}

export function printControls(cfg, widths) {
  return `<section class="publication">
    <h2>论文版面</h2>
    <fieldset class="column-size"><legend>版面宽度</legend>
      ${widths.length===1 ? '<p class="fixed-width">双栏 · 7 in</p>' :
        `<div class="segmented width-select">${widths.map(([v],i)=>
        `<label title="${v} 英寸"><input type="radio" name="width" value="${v}" ${cfg.width===v?'checked':''}>
          <span><i aria-hidden="true"></i>${['单栏','1.5 栏','双栏'][i]}</span></label>`).join('')}</div>`}
    </fieldset>
    <label class="value-row">分辨率<select id="dpi" name="dpi">
      ${[300,450,600].map(d=>option(d,d+' dpi',d===cfg.dpi)).join('')}</select></label>
    <label class="inline"><input name="svg" type="checkbox" role="switch" ${cfg.svg?'checked':''}>同时导出 SVG</label>
    <p class="note" id="formats">${esc(formatSummary(cfg))}</p>
  </section>`;
}
export const formatSummary = cfg => 'PNG、PDF' + (cfg.svg ? '、SVG' : '') + ' 与重绘清单';

// One continuous edit (typing or dragging) is one step. Only this editor owns these snapshots.
export function changes(read, restore, signal) {
  const back = [], forward = [];
  let group = null;
  const sync = () => {
    $('#undo').disabled = !back.length;
    $('#redo').disabled = !forward.length;
  };
  const move = (from, to) => {
    if (!from.length || $('#settings').inert) return;
    group = null;
    to.push(read());
    restore(from.pop());
    sync();
  };
  $('#undo').onclick = () => move(back,forward);
  $('#redo').onclick = () => move(forward,back);
  const stop = () => {group = null;};
  $('#settings').addEventListener('change',stop);
  $('#settings').addEventListener('focusout',stop);
  addEventListener('keydown', e => {
    if (!(e.metaKey || e.ctrlKey) || e.altKey || e.target.closest('input,select,textarea,[contenteditable]') || $('#modal').open) return;
    const key = e.key.toLowerCase();
    if (!['z','y'].includes(key)) return;
    e.preventDefault();
    if (key === 'y' || e.shiftKey) move(forward,back);
    else move(back,forward);
  }, {signal});
  sync();
  return input => {
    if (input && group===input) return;
    group=input;
    forward.length = 0;
    back.push(read());
    if (back.length>40) back.shift();
    sync();
  };
}
