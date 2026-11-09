// New scene types (9 Nov, after "all graphics look the same" on Bilim v2). Every one draws over the chosen picture
// (bg) and has a 'stil' (0, 1, 2) that changes colour and layout, so the same type twice does not look identical.
//   boyut     two shapes grow to their real size ratio (planet sizes, a storm vs the Earth)
//   halka     a ring fills to a percentage (%70 dark energy)
//   noktalar  a grid of dots, some light up (1 in 10 people)
//   zaman     a timeline, marks slide in one by one
//   isaret    a ring and a label on a point of the picture itself
//   sinyal    an oscilloscope line, a spike (radio bursts, the Wow signal)
//   daktilo   a short note typed letter by letter
//   rota      a path drawn across the picture from A to B (migrations, journeys)
import React from 'react';
import {AbsoluteFill, Easing, interpolate, random, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Base, Bg, Dust, GOLD, Rise, SANS, SERIF, Title, Vignette, clamp, useFade} from './ortak';

const num = (v: unknown, d = 0) => (v === undefined || v === '' || isNaN(Number(v)) ? d : Number(v));
const PAL = [
  {a: '#6aa0ff', b: '#e9894a', hi: GOLD},
  {a: '#7fd1c7', b: '#d9668f', hi: '#f2e6c9'},
  {a: '#b49cff', b: '#f0b45a', hi: '#9fe0ff'},
];
const pal = (s?: number) => PAL[Math.abs(Math.round(num(s, 0))) % PAL.length];
const shadow = '0 2px 14px rgba(0,0,0,0.9)';
const Shell: React.FC<{p: Base & {baslik?: string; ust?: string}; dim?: number; children: React.ReactNode}> = ({p, dim = 0.6, children}) => (
  <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
    <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={dim} push={0.04} />
    <Dust n={30} />
    <Vignette strength={0.8} />
    <Title text={p.baslik} sub={p.ust} />
    {children}
  </AbsoluteFill>
);
const Note: React.FC<{text?: string; delay?: number; style?: React.CSSProperties}> = ({text, delay = 90, style}) =>
  text ? <Rise delay={delay} style={{position: 'absolute', left: 110, bottom: 100, width: 1300, color: '#eee', fontFamily: SANS,
    fontSize: 36, lineHeight: 1.4, textShadow: shadow, ...style}}>{text}</Rise> : null;

// --- boyut ---
export type BoyutProps = Base & {baslik?: string; ust?: string; a?: string; a_deger?: number; a_metin?: string; b?: string;
  b_deger?: number; b_metin?: string; not?: string; stil?: number; alan?: boolean};
export const Boyut: React.FC<BoyutProps> = (p) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const c = pal(p.stil);
  const A = Math.max(1e-9, num(p.a_deger, 1)), B = Math.max(1e-9, num(p.b_deger, 1));
  const ra = p.alan ? Math.sqrt(A) : A, rb = p.alan ? Math.sqrt(B) : B;      // alan=evet: values are areas
  const max = Math.max(ra, rb), big = 270;
  const g1 = spring({frame: f - 20, fps, config: {damping: 200}, durationInFrames: 60});
  const g2 = spring({frame: f - 60, fps, config: {damping: 200}, durationInFrames: 70});
  const R1 = Math.max(6, big * ra / max) * g1, R2 = Math.max(6, big * rb / max) * g2;
  const fa = big * ra / max, fb = big * rb / max, gapX = 220, span = 2 * fa + 2 * fb + gapX;   // final radii, side by side
  const base = 820, x1 = 960 - span / 2 + fa, x2 = 960 + span / 2 - fb;
  const ball = (x: number, r: number, col: string) => (
    <div style={{position: 'absolute', left: x - r, top: base - 2 * r, width: 2 * r, height: 2 * r, borderRadius: '50%',
      background: `radial-gradient(circle at 35% 30%, ${col}, rgba(0,0,0,0.85) 85%)`, boxShadow: `0 0 40px ${col}55`}} />
  );
  const label = (x: number, t1?: string, t2?: string, d = 40) => (
    <Rise delay={d} style={{position: 'absolute', left: x - 260, width: 520, top: base + 24, textAlign: 'center'}}>
      <div style={{color: '#ddd', fontFamily: SANS, fontSize: 30, textShadow: shadow}}>{t1}</div>
      <div style={{color: c.hi, fontFamily: SERIF, fontSize: 44, fontWeight: 700, textShadow: shadow}}>{t2}</div>
    </Rise>
  );
  return (
    <Shell p={p} dim={0.5}>
      {ball(x1, R1, c.a)}{ball(x2, R2, c.b)}
      {label(x1, p.a, p.a_metin, 50)}{label(x2, p.b, p.b_metin, 90)}
      <Note text={p.not} delay={130} style={{bottom: 40}} />
    </Shell>
  );
};

