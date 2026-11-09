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

// The faceless figure (rounded body, no face, soft rim light). age 0-18 sets the height and proportions (a small
// child has a big head); thin = the long slender build of someone grown up in low gravity.
// pose: dur (breathing), yuru (walking), zipla (slow low-gravity jump), bak (looks up and points), el (waves).
export const Figure: React.FC<{age?: number; pose?: string; color?: string; helmet?: boolean; thin?: boolean; x?: number; ground?: number; size?: number}> =
  ({age = 10, pose = 'dur', color = '#1c1a22', helmet = false, thin = false, x = 1400, ground = 960, size = 1}) => {
    const f = useCurrentFrame();
    const {fps} = useVideoConfig();
    const a = Math.max(0, Math.min(18, age));
    const height = (0.42 + 0.58 * Math.min(1, a / 16)) * 520 * size;
    const head = 0.24 - 0.09 * Math.min(1, a / 16);
    const w = thin ? 0.78 : 1;
    const t = f / fps;
    let swing = 0, lift = 0, armUp = 0, headTilt = 0;
    const sway = Math.sin(t * 1.3) * 1.2;
    if (pose === 'yuru') swing = Math.sin(t * 3.2) * 18;
    if (pose === 'zipla') lift = Math.max(0, Math.sin(t * 0.9)) * 140 * size;
    if (pose === 'bak') { headTilt = -14; armUp = interpolate(t, [0.6, 2.0], [0, 1], clamp); }
    if (pose === 'el') armUp = 0.5 + 0.5 * Math.sin(t * 4);
    const walkX = pose === 'yuru' ? t * 28 : 0;
    const H = 100, hr = head * H * 0.5;
    const bodyTop = head * H, legTop = bodyTop + 0.38 * H;
    const gid = `fg${color.replace('#', '')}`;
    const fill = `url(#${gid})`;
    const limb = (cx: number, cy: number, len: number, rot: number, wdt: number) => (
      <g transform={`rotate(${rot} ${cx} ${cy})`}><rect x={cx - wdt / 2} y={cy} width={wdt} height={len} rx={wdt / 2} fill={fill} /></g>
    );
    return (
      <div style={{position: 'absolute', left: x + walkX - (height * 0.5) / 2, top: ground - height - lift, width: height * 0.5, height,
        filter: 'drop-shadow(0 0 18px rgba(255,190,120,0.35))', transform: `rotate(${sway * 0.3}deg)`}}>
        <svg viewBox={`-25 0 50 ${H}`} width="100%" height="100%" style={{overflow: 'visible'}}>
          <defs>
            <linearGradient id={gid} x1="0" x2="1" y1="0" y2="0">
              <stop offset="0" stopColor="#ffcf9a" stopOpacity="0.55" />
              <stop offset="0.18" stopColor={color} />
              <stop offset="1" stopColor={color} />
            </linearGradient>
          </defs>
          {limb(-5 * w, legTop, 0.6 * H, swing, 6.2 * w)}
          {limb(5 * w, legTop, 0.6 * H, -swing, 6.2 * w)}
          <rect x={-9 * w} y={bodyTop + 1} width={18 * w} height={0.4 * H} rx={8 * w} fill={fill} />
          {limb(-11 * w, bodyTop + 3, 0.34 * H, -swing * 0.8 + 6 + armUp * 150, 5 * w)}
          {limb(11 * w, bodyTop + 3, 0.34 * H, swing * 0.8 - 6 - armUp * 20, 5 * w)}
          <g transform={`rotate(${headTilt} 0 ${bodyTop})`}>
            <circle cx={0} cy={hr} r={hr} fill={fill} />
            {helmet ? <>
              <circle cx={0} cy={hr} r={hr * 1.45} fill="rgba(180,220,255,0.10)" stroke="rgba(220,240,255,0.65)" strokeWidth={0.9} />
              <path d={`M ${-hr * 0.9} ${hr * 0.2} A ${hr * 1.2} ${hr * 1.2} 0 0 1 ${hr * 0.2} ${-hr * 0.35}`} stroke="rgba(255,255,255,0.7)"
                strokeWidth={0.8} fill="none" />
            </> : null}
          </g>
        </svg>
      </div>
    );
  };
