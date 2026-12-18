import React, {useMemo} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import * as THREE from 'three';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';
import {seededRandom} from '../utils/math';

type Props = {
  palette: ThemePalette;
  mood: string;
  accent: string;
  seed: number;
};

/**
 * The shared 3D environment: an infinite floor, a glowing grid, a soft
 * platform and drifting dust motes. It is what makes the scenes read as
 * "box-world" rather than "object on black".
 */
export const Environment: React.FC<Props> = ({palette, mood, accent, seed}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = frame / fps;

  const motes = useMemo(() => {
    const count = 90;
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      arr[i * 3 + 0] = (seededRandom(seed, i * 3 + 1) - 0.5) * 18;
      arr[i * 3 + 1] = seededRandom(seed, i * 3 + 2) * 7 + 0.2;
      arr[i * 3 + 2] = (seededRandom(seed, i * 3 + 3) - 0.5) * 18;
    }
    return arr;
  }, [seed]);

  const gridScroll = (t * 0.35) % 2;

  return (
    <>
      <color attach="background" args={[palette.bgBottom]} />
      <fog attach="fog" args={[palette.fog, 13, 38]} />

      {/* floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <circleGeometry args={[22, 72]} />
        <meshStandardMaterial
          color={palette.floor}
          roughness={0.72}
          metalness={0.28}
          transparent
          opacity={0.95}
        />
      </mesh>

      {/* grid */}
      <gridHelper
        args={[44, 44, palette.grid, palette.grid]}
        position={[0, 0.01, gridScroll]}
      >
        <lineBasicMaterial
          attach="material"
          vertexColors
          transparent
          opacity={0.32}
          toneMapped={false}
        />
      </gridHelper>

      {/* glowing platform under the subject */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
        <ringGeometry args={[2.6, 4.6, 72]} />
        <meshBasicMaterial
          color={accent}
          transparent
          opacity={0.1 + 0.05 * Math.sin(t * tuning.pulseSpeed * 1.6)}
          side={THREE.DoubleSide}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </mesh>

      {/* horizon glow */}
      <mesh position={[0, 2.6, -16]}>
        <planeGeometry args={[40, 16]} />
        <meshBasicMaterial
          color={palette.glow}
          transparent
          opacity={0.08}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </mesh>

      {/* drifting dust */}
      <points rotation={[0, t * 0.05, 0]}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[motes, 3]} />
        </bufferGeometry>
        <pointsMaterial
          size={0.055}
          color={accent}
          transparent
          opacity={0.55}
          sizeAttenuation
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </points>
    </>
  );
};
