import React from 'react';
import {AbsoluteFill, CalculateMetadataFunction, Composition, Sequence} from 'remotion';
import {Base, Bg, Dust, Vignette} from './ortak';
import {Baslik, Dalga, Karakter, Karsilastirma, Sayac, Yorunge} from './Sahneler';
import {Atmosfer, Cekim, Isik} from './Kurgu';
import {Boyut, Daktilo, Halka, Isaret, Noktalar, Rota, Sinyal, Zaman} from './Sablonlar';
import {SUNUM_FRAMES, Sunum} from './Sunum';
import {SunumVeri, sunumMeta} from './SunumVeri';

// every scene is exactly as long as the paragraph it covers (seconds comes from uretici/remotion_sahne.py)
const meta: CalculateMetadataFunction<Base> = ({props}) => ({durationInFrames: Math.max(30, Math.round((props.seconds || 8) * 30))});

// bas = seconds before the fact begins (a short section intro joined to the fact by the montage): until then only the
// picture is seen, the graphic starts with its own fact (Bilim v2: 'İlk yıldızlar' started over the intro line)
type Late = Base & {bas?: number};
const late = (C: React.FC<Base>): React.FC<Late> => (p) => {
  const from = Math.round((p.bas || 0) * 30);
  if (from <= 0) return <C {...p} />;
  const total = Math.max(30, Math.round((p.seconds || 8) * 30));
  return (
    <AbsoluteFill style={{backgroundColor: 'black'}}>
      <Bg src={p.bg} video={p.bgVideo} videoSeconds={p.bgSeconds} dim={0.75} />
      <Dust n={40} />
      <Vignette />
      <Sequence from={from} durationInFrames={Math.max(30, total - from)}><C {...p} /></Sequence>
    </AbsoluteFill>
  );
};

const scenes = {dalga: late(Dalga as React.FC<Base>), karsilastirma: late(Karsilastirma as React.FC<Base>),
  sayac: late(Sayac as React.FC<Base>), karakter: late(Karakter as React.FC<Base>), yorunge: late(Yorunge as React.FC<Base>),
  baslik: Baslik, cekim: Cekim, atmosfer: Atmosfer, isik: Isik,
  boyut: late(Boyut as React.FC<Base>), halka: late(Halka as React.FC<Base>), noktalar: late(Noktalar as React.FC<Base>),
  zaman: late(Zaman as React.FC<Base>), isaret: late(Isaret as React.FC<Base>), sinyal: late(Sinyal as React.FC<Base>),
  daktilo: late(Daktilo as React.FC<Base>), rota: late(Rota as React.FC<Base>)};

export const Root: React.FC = () => (
  <>
    {Object.entries(scenes).map(([id, C]) => (
      <Composition key={id} id={id} component={C as React.FC<Base>} durationInFrames={240} fps={30} width={1920} height={1080}
        defaultProps={{seconds: 8} as Base} calculateMetadata={meta} />
    ))}
    {/* presentation video of the Claude Code guide (its length comes from its scenes) */}
    <Composition id="sunum" component={Sunum} durationInFrames={SUNUM_FRAMES} fps={30} width={1920} height={1080} />
    {/* any document as a presentation: the scenes come from props.plan (uretici/sunum.py, /sunum skill) */}
    <Composition id="sunumveri" component={SunumVeri as React.FC<any>} durationInFrames={300} fps={30} width={1920} height={1080}
      defaultProps={{plan: {sahneler: [{tur: 'kapak', baslik: 'Sunum'}]}}} calculateMetadata={sunumMeta as any} />
  </>
);