// --- halka ---
export type HalkaProps = Base & {baslik?: string; ust?: string; deger?: number; metin?: string; not?: string; stil?: number};
export const Halka: React.FC<HalkaProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const v = interpolate(f, [25, 120], [0, Math.min(100, num(p.deger, 50))], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const R = 230, C = 2 * Math.PI * R;
  const cx = (num(p.stil, 0) % 2) ? 1380 : 960, cy = 560;
  return (
    <Shell p={p} dim={0.45}>
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={26} />
        <circle cx={cx} cy={cy} r={R} fill="none" stroke={c.a} strokeWidth={26} strokeLinecap="round"
          strokeDasharray={`${(C * v) / 100} ${C}`} transform={`rotate(-90 ${cx} ${cy})`} style={{filter: `drop-shadow(0 0 18px ${c.a})`}} />
      </svg>
      <div style={{position: 'absolute', left: cx - 300, width: 600, top: cy - 70, textAlign: 'center', color: c.hi, fontFamily: SERIF,
        fontSize: 120, fontWeight: 700, textShadow: shadow}}>%{Math.round(v)}</div>
      {p.metin ? <Rise delay={110} style={{position: 'absolute', left: cx - 300, width: 600, top: cy + 70, textAlign: 'center',
        color: '#ddd', fontFamily: SANS, fontSize: 32, textShadow: shadow}}>{p.metin}</Rise> : null}
      <Note text={p.not} delay={140} style={{bottom: 60}} />
    </Shell>
  );
};

// --- noktalar ---
export type NoktalarProps = Base & {baslik?: string; ust?: string; toplam?: number; vurgu?: number; metin?: string; not?: string; stil?: number};
export const Noktalar: React.FC<NoktalarProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const n = Math.max(1, Math.min(200, Math.round(num(p.toplam, 100)))), k = Math.max(0, Math.min(n, Math.round(num(p.vurgu, 10))));
  const cols = n <= 20 ? n : 20, rows = Math.ceil(n / cols), gap = 62;
  const left = 960 - ((cols - 1) * gap) / 2, top = 600 - ((rows - 1) * gap) / 2;
  // which dots light up: scattered like people in a crowd, the same every render (seeded), not in a column
  const order = new Array(n).fill(0).map((_, i) => i).sort((a, b) => random(`d${a}`) - random(`d${b}`));
  const lit = new Set<number>(order.slice(0, k));
  return (
    <Shell p={p} dim={0.4}>
      {new Array(n).fill(0).map((_, i) => {
        const appear = interpolate(f, [10 + i * 0.4, 22 + i * 0.4], [0, 1], clamp);
        const on = lit.has(i) && f > 90 + [...lit].indexOf(i) * 4;
        return <div key={i} style={{position: 'absolute', left: left + (i % cols) * gap - 14, top: top + Math.floor(i / cols) * gap - 14,
          width: 28, height: 28, borderRadius: 14, opacity: appear, transform: `scale(${on ? 1.25 : 1})`,
          background: on ? c.b : 'rgba(255,255,255,0.28)', boxShadow: on ? `0 0 18px ${c.b}` : 'none'}} />;
      })}
      {p.metin ? <Rise delay={120} style={{position: 'absolute', left: 0, width: 1920, top: top + rows * gap + 10, textAlign: 'center',
        color: c.hi, fontFamily: SERIF, fontSize: 52, fontWeight: 700, textShadow: shadow}}>{p.metin}</Rise> : null}
      <Note text={p.not} delay={150} style={{bottom: 50}} />
    </Shell>
  );
};

