// The scene types a script can ask for with [remotion: <type> key=value ...]. Every scene is drawn over the
// picture/clip chosen for that paragraph on the approval page (bg), so Remotion adds motion and graphics on top of
// our own footage. Text values come from the script; numbers are only animated, never invented here.
import React from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Base, Bg, Dust, Figure, GOLD, Rise, SANS, SERIF, Title, Vignette, clamp, useFade} from './ortak';

const num = (v: unknown, d = 0) => (v === undefined || v === '' || isNaN(Number(v)) ? d : Number(v));

// --- dalga: slow rings spreading from a point of the picture (vibrations, sound, signals) ---
export type DalgaProps = Base & {baslik?: string; ust?: string; not?: string; x?: number; y?: number};
export const Dalga: React.FC<DalgaProps> = (p) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const cx = num(p.x, 0.5) * 1920, cy = num(p.y, 0.5) * 1080;
  const period = 4.5 * fps;
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} />
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        {[0, 1, 2, 3, 4].map((k) => {
          const ph = ((f + (k * period) / 5) % period) / period;
          return <circle key={k} cx={cx} cy={cy} r={60 + ph * 900} fill="none" stroke="rgba(255,226,170,1)"
            strokeWidth={3 - ph * 2} opacity={(1 - ph) * 0.45} />;
        })}
      </svg>
      <Dust n={40} />
      <Vignette />
      <Title text={p.baslik} sub={p.ust} />
      {p.not ? <Rise delay={50} style={{position: 'absolute', left: 110, bottom: 90, color: GOLD, fontFamily: SANS, fontSize: 34,
        textShadow: '0 2px 14px rgba(0,0,0,0.9)'}}>{p.not}</Rise> : null}
    </AbsoluteFill>
  );
};

// --- karsilastirma: two bars that grow (gravity, temperature, size ...) ---
export type KarsilastirmaProps = Base & {baslik?: string; ust?: string; a?: string; a_deger?: number; a_metin?: string;
  b?: string; b_deger?: number; b_metin?: string; not?: string; log?: boolean; figur?: boolean};
const Bar: React.FC<{label?: string; frac: number; text?: string; color: string; delay: number}> = ({label, frac, text, color, delay}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const g = spring({frame: f - delay, fps, config: {damping: 200}, durationInFrames: 50});
  return (
    <div style={{marginBottom: 40}}>
      <div style={{color: '#e6e6e6', fontFamily: SANS, fontSize: 32, marginBottom: 12, textShadow: '0 2px 10px #000'}}>{label}</div>
      <div style={{display: 'flex', alignItems: 'center', gap: 24}}>
        <div style={{width: Math.max(14, 700 * frac * g), height: 36, borderRadius: 18, background: color,
          boxShadow: `0 0 24px ${color}`}} />
        <div style={{color: 'white', fontFamily: SERIF, fontSize: 46, fontWeight: 700, opacity: g, textShadow: '0 2px 12px #000'}}>{text}</div>
      </div>
    </div>
  );
};
export const Karsilastirma: React.FC<KarsilastirmaProps> = (p) => {
  const f = useCurrentFrame();
  const A = num(p.a_deger, 1), B = num(p.b_deger, 1);
  const tr = (v: number) => (p.log ? Math.log10(Math.max(1, v)) : v);
  const max = Math.max(tr(A), tr(B), 1e-9);
  const grow = interpolate(f, [70, 200], [0.55, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={0.8} push={0.03} />
      <AbsoluteFill style={{background: 'linear-gradient(90deg, rgba(0,0,0,0.82) 0%, rgba(0,0,0,0.55) 45%, rgba(0,0,0,0) 75%)'}} />
      <Dust n={35} />
      <Title text={p.baslik} sub={p.ust} />
      <div style={{position: 'absolute', top: 330, left: 110}}>
        <Bar label={p.a} frac={tr(A) / max} text={p.a_metin} color="#6aa0ff" delay={25} />
        <Bar label={p.b} frac={tr(B) / max} text={p.b_metin} color="#e9894a" delay={55} />
        {p.not ? <Rise delay={110} style={{color: GOLD, fontFamily: SANS, fontSize: 34, marginTop: 24, width: 900, lineHeight: 1.45,
          textShadow: '0 2px 12px #000'}}>{p.not}</Rise> : null}
      </div>
      {p.figur ? <>
        <Figure age={16 * grow} color="#6aa0ff" x={1370} ground={960} size={0.95} />
        <Figure age={17 * grow} color="#e07a3c" thin x={1640} ground={960} size={1.05} />
      </> : null}
    </AbsoluteFill>
  );
};

// --- sayac: a big number counting up (speed, distance, years) ---
export type SayacProps = Base & {baslik?: string; ust?: string; deger?: number; birim?: string; not?: string; ondalik?: number; on?: string};
export const Sayac: React.FC<SayacProps> = (p) => {
  const f = useCurrentFrame();
  const end = num(p.deger, 0);
  const v = interpolate(f, [20, 110], [0, end], {...clamp, easing: Easing.out(Easing.cubic)});
  const d = num(p.ondalik, 0);
  const shown = v.toLocaleString('tr-TR', {minimumFractionDigits: d, maximumFractionDigits: d});
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={0.62} />
      <Dust n={40} />
      <Vignette strength={0.85} />
      <Title text={p.baslik} sub={p.ust} />
      <div style={{position: 'absolute', left: 110, top: 420}}>
        <div style={{color: GOLD, fontFamily: SERIF, fontSize: 150, fontWeight: 700, textShadow: '0 6px 30px rgba(0,0,0,0.9)'}}>
          {p.on ? <span style={{fontSize: 110, marginRight: 10}}>{p.on}</span> : null}{shown}<span style={{fontSize: 64, marginLeft: 24}}>{p.birim}</span></div>
        {p.not ? <Rise delay={100} style={{color: '#eee', fontFamily: SANS, fontSize: 36, marginTop: 10, width: 1100,
          textShadow: '0 2px 12px #000'}}>{p.not}</Rise> : null}
      </div>
    </AbsoluteFill>
  );
};

