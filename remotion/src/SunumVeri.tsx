// Data-driven presentation video: the same look as the Claude Code guide (Sunum.tsx), but the scenes come from a
// plan (JSON) instead of code. Composition id 'sunumveri', props {plan}. Made by uretici/sunum.py (sunum_yap.bat)
// or by Claude with the /sunum skill (.claude/skills/sunum/SKILL.md). Scene types and fields: see SAHNE below and
// sunum/ORNEK_PLAN.json.
import React from 'react';
import {AbsoluteFill, CalculateMetadataFunction, Sequence, useCurrentFrame} from 'remotion';
import {GOLD, SANS, SERIF} from './ortak';
import {Arrow, Back, BLUE, Bullets, Card, Code, CORAL, DIM, Foot, Grid, Head, In, INK, Node, Scene, Table, TEAL} from './Sunum';

const FPS = 30;
const COLS = [CORAL, BLUE, TEAL, GOLD];

export type Kart = {baslik: string; metin?: string; kod?: string};
export type Sahne = {
  tur: 'kapak' | 'bolum' | 'maddeler' | 'kartlar' | 'tablo' | 'kod' | 'akis' | 'dongu' | 'katmanlar' | 'kapanis';
  ust?: string; baslik?: string; alt?: string; not?: string; sure?: number;
  maddeler?: string[]; numarali?: boolean;                       // maddeler: 'Kalın kısım::açıklama' ya da düz metin
  kartlar?: Kart[]; sutun?: number;                              // kartlar
  basliklar?: string[]; satirlar?: string[][]; genislik?: string; kod_sutun?: number;   // tablo
  kod?: string; dosya?: string; yan?: Kart[];                    // kod
  dugumler?: Kart[];                                             // akis (2-5 kutu, soldan sağa)
  adimlar?: string[]; orta?: string;                             // dongu
  katmanlar?: Kart[];                                            // katmanlar
  no?: string; kaynak?: string;                                  // bolum / kapanis
};
export type Plan = {baslik?: string; sahneler: Sahne[]};

// how long a scene stays: long enough to read it (about 2.6 words a second), 8-45 s, or its own 'sure'
const words = (v: unknown): number => typeof v === 'string' ? v.split(/\s+/).filter(Boolean).length
  : Array.isArray(v) ? v.reduce((n, x) => n + words(x), 0) : v && typeof v === 'object' ? words(Object.values(v)) : 0;
export const sahneSure = (s: Sahne) => s.sure ? s.sure : s.tur === 'kapak' ? 9 : s.tur === 'bolum' ? 6
  : Math.max(8, Math.min(45, Math.round(7 + words({...s, tur: ''}) / 2.6)));

const Kapak: React.FC<{s: Sahne}> = ({s}) => (
  <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column', padding: '0 140px'}}>
    <div style={{position: 'absolute', width: 900, height: 900, borderRadius: 450, background: `radial-gradient(circle, ${CORAL}33, transparent 65%)`}} />
    {s.ust ? <In d={6}><div style={{color: CORAL, fontFamily: SANS, fontSize: 30, letterSpacing: 10, fontWeight: 600}}>{s.ust}</div></In> : null}
    <In d={14}><div style={{color: 'white', fontFamily: SERIF, fontSize: 88, fontWeight: 700, textAlign: 'center', lineHeight: 1.1, marginTop: 20,
      whiteSpace: 'pre-line'}}>{s.baslik}</div></In>
    {s.alt ? <In d={34}><div style={{color: GOLD, fontFamily: SERIF, fontSize: 42, fontStyle: 'italic', marginTop: 34, textAlign: 'center'}}>{s.alt}</div></In> : null}
    {s.not ? <In d={50}><div style={{color: DIM, fontFamily: SANS, fontSize: 26, marginTop: 36}}>{s.not}</div></In> : null}
  </AbsoluteFill>
);

const Bolum: React.FC<{s: Sahne}> = ({s}) => (
  <AbsoluteFill style={{justifyContent: 'center', padding: '0 160px'}}>
    {s.no ? <In d={4}><div style={{color: CORAL, fontFamily: SERIF, fontSize: 150, fontWeight: 700, opacity: 0.9}}>{s.no}</div></In> : null}
    <In d={12}><div style={{color: 'white', fontFamily: SERIF, fontSize: 80, fontWeight: 700, lineHeight: 1.1}}>{s.baslik}</div></In>
    <In d={20}><div style={{width: 160, height: 5, background: GOLD, borderRadius: 3, marginTop: 26}} /></In>
    {s.alt ? <In d={30}><div style={{color: INK, fontFamily: SANS, fontSize: 34, marginTop: 28, maxWidth: 1400, lineHeight: 1.45}}>{s.alt}</div></In> : null}
  </AbsoluteFill>
);