// --- zaman --- olaylar="1977:Vay! sinyali|2017:Yıldızlararası ziyaretçi"
export type ZamanProps = Base & {baslik?: string; ust?: string; olaylar?: string; not?: string; stil?: number};
export const Zaman: React.FC<ZamanProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const ev = String(p.olaylar || '').split('|').map((s) => s.split(':')).filter((x) => x[0]).map(([a, ...b]) => [a.trim(), b.join(':').trim()]);
  const y = 600, x0 = 180, x1 = 1740;
  const line = interpolate(f, [10, 60], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  return (
    <Shell p={p} dim={0.45}>
      <div style={{position: 'absolute', left: x0, top: y, height: 3, width: (x1 - x0) * line, background: 'rgba(255,255,255,0.6)'}} />
      {ev.map(([t, d], i) => {
        const x = ev.length === 1 ? (x0 + x1) / 2 : x0 + 80 + ((x1 - x0 - 160) * i) / (ev.length - 1);
        const s = 50 + i * 35;
        const o = interpolate(f, [s, s + 20], [0, 1], clamp);
        const up = i % 2 === 0;
        return (
          <div key={i} style={{opacity: o}}>
            <div style={{position: 'absolute', left: x - 13, top: y - 12, width: 26, height: 26, borderRadius: 13, background: c.b,
              boxShadow: `0 0 18px ${c.b}`}} />
            <div style={{position: 'absolute', left: x - 220, width: 440, top: up ? y - 150 : y + 40, textAlign: 'center',
              transform: `translateY(${(1 - o) * (up ? 16 : -16)}px)`}}>
              <div style={{color: c.hi, fontFamily: SERIF, fontSize: 50, fontWeight: 700, textShadow: shadow}}>{t}</div>
              <div style={{color: '#e6e6e6', fontFamily: SANS, fontSize: 30, textShadow: shadow}}>{d}</div>
            </div>
          </div>
        );
      })}
      <Note text={p.not} delay={60 + ev.length * 35} style={{bottom: 70}} />
    </Shell>
  );
};

// --- isaret --- a ring and a label on the picture itself (x, y: 0-1 of the frame)
export type IsaretProps = Base & {baslik?: string; ust?: string; x?: number; y?: number; etiket?: string; alt?: string; not?: string; stil?: number};
export const Isaret: React.FC<IsaretProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const cx = num(p.x, 0.62) * 1920, cy = num(p.y, 0.45) * 1080;
  const r = interpolate(f, [20, 50], [0, 70], {...clamp, easing: Easing.out(Easing.back(1.4))});
  const pulse = (f % 60) / 60;
  const lx = cx > 960 ? Math.max(80, cx - 700) : Math.min(1460, cx + 260), ly = cy < 540 ? cy + 180 : cy - 260;
  const lineT = interpolate(f, [45, 75], [0, 1], clamp);
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={0.85} push={0.03} />
      <Vignette strength={0.6} />
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <circle cx={cx} cy={cy} r={r} fill="none" stroke={c.hi} strokeWidth={3} />
        <circle cx={cx} cy={cy} r={r + pulse * 60} fill="none" stroke={c.hi} strokeWidth={2} opacity={(1 - pulse) * 0.6} />
        <line x1={cx + (lx > cx ? r : -r) * 0.7} y1={cy + (ly > cy ? r : -r) * 0.7}
          x2={cx + ((lx > cx ? lx : lx + 360) - cx) * lineT} y2={cy + (ly + 30 - cy) * lineT} stroke={c.hi} strokeWidth={2} />
      </svg>
      <Rise delay={75} style={{position: 'absolute', left: lx, top: ly, width: 380, padding: '16px 22px', borderRadius: 10,
        background: 'rgba(0,0,0,0.55)', borderLeft: `3px solid ${c.hi}`}}>
        <div style={{color: 'white', fontFamily: SERIF, fontSize: 44, fontWeight: 700, textShadow: shadow}}>{p.etiket}</div>
        {p.alt ? <div style={{color: c.hi, fontFamily: SANS, fontSize: 28, textShadow: shadow, marginTop: 6}}>{p.alt}</div> : null}
      </Rise>
      <Title text={p.baslik} sub={p.ust} />
      <Note text={p.not} delay={120} />
    </AbsoluteFill>
  );
};

// --- sinyal --- a scrolling line with a spike in the middle
export type SinyalProps = Base & {baslik?: string; ust?: string; metin?: string; not?: string; stil?: number};
export const Sinyal: React.FC<SinyalProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const pts: string[] = [];
  const spikeAt = 90;
  for (let x = 0; x <= 1920; x += 8) {
    const t = f - (1920 - x) / 14;                                  // the line moves right to left
    const noise = Math.sin(t * 0.9 + x * 0.05) * 6 + Math.sin(t * 2.3 + x * 0.013) * 4;
    const sp = Math.exp(-Math.pow((t - spikeAt) / 6, 2)) * 260;
    pts.push(`${x},${600 - noise - sp}`);
  }
  return (
    <Shell p={p} dim={0.35}>
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        {[0, 1, 2, 3, 4].map((i) => <line key={i} x1={0} x2={1920} y1={400 + i * 80} y2={400 + i * 80} stroke="rgba(255,255,255,0.07)" />)}
        <polyline points={pts.join(' ')} fill="none" stroke={c.a} strokeWidth={3} style={{filter: `drop-shadow(0 0 10px ${c.a})`}} />
      </svg>
      {p.metin ? <Rise delay={spikeAt + 20} style={{position: 'absolute', left: 110, top: 300, color: c.hi, fontFamily: SERIF,
        fontSize: 64, fontWeight: 700, textShadow: shadow}}>{p.metin}</Rise> : null}
      <Note text={p.not} delay={spikeAt + 50} />
    </Shell>
  );
};

