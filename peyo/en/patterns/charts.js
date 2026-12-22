
const byId = id => document.getElementById(id);
const palettes = [
  [['Ivory','#fff3d8'],['Teal','#135556'],['Coral','#dd6345']],
  [['Blush','#ffede5'],['Plum','#5b2247'],['Rose','#cb4868']],
  [['Pearl','#edf2ff'],['Indigo','#252e64'],['Gold','#e8ad35']]
];
// Each bit describes a bead in the upper half of a mirrored repeat.
const motifs = [
  ['Diamond',[0x0180,0x0240,0x0420,0x0810]],
  ['Chevron',[0x8181,0x4242,0x2424,0x1818]],
  ['Cross',[0x1818,0x1818,0x7e7e,0x7e7e]],
  ['Hourglass',[0x7ffe,0x3ffc,0x1ff8,0x0ff0]],
  ['Ripple',[0x0303,0x8484,0x4848,0x3030]],
  ['Twin peaks',[0x1010,0x2828,0x5454,0xaaaa]],
  ['Petals',[0x6666,0x9999,0x5a5a,0x3c3c]],
  ['Lattice',[0x8888,0x4444,0x2222,0x1111]],
  ['Eye',[0x07e0,0x1818,0x23c4,0x4422]],
  ['Steps',[0xc0c0,0x3030,0x0c0c,0x0303]]
];
const borders = [
  ['Rail',0xffff,0],['Dotted',0xaaaa,0],['Check',0xaaaa,0x5555],
  ['Dash',0xeeee,0],['Double',0xffff,0xffff],['Picot',0x8888,0xffff],
  ['Blocks',0xcccc,0xcccc],['Ladder',0xffff,0x8888],
  ['Ribbon',0xf0f0,0x0f0f],['Arches',0x6666,0x9999]
];
function pattern(index) {
  const [motif, middle] = motifs[Math.floor(index / 10)];
  const [edge, outer, inner] = borders[index % 10];
  const rows = [outer, inner, ...middle];
  const columns = Array.from({length:16}, (_,x) =>
    Array.from({length:12}, (_,y) => {
      const row = Math.min(y,11-y);
      const filled = rows[row] & (1 << (15-x));
      return filled ? (row < 2 ? 2 : 1) : 0;
    }));
  return {title:motif+' · '+edge, columns};
}
function draw(canvas, design, colors, labels) {
  const ctx = canvas.getContext('2d');
  const scale = canvas.width / 960;
  ctx.setTransform(scale,0,0,scale,0,0);
  ctx.fillStyle = '#fff';
  ctx.fillRect(0,0,960,600);
  ctx.font = 'bold 23px system-ui';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  design.columns.forEach((column,x) => column.forEach((color,y) => {
    const left = x*60+1;
    const top = y*48+(x%2)*24+1;
    ctx.fillStyle = colors[color][1];
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(left,top,58,46,9);
    else ctx.rect(left,top,58,46);
    ctx.fill();
    if (labels) {
      ctx.fillStyle = color === 1 ? 'white' : '#181818';
      ctx.fillText('ABC'[color],left+29,top+23);
    }
  }));
}
function slug(design) {
  return design.title.toLowerCase().replace(' · ','-').replaceAll(' ','-');
}
const params = new URLSearchParams(location.search);
const cards = [];
for (let n=1;n<=24;n++) byId('repeat').add(new Option(n,n));
byId('palette').value = ['Lagoon','Berry','Indigo'].find(name=>name===params.get('color')) || 'Lagoon';
const count = Number(params.get('repeat'));
byId('repeat').value = Number.isInteger(count) && count>=1 && count<=24 ? count : 1;
for (let i=0;i<100;i++) {
  const design = pattern(i);
  const link = byId('library').children[i];
  link.href = location.pathname+location.search+'#pattern-'+(i+1);
  link.onclick = () => { if (location.hash === link.hash) show(true); };
  const preview = document.createElement('canvas');
  preview.width = 320;
  preview.height = 200;
  preview.setAttribute('aria-hidden','true');
  draw(preview,design,palettes[0],false);
  link.replaceChildren(preview,design.title);


  cards.push(link);
}
function show(focus) {
  const match = /^#pattern-([1-9]\d?|100)$/.exec(location.hash);
  const index = match ? Number(match[1])-1 : Number(document.body.dataset.index || 0);
  const design = pattern(index);
  const colors = palettes[byId('palette').selectedIndex];
  const repeats = Number(byId('repeat').value);
  cards.forEach((card,i) => {
    if (i === index) card.setAttribute('aria-current','true');
    else card.removeAttribute('aria-current');
  });
  byId('name').textContent = design.title;
  const chart = byId('chart');
  chart.setAttribute('aria-label',design.title+' — 192 beads per repeat. Text chart follows.');
  byId('letters').textContent = design.columns.map(col=>col.map(c=>'ABC'[c]).join('')).join('\n');
  byId('counts').replaceChildren(...colors.map(([name,hex],i)=>{
    const item = document.createElement('li');
    item.style.borderColor = hex;
    item.textContent = 'ABC'[i]+' · '+name+' × '+design.columns.flat().filter(c=>c===i).length*repeats;
    return item;
  }));
  byId('save').download = 'peyo-'+(index+1)+'-'+byId('palette').value+'.png';
  draw(chart,design,colors,false);
  byId('save').href = chart.toDataURL();
  draw(chart,design,colors,true);
  const url = new URL(document.baseURI);
  url.hash = 'pattern-'+(index+1);
  url.searchParams.set('color',byId('palette').value);
  url.searchParams.set('repeat',repeats);
  byId('notice').textContent = '';
  byId('copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText(url.href);
      byId('notice').textContent = 'Link copied with colors and repeat count.';
    } catch {
      window.prompt('Copy this design link',url.href);
    }
  };
  const pin = new URL('https://www.pinterest.com/pin/create/button/');
  pin.searchParams.set('url',new URL(slug(design)+'/',document.baseURI).href);
  pin.searchParams.set('description',design.title+' | Free peyote bracelet pattern by Peyo');
  byId('pin').href = pin.href;
  const share = byId('share');
  share.hidden = true;
  const snapshot = url.href;
  share.dataset.url = snapshot;
  chart.toBlob(blob=>{
    if (!blob || snapshot !== share.dataset.url || !navigator.canShare || !navigator.share) return;
    const file = new File([blob],byId('save').download,{type:'image/png'});
    const data = {files:[file],title:design.title,text:design.title+' · '+repeats+' repeats '+url.href};
    if (!navigator.canShare(data)) return;
    share.hidden = false;
    share.onclick = async () => {
      try { await navigator.share(data); }
      catch (error) {
        if (error.name !== 'AbortError') byId('notice').textContent = 'Save the PNG and copy the design link to share manually.';
      }
    };
  });
  if (focus) {
    byId('design').focus({preventScroll:true});
    byId('design').scrollIntoView();
  }
}
window.addEventListener('hashchange',()=>{
  if (location.hash.startsWith('#pattern-') || !location.hash) show(true);
});
for (const id of ['palette','repeat']) byId(id).onchange = () => show(false);
show(location.hash.startsWith('#pattern-'));
