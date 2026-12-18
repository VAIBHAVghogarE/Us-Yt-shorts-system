import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';

/**
 * Dynamic three-point lighting rig. The key light breathes, the rim lights
 * drift and every intensity is scaled by the scene mood.
 */
type Props = {
  palette: ThemePalette;
  mood: string;
  accent: string;
  seed: number;
};

export const Lighting: React.FC<Props> = ({palette, mood, accent, seed}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = frame / fps;

  const breathe = 1 + 0.09 * Math.sin(t * 2.1 + seed);
  const rimA = 1 + 0.18 * Math.sin(t * 1.3 + seed * 1.7);
  const rimB = 1 + 0.15 * Math.sin(t * 1.7 + seed * 2.3);

  return (
    <>
      <ambientLight intensity={tuning.ambientIntensity} color={palette.dim} />
      <hemisphereLight
        args={[palette.glow, palette.floor, 0.5 * tuning.ambientIntensity]}
      />
      <directionalLight
        position={[4.5, 7.5, 5.5]}
        intensity={tuning.keyIntensity * breathe}
        color={palette.text}
      />
      <pointLight
        position={[-5.5, 3.2, -3.5]}
        intensity={90 * tuning.rimIntensity * rimA}
        distance={26}
        decay={2}
        color={accent}
      />
      <pointLight
        position={[5.5, 1.6, -4.5]}
        intensity={70 * tuning.rimIntensity * rimB}
        distance={24}
        decay={2}
        color={palette.accent2}
      />
      <pointLight
        position={[0, 4.6, 6.5]}
        intensity={55 * tuning.rimIntensity}
        distance={22}
        decay={2}
        color={palette.glow}
      />
      <pointLight
        position={[0, 0.9, 3.2]}
        intensity={38 * tuning.ambientIntensity}
        distance={12}
        decay={2}
        color={palette.glow}
      />
    </>
  );
};