const Maddeler: React.FC<{s: Sahne}> = ({s}) => {
  const n = (s.maddeler || []).length;
  const size = n <= 4 ? 38 : n <= 6 ? 34 : n <= 8 ? 30 : 27;
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    <Bullets num={!!s.numarali} top={290} size={size} gap={n <= 5 ? 30 : 18} step={n <= 6 ? 24 : 16} items={s.maddeler || []} />
    {s.not ? <Foot d={24 + n * 20} text={s.not} /> : null}
  </>);
};

const Kartlar: React.FC<{s: Sahne}> = ({s}) => {
  const k = s.kartlar || [];
  const cols = s.sutun || (k.length <= 2 ? 2 : k.length === 3 ? 3 : k.length === 4 ? 2 : 4);
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    <Grid cols={cols} top={290} gap={cols >= 4 ? 22 : 30}>
      {k.map((c, i) => <Card key={i} d={24 + i * 14} color={COLS[i % 4]} title={c.baslik} body={c.metin || ''} code={c.kod} />)}
    </Grid>
    {s.not ? <Foot d={40 + k.length * 14} text={s.not} /> : null}
  </>);
};

const Tablo: React.FC<{s: Sahne}> = ({s}) => {
  const rows = s.satirlar || [];
  const longest = Math.max(0, ...rows.map((r) => r.join(' ').length));
  const size = longest > 160 ? 24 : longest > 110 ? 27 : rows.length <= 5 ? 33 : rows.length <= 7 ? 29 : 25;
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    <Table top={280} size={size} widths={s.genislik} mono={s.kod_sutun ?? -1} head={s.basliklar || []} rows={rows} />
    {s.not ? <Foot d={40 + rows.length * 14} text={s.not} /> : null}
  </>);
};

const Kod: React.FC<{s: Sahne}> = ({s}) => {
  const yan = s.yan || [];
  const len = (s.kod || '').length;
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    <Code title={s.dosya} top={270} width={yan.length ? 920 : 1680} size={(s.kod || '').split('\n').length > 12 ? 21 : len > 500 ? 23 : 27} speed={Math.max(1.4, len / 150)} text={s.kod || ''} />
    {yan.length ? <div style={{position: 'absolute', left: 1100, right: 120, top: 290, display: 'flex', flexDirection: 'column', gap: 24}}>
      {yan.map((c, i) => <Card key={i} d={120 + i * 30} color={COLS[(i + 3) % 4]} title={c.baslik} body={c.metin || ''} />)}
    </div> : null}
    {s.not ? <Foot d={150} text={s.not} /> : null}
  </>);
};

const Akis: React.FC<{s: Sahne}> = ({s}) => {
  const d = (s.dugumler || []).slice(0, 5);
  const n = Math.max(1, d.length);
  const w = n <= 3 ? 380 : n === 4 ? 320 : 280;
  const xs = d.map((_, i) => 120 + w / 2 + (i * (1680 - w)) / Math.max(1, n - 1));
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    {d.map((c, i) => <Node key={`n${i}`} x={n === 1 ? 960 : xs[i]} y={560} w={w} label={c.baslik} sub={c.metin} color={COLS[i % 4]} d={20 + i * 28} />)}
    {d.slice(1).map((_, i) => <Arrow key={`a${i}`} x1={xs[i] + w / 2 + 10} y1={560} x2={xs[i + 1] - w / 2 - 10} y2={560} d={34 + i * 28} />)}
    {s.not ? <Foot d={40 + n * 28} text={s.not} /> : null}
  </>);
};

const Dongu: React.FC<{s: Sahne}> = ({s}) => {
  const f = useCurrentFrame();
  const steps = (s.adimlar || []).slice(0, 7);
  const cx = 960, cy = 590, R = 300;
  const active = Math.floor(Math.max(0, f - 40) / 36) % Math.max(1, steps.length);
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    <svg width={1920} height={1080} style={{position: 'absolute'}}>
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={3} strokeDasharray="10 12"
        transform={`rotate(${f * 0.3} ${cx} ${cy})`} />
    </svg>
    {steps.map((t, i) => {
      const a = -Math.PI / 2 + (i * 2 * Math.PI) / steps.length;
      const on = i === active && f > 40;
      return <In key={i} d={20 + i * 10} style={{position: 'absolute', left: cx + R * Math.cos(a) - 140, top: cy + R * Math.sin(a) - 55, width: 280,
        height: 110, borderRadius: 55, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center',
        background: on ? CORAL : 'rgba(255,255,255,0.06)', border: `2px solid ${on ? CORAL : 'rgba(255,255,255,0.18)'}`,
        boxShadow: on ? `0 0 40px ${CORAL}` : 'none', color: 'white', fontFamily: SERIF, fontSize: t.length > 12 ? 28 : 36, fontWeight: 700}}>{t}</In>;
    })}
    {s.orta ? <In d={70} style={{position: 'absolute', left: cx - 260, width: 520, top: cy - 40, textAlign: 'center', color: DIM, fontFamily: SANS,
      fontSize: 26, lineHeight: 1.4}}>{s.orta}</In> : null}
  </>);
};