// --- daktilo --- a short note typed letter by letter
export type DaktiloProps = Base & {baslik?: string; ust?: string; metin?: string; alt?: string; stil?: number};
export const Daktilo: React.FC<DaktiloProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const txt = String(p.metin || '');
  const n = Math.floor(interpolate(f, [25, 25 + txt.length * 2.2], [0, txt.length], clamp));
  const cursor = Math.floor(f / 15) % 2 === 0 || n < txt.length;
  const paper = num(p.stil, 0) % 2 === 1;
  return (
    <Shell p={p} dim={0.4}>
      <div style={{position: 'absolute', left: 260, right: 260, top: 360, padding: '50px 60px', borderRadius: 8,
        background: paper ? 'rgba(236,226,200,0.92)' : 'rgba(0,0,0,0.45)', boxShadow: '0 10px 50px rgba(0,0,0,0.6)'}}>
        <div style={{fontFamily: '"Courier New", monospace', fontSize: 58, lineHeight: 1.35, color: paper ? '#2a2420' : c.hi,
          whiteSpace: 'pre-wrap'}}>{txt.slice(0, n)}<span style={{opacity: cursor ? 1 : 0}}>▌</span></div>
        {p.alt ? <Rise delay={30 + txt.length * 2.2} style={{marginTop: 24, fontFamily: SANS, fontSize: 30,
          color: paper ? '#5a4c40' : '#ddd'}}>{p.alt}</Rise> : null}
      </div>
    </Shell>
  );
};

// --- rota --- a path drawn across the picture: from (x1,y1) to (x2,y2), bending up (egri > 0) or down
export type RotaProps = Base & {baslik?: string; ust?: string; x1?: number; y1?: number; x2?: number; y2?: number; egri?: number;
  bas_etiket?: string; son_etiket?: string; mesafe?: string; not?: string; stil?: number};
export const Rota: React.FC<RotaProps> = (p) => {
  const f = useCurrentFrame();
  const c = pal(p.stil);
  const ax = num(p.x1, 0.2) * 1920, ay = num(p.y1, 0.35) * 1080, bx = num(p.x2, 0.75) * 1920, by = num(p.y2, 0.7) * 1080;
  const mx = (ax + bx) / 2, my = (ay + by) / 2 - num(p.egri, 0.25) * 1080;
  const t = interpolate(f, [30, 150], [0, 1], {...clamp, easing: Easing.inOut(Easing.sin)});
  const q = (s: number) => [(1 - s) ** 2 * ax + 2 * (1 - s) * s * mx + s ** 2 * bx, (1 - s) ** 2 * ay + 2 * (1 - s) * s * my + s ** 2 * by];
  const pts = new Array(81).fill(0).map((_, i) => q((i / 80) * t)).map(([x, y]) => `${x},${y}`).join(' ');
  const [hx, hy] = q(t);
  const lab = (x: number, y: number, text?: string, d = 20) => text ? <Rise delay={d} style={{position: 'absolute', left: x - 200,
    width: 400, top: y + 26, textAlign: 'center', color: 'white', fontFamily: SANS, fontSize: 32, textShadow: shadow}}>{text}</Rise> : null;
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={0.7} push={0.03} />
      <Vignette strength={0.7} />
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <polyline points={pts} fill="none" stroke={c.hi} strokeWidth={4} strokeDasharray="14 10" style={{filter: `drop-shadow(0 0 8px ${c.hi})`}} />
        <circle cx={ax} cy={ay} r={12} fill={c.a} />
        {t > 0.98 ? <circle cx={bx} cy={by} r={14} fill={c.b} style={{filter: `drop-shadow(0 0 14px ${c.b})`}} /> : null}
        <circle cx={hx} cy={hy} r={9} fill="white" />
      </svg>
      {lab(ax, ay, p.bas_etiket, 20)}{lab(bx, by, p.son_etiket, 150)}
      {p.mesafe ? <Rise delay={100} style={{position: 'absolute', left: mx - 250, width: 500, top: my - 90, textAlign: 'center',
        color: c.hi, fontFamily: SERIF, fontSize: 54, fontWeight: 700, textShadow: shadow}}>{p.mesafe}</Rise> : null}
      <Title text={p.baslik} sub={p.ust} />
      <Note text={p.not} delay={160} />
    </AbsoluteFill>
  );
};
