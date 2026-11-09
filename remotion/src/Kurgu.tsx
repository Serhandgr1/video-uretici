// Editing pieces used on every video (not only where the script asks for a graphic):
//  - Cekim: one still picture as a calm camera shot. With a depth layer (fg = the near part of the picture cut out
//    with soft edges, bg = the picture with that part filled in) the near part moves more than the far part: 2.5D.
//  - Atmosfer: drifting dust + a soft vignette on a transparent background, a seamless loop laid over the whole video.
//  - Isik: a soft warm light leak (transparent) laid over a cut between two facts.
import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, random, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp} from './ortak';

export type CekimProps = {seconds: number; bg: string; fg?: string; hareket?: string; odak?: boolean; guc?: number};

// how far each layer travels: [scale from, scale to, x from, x to, y from, y to] (x/y in px of a 1920 frame)
const MOVES: Record<string, {bg: number[]; fg: number[]}> = {
  ic:     {bg: [1.03, 1.09, 0, 0, 0, 0],       fg: [1.03, 1.14, 0, 0, 0, 0]},
  dis:    {bg: [1.09, 1.03, 0, 0, 0, 0],       fg: [1.14, 1.03, 0, 0, 0, 0]},
  sol:    {bg: [1.08, 1.08, 26, -26, 0, 0],    fg: [1.10, 1.10, 70, -70, 0, 0]},
  sag:    {bg: [1.08, 1.08, -26, 26, 0, 0],    fg: [1.10, 1.10, -70, 70, 0, 0]},
  yukari: {bg: [1.08, 1.08, 0, 0, 18, -18],    fg: [1.10, 1.10, 0, 0, 46, -46]},
};

const layer = (m: number[], p: number, k: number): React.CSSProperties => {
  const s = m[0] + (m[1] - m[0]) * p;
  const x = (m[2] + (m[3] - m[2]) * p) * k, y = (m[4] + (m[5] - m[4]) * p) * k;
  return {position: 'absolute', width: '100%', height: '100%', objectFit: 'cover',
    transform: `translate(${x}px, ${y}px) scale(${1 + (s - 1) * k})`};
};

export const Cekim: React.FC<CekimProps> = ({bg, fg, hareket = 'ic', odak = false, guc = 1}) => {
  const f = useCurrentFrame();
  const {durationInFrames, fps} = useVideoConfig();
  const p = interpolate(f, [0, durationInFrames], [0, 1], {...clamp, easing: Easing.inOut(Easing.sin)});
  const m = MOVES[hareket] || MOVES.ic;
  // focus pull at the start of a fact: soft -> sharp in the first second
  const blur = odak ? interpolate(f, [0, fps * 1.1], [7, 0], {...clamp, easing: Easing.out(Easing.quad)}) : 0;
  return (
    <AbsoluteFill style={{backgroundColor: 'black', overflow: 'hidden', filter: blur > 0.05 ? `blur(${blur}px)` : undefined}}>
      <Img src={staticFile(bg)} style={layer(m.bg, p, guc)} />
      {fg ? <Img src={staticFile(fg)} style={layer(m.fg, p, guc)} /> : null}
    </AbsoluteFill>
  );
};

// seamless loop: every particle only wanders around its own place with periodic motion, so frame 0 == last frame
export type AtmosferProps = {seconds: number; n?: number; vinyet?: number; renk?: string};
export const Atmosfer: React.FC<AtmosferProps> = ({n = 70, vinyet = 0.32, renk = '255,226,190'}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const T = (2 * Math.PI * f) / durationInFrames;
  return (
    <AbsoluteFill>
      {new Array(n).fill(0).map((_, i) => {
        const k1 = 1 + Math.floor(random(`a${i}`) * 2), k2 = 1 + Math.floor(random(`b${i}`) * 3);
        const x = random(`x${i}`) * 1920 + Math.sin(T * k1 + random(`p${i}`) * 6.28) * (30 + random(`ax${i}`) * 60);
        const y = random(`y${i}`) * 1080 + Math.cos(T * k2 + random(`q${i}`) * 6.28) * (20 + random(`ay${i}`) * 45);
        const r = 1.2 + random(`r${i}`) * 2.6;
        const o = 0.18 + 0.32 * (0.5 + 0.5 * Math.sin(T * (1 + (i % 3)) + i));
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: r, height: r, borderRadius: r,
          background: `rgba(${renk},${o})`, filter: 'blur(0.7px)'}} />;
      })}
      <AbsoluteFill style={{background: `radial-gradient(ellipse at center, rgba(0,0,0,0) 55%, rgba(0,0,0,${vinyet}) 100%)`}} />
    </AbsoluteFill>
  );
};

// a warm glow drifting across the frame and fading - laid over a cut, it hides the cut like light on film
export type IsikProps = {seconds: number; yon?: number; renk?: string; guc?: number};
export const Isik: React.FC<IsikProps> = ({yon = 1, renk = '255,196,128', guc = 0.38}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const p = f / durationInFrames;
  const o = interpolate(p, [0, 0.45, 1], [0, guc, 0], {...clamp, easing: Easing.inOut(Easing.sin)});
  const cx = yon > 0 ? interpolate(p, [0, 1], [-10, 110]) : interpolate(p, [0, 1], [110, -10]);
  return (
    <AbsoluteFill style={{opacity: o, mixBlendMode: 'screen',
      background: `radial-gradient(ellipse 55% 80% at ${cx}% 40%, rgba(${renk},0.95) 0%, rgba(${renk},0.35) 35%, rgba(${renk},0) 70%)`}} />
  );
};
