import React from 'react';
import {CalculateMetadataFunction, Composition} from 'remotion';
import {Base} from './ortak';
import {Baslik, Dalga, Karakter, Karsilastirma, Sayac, Yorunge} from './Sahneler';
import {Atmosfer, Cekim, Isik} from './Kurgu';

// every scene is exactly as long as the paragraph it covers (seconds comes from uretici/remotion_sahne.py)
const meta: CalculateMetadataFunction<Base> = ({props}) => ({durationInFrames: Math.max(30, Math.round((props.seconds || 8) * 30))});
const scenes = {dalga: Dalga, karsilastirma: Karsilastirma, sayac: Sayac, karakter: Karakter, yorunge: Yorunge, baslik: Baslik,
  cekim: Cekim, atmosfer: Atmosfer, isik: Isik};

export const Root: React.FC = () => (
  <>
    {Object.entries(scenes).map(([id, C]) => (
      <Composition key={id} id={id} component={C as React.FC<Base>} durationInFrames={240} fps={30} width={1920} height={1080}
        defaultProps={{seconds: 8} as Base} calculateMetadata={meta} />
    ))}
  </>
);