const Katmanlar: React.FC<{s: Sahne}> = ({s}) => {
  const k = (s.katmanlar || []).slice(0, 4);
  const h = k.length <= 3 ? 190 : 150;
  return (<>
    <Head kicker={s.ust} title={s.baslik || ''} />
    {k.map((c, i) => (
      <In key={i} d={30 + i * 30} x={-40} style={{position: 'absolute', left: 120 + i * 70, right: 120 + (k.length - 1 - i) * 70, top: 290 + i * h,
        padding: '24px 34px', borderRadius: 18, background: `${COLS[(i + 3) % 4]}14`, border: `2px solid ${COLS[(i + 3) % 4]}`}}>
        <div style={{color: 'white', fontFamily: SERIF, fontSize: 36, fontWeight: 700}}>{c.baslik}</div>
        {c.metin ? <div style={{color: INK, fontFamily: SANS, fontSize: 27, marginTop: 10, lineHeight: 1.4}}>{c.metin}</div> : null}
      </In>
    ))}
    {s.not ? <Foot d={60 + k.length * 30} text={s.not} /> : null}
  </>);
};

const Kapanis: React.FC<{s: Sahne}> = ({s}) => (
  <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', flexDirection: 'column', padding: '0 160px'}}>
    <In d={8}><div style={{color: 'white', fontFamily: SERIF, fontSize: 76, fontWeight: 700, textAlign: 'center', lineHeight: 1.15,
      whiteSpace: 'pre-line'}}>{s.baslik}</div></In>
    {s.alt ? <In d={40}><div style={{color: GOLD, fontFamily: SANS, fontSize: 34, marginTop: 40, textAlign: 'center', maxWidth: 1400,
      lineHeight: 1.45}}>{s.alt}</div></In> : null}
    {s.kaynak ? <In d={80}><div style={{color: DIM, fontFamily: SANS, fontSize: 22, marginTop: 60, textAlign: 'center', maxWidth: 1500,
      lineHeight: 1.6}}>{s.kaynak}</div></In> : null}
  </AbsoluteFill>
);

const SAHNE: Record<string, React.FC<{s: Sahne}>> = {kapak: Kapak, bolum: Bolum, maddeler: Maddeler, kartlar: Kartlar, tablo: Tablo,
  kod: Kod, akis: Akis, dongu: Dongu, katmanlar: Katmanlar, kapanis: Kapanis};

export const sunumMeta: CalculateMetadataFunction<{plan: Plan}> = ({props}) => ({
  durationInFrames: Math.max(30, (props.plan?.sahneler || []).reduce((n, s) => n + Math.round(sahneSure(s) * FPS), 0)),
});

export const SunumVeri: React.FC<{plan: Plan}> = ({plan}) => {
  const sahneler = plan?.sahneler || [];
  let at = 0;
  const starts = sahneler.map((s) => { const a = at; at += Math.round(sahneSure(s) * FPS); return a; });
  return (
    <AbsoluteFill style={{backgroundColor: '#06070b'}}>
      <Back />
      {sahneler.map((s, i) => {
        const len = Math.round(sahneSure(s) * FPS);
        const El = SAHNE[s.tur] || Maddeler;
        return <Sequence key={i} from={starts[i]} durationInFrames={len}><Scene len={len}><El s={s} /></Scene></Sequence>;
      })}
      <No starts={starts} total={sahneler.length} />
    </AbsoluteFill>
  );
};

const No: React.FC<{starts: number[]; total: number}> = ({starts, total}) => {
  const f = useCurrentFrame();
  const k = starts.filter((a) => f >= a).length;
  return <div style={{position: 'absolute', right: 60, bottom: 40, color: DIM, fontFamily: SANS, fontSize: 20, letterSpacing: 2}}>{k} / {total}</div>;
};