// --- karakter: the faceless figure in the chosen picture ---
// the figure stands out of a softly blurred, darkened picture (like the first Mars test); net=evet keeps it sharp.
// renk: turuncu (Mars, default), mavi (Earth), altin, beyaz, yesil or a #hex; etiket: a small line under the figure
export type KarakterProps = Base & {yas?: number; hareket?: string; kask?: boolean; ince?: boolean; konum?: string;
  baslik?: string; ust?: string; boyut?: number; renk?: string; net?: boolean; etiket?: string};
const COLORS: Record<string, string> = {turuncu: '#e07a3c', mavi: '#6aa0ff', altin: '#e8c47c', beyaz: '#e9e4dc', yesil: '#7fd1a7'};
export const Karakter: React.FC<KarakterProps> = (p) => {
  const x = p.konum === 'sol' ? 520 : p.konum === 'orta' ? 960 : 1400;
  const color = COLORS[String(p.renk || 'turuncu')] || String(p.renk);
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} blur={p.net ? 0 : 14} dim={p.net ? 0.85 : 0.45} push={0.03} />
      <Dust />
      <Vignette />
      <Figure age={num(p.yas, 8)} pose={p.hareket || 'dur'} helmet={!!p.kask} thin={!!p.ince} x={x} ground={930} size={num(p.boyut, 1)}
        color={color} />
      {p.etiket ? <Rise delay={30} style={{position: 'absolute', left: x - 250, width: 500, top: 960, textAlign: 'center', color: '#eee',
        fontFamily: SANS, fontSize: 32, textShadow: '0 2px 12px #000'}}>{p.etiket}</Rise> : null}
      <Title text={p.baslik} sub={p.ust} />
    </AbsoluteFill>
  );
};

// --- yorunge: two planets on their orbits and the distance between them ---
export type YorungeProps = Base & {baslik?: string; ust?: string; not?: string; ic?: string; dis?: string};
export const Yorunge: React.FC<YorungeProps> = (p) => {
  const f = useCurrentFrame();
  const cx = 1280, cy = 560, r1 = 230, r2 = 380;
  const e = {x: cx + r1 * Math.cos(f / 40), y: cy + r1 * Math.sin(f / 40)};
  const m = {x: cx + r2 * Math.cos(f / 75 + 1.2), y: cy + r2 * Math.sin(f / 75 + 1.2)};
  return (
    <AbsoluteFill style={{opacity: useFade(), backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} blur={10} dim={0.3} push={0.02} />
      <Dust n={25} />
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <circle cx={cx} cy={cy} r={r1} stroke="rgba(106,160,255,0.4)" strokeWidth={2} fill="none" />
        <circle cx={cx} cy={cy} r={r2} stroke="rgba(224,122,60,0.4)" strokeWidth={2} fill="none" />
        <circle cx={cx} cy={cy} r={46} fill="#ffcf6b" style={{filter: 'drop-shadow(0 0 40px #ffb347)'}} />
        <line x1={e.x} y1={e.y} x2={m.x} y2={m.y} stroke={GOLD} strokeWidth={2} strokeDasharray="10 10" />
        <circle cx={e.x} cy={e.y} r={18} fill="#4f8cff" />
        <circle cx={m.x} cy={m.y} r={14} fill="#e07a3c" />
      </svg>
      <Title text={p.baslik} sub={p.ust} />
      {p.not ? <Rise delay={60} style={{position: 'absolute', left: 110, top: 380, width: 640, color: '#ddd', fontFamily: SANS,
        fontSize: 34, lineHeight: 1.5, textShadow: '0 2px 12px #000'}}>{p.not}</Rise> : null}
    </AbsoluteFill>
  );
};

// --- baslik: a chapter card over the chosen picture ---
export type BaslikProps = Base & {baslik?: string; ust?: string};
export const Baslik: React.FC<BaslikProps> = (p) => (
  <AbsoluteFill style={{opacity: useFade(24, 24), backgroundColor: 'black'}}>
    <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={0.55} />
    <Dust />
    <Vignette strength={0.85} />
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column'}}>
      <Rise delay={10}><div style={{color: GOLD, fontFamily: SANS, fontSize: 36, letterSpacing: 10}}>{p.ust}</div></Rise>
      <Rise delay={22}><div style={{color: 'white', fontFamily: SERIF, fontSize: 110, fontWeight: 700, marginTop: 16,
        textShadow: '0 6px 30px rgba(0,0,0,0.9)'}}>{p.baslik}</div></Rise>
    </AbsoluteFill>
  </AbsoluteFill>
);
