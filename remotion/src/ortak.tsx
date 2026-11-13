// Shared pieces of every Derin Zaman scene: the background (a picture or clip you chose), drifting dust,
// the vignette, the faceless figure, the fonts and the fade in/out.
import React from 'react';
import {AbsoluteFill, Img, Loop, OffthreadVideo, interpolate, random, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

export const GOLD = '#e8c47c';
export const SERIF = 'Georgia, serif';
export const SANS = '"Segoe UI", sans-serif';
export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

export type Base = {seconds: number; bg?: string; bgVideo?: boolean; bgSeconds?: number};

// the whole scene fades in and out (the montage also cross-fades; this keeps the text from popping)
export const useFade = (inn = 18, out = 18) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  return interpolate(f, [0, inn, durationInFrames - out, durationInFrames], [0, 1, 1, 0], clamp);
};

// the chosen picture/clip: a slow push of at most 5 % (more makes an AI picture soft), optionally blurred/dimmed
export const Bg: React.FC<{src?: string; video?: boolean; videoSeconds?: number; blur?: number; dim?: number; push?: number}> =
  ({src, video, videoSeconds, blur = 0, dim = 1, push = 0.05}) => {
    const f = useCurrentFrame();
    const {durationInFrames, fps} = useVideoConfig();
    const scale = interpolate(f, [0, durationInFrames], [1.0, 1.0 + push]);
    const style: React.CSSProperties = {width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${scale})`,
      filter: `blur(${blur}px) brightness(${dim})`};
    if (!src) {
      return <AbsoluteFill style={{background: 'radial-gradient(circle at 60% 40%, #1a1d2e, #05060b 70%)'}} />;
    }
    if (video) {
      const len = Math.max(1, Math.round((videoSeconds || 10) * fps));
      return <AbsoluteFill><Loop durationInFrames={len}><OffthreadVideo src={staticFile(src)} muted style={style} /></Loop></AbsoluteFill>;
    }
    return <AbsoluteFill><Img src={staticFile(src)} style={style} /></AbsoluteFill>;
  };

export const Dust: React.FC<{n?: number; color?: string}> = ({n = 60, color = 'rgba(255,214,170,0.55)'}) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill>
      {new Array(n).fill(0).map((_, i) => {
        const x = (random(`x${i}`) * 2100 + f * (0.3 + random(`s${i}`) * 0.9)) % 2100 - 90;
        const y = random(`y${i}`) * 1080 + Math.sin((f + i * 30) / 45) * 12;
        const r = 1 + random(`r${i}`) * 3;
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: r, height: r, borderRadius: r,
          background: color, filter: 'blur(0.6px)'}} />;
      })}
    </AbsoluteFill>
  );
};

export const Vignette: React.FC<{strength?: number}> = ({strength = 0.75}) => (
  <AbsoluteFill style={{background: `radial-gradient(ellipse at center, rgba(0,0,0,0) 45%, rgba(0,0,0,${strength}) 100%)`}} />
);

// a line that fades and rises in after `delay` frames
export const Rise: React.FC<{delay?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({delay = 0, children, style}) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [delay, delay + 22], [0, 1], clamp);
  const y = interpolate(f, [delay, delay + 22], [18, 0], clamp);
  return <div style={{opacity: o, transform: `translateY(${y}px)`, ...style}}>{children}</div>;
};

export const Title: React.FC<{text?: string; sub?: string; delay?: number}> = ({text, sub, delay = 10}) => (
  <div style={{position: 'absolute', left: 110, top: 80, width: 1300}}>
    {sub ? <Rise delay={delay}><div style={{color: GOLD, fontFamily: SANS, fontSize: 32, letterSpacing: 6,
      textShadow: '0 2px 12px rgba(0,0,0,0.9)'}}>{sub}</div></Rise> : null}
    {text ? <Rise delay={delay + 8}><div style={{color: 'white', fontFamily: SERIF, fontSize: 70, fontWeight: 700,
      textShadow: '0 4px 24px rgba(0,0,0,0.85)', marginTop: 8}}>{text}</div></Rise> : null}
  </div>
);

// '#e07a3c' -> the same colour mixed with k of white (a soft top light that keeps the colour)
const lighten = (hex: string, k: number) => {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return hex;
  const n = parseInt(m[1], 16);
  const c = [n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(v + (255 - v) * k));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
};

// The faceless figure, in the style of the first Mars test (9 Nov, the user liked it): a chunky rounded body, a big
// round head, separate arms and legs, ONE clear colour (Mars child orange, Earth people blue), a soft ground shadow.
// age 0-18 sets height and proportions (a small child has a bigger head); thin = the long slender build of someone
// grown up in low gravity. pose: dur (breathing), yuru (walking), zipla (slow low-gravity jump), bak (looks up and
// points), el (waves). (The dark 'cinematic' silhouette of 9 Nov looked like a sign on a busy picture - replaced.)
export const Figure: React.FC<{age?: number; pose?: string; color?: string; helmet?: boolean; thin?: boolean; x?: number; ground?: number; size?: number}> =
  ({age = 10, pose = 'dur', color = '#e07a3c', helmet = false, thin = false, x = 1400, ground = 960, size = 1}) => {
    const f = useCurrentFrame();
    const {fps} = useVideoConfig();
    const a = Math.max(0, Math.min(18, age));
    const grown = Math.min(1, a / 16);
    const height = (0.42 + 0.58 * grown) * 470 * size;          // px on screen
    const t = f / fps;
    const hr = 40 * (1.3 - 0.3 * grown);                           // drawing box 160 x 430; bigger head for a small child
    const w = thin ? 0.8 : 1;
    let swing = 0, lift = 0, armR = 0, headTilt = 0;
    const breathe = Math.sin(t * 1.6) * 0.012;
    if (pose === 'yuru') swing = Math.sin(t * 3.0) * 10;
    if (pose === 'zipla') lift = Math.max(0, Math.sin(t * 0.9)) * 120 * size;
    if (pose === 'bak') { headTilt = -12; armR = -interpolate(t, [0.6, 2.0], [0, 135], clamp); }
    if (pose === 'el') armR = -(110 + 25 * Math.sin(t * 4));
    const walkX = pose === 'yuru' ? t * 26 : 0;
    const scale = height / 430;
    // chunky and friendly: a wide rounded body, thick limbs, the arms grow out of the shoulders, the legs touch
    const bodyTop = 2 * hr + 4, bodyH = 165 * (thin ? 1.08 : 1), legTop = bodyTop + bodyH - 22, legH = 430 - legTop;
    const bw = 76 * w, aw = 26 * w, lw = 30 * w, armLen = 140 * (thin ? 1.08 : 1);
    const gid = `fg${color.replace('#', '')}`;
    const fill = `url(#${gid})`;
    const limb = (cx: number, top: number, len: number, wd: number, rot: number) => (
      <g transform={`rotate(${rot} ${cx} ${top + wd / 2})`}>
        <rect x={cx - wd / 2} y={top} width={wd} height={len} rx={wd / 2} fill={fill} />
      </g>
    );
    const shadowW = 120 * scale * w * (1 - Math.min(0.5, lift / 400));
    return (
      <>
        <div style={{position: 'absolute', left: x + walkX - shadowW / 2, top: ground - 10 * scale, width: shadowW, height: 22 * scale,
          borderRadius: '50%', background: 'radial-gradient(ellipse, rgba(0,0,0,0.55), rgba(0,0,0,0) 70%)'}} />
        <div style={{position: 'absolute', left: x + walkX - 80 * scale, top: ground - height - lift, width: 160 * scale, height,
          transform: `scaleY(${1 + breathe})`, transformOrigin: 'bottom center',
          filter: `drop-shadow(0 0 14px ${color}66) drop-shadow(0 6px 10px rgba(0,0,0,0.5))`}}>
          <svg viewBox="0 0 160 430" width="100%" height="100%" style={{overflow: 'visible'}}>
            <defs>
              {/* one light from above over the whole figure (per-part gradients drew a pale band at the hips) */}
              <linearGradient id={gid} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="430">
                <stop offset="0" stopColor={lighten(color, 0.3)} />
                <stop offset="0.3" stopColor={color} />
                <stop offset="1" stopColor={color} />
              </linearGradient>
            </defs>
            {limb(80 - lw / 2, legTop, legH, lw, swing)}
            {limb(80 + lw / 2, legTop, legH, lw, -swing)}
            {limb(80 - bw / 2 + aw / 2 - 2, bodyTop + 10, armLen, aw, -swing * 0.8 + 6)}
            <rect x={80 - bw / 2} y={bodyTop} width={bw} height={bodyH} rx={bw / 2.4} fill={fill} />
            {limb(80 + bw / 2 - aw / 2 + 2, bodyTop + 10, armLen, aw, swing * 0.8 - 6 + armR)}
            <g transform={`rotate(${headTilt} 80 ${bodyTop})`}>
              <circle cx={80} cy={hr + 2} r={hr} fill={fill} />
              {helmet ? <>
                <circle cx={80} cy={hr + 2} r={hr * 1.38} fill="rgba(180,220,255,0.14)" stroke="rgba(230,245,255,0.8)" strokeWidth={3} />
                <path d={`M ${80 - hr * 0.95} ${hr * 0.9} A ${hr * 1.15} ${hr * 1.15} 0 0 1 ${80 + hr * 0.1} ${hr * -0.25}`}
                  stroke="rgba(255,255,255,0.75)" strokeWidth={3} fill="none" />
              </> : null}
            </g>
          </svg>
        </div>
      </>
    );
  };
