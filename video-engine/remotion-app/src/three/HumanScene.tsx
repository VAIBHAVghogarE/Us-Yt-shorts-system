import React from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';
import {Humanoid} from './Humanoid';

/**
 * "3D Walking Character / Human Scene"
 *
 * A stylized humanoid walks down a lit road while the road markings stream
 * towards the camera. Street lamps, a glowing horizon and motion streaks
 * give it depth; the camera slowly orbits around the walker.
 */
type Props = {
  palette: ThemePalette;
  accent: string;
  localFrame: number;
  sceneDurationFrames: number;
  mood: string;
  seed: number;
};

const DASH_COUNT = 14;
const DASH_SPACING = 4.2;
const ROAD_LENGTH = DASH_COUNT * DASH_SPACING;

export const HumanScene: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  sceneDurationFrames,
  mood,
  seed,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const enter = spring({
    frame: Math.max(0, localFrame),
    fps,
    config: {damping: 15, mass: 0.8, stiffness: 120},
  });

  const walkPhase = localFrame * 0.24;
  const walkAmount = interpolate(
    localFrame,
    [0, 18],
    [0.25, 1],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );

  const scroll = (t * 7.2) % DASH_SPACING;

  const lamps = [-14, -5, 4, 13];

  return (
    <group>
      {/* ── road ───────────────────────────────────────────────── */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]}>
        <planeGeometry args={[7.2, ROAD_LENGTH]} />
        <meshStandardMaterial color={palette.floor} roughness={0.85} metalness={0.2} />
      </mesh>

      {/* road edges */}
      {[-3.5, 3.5].map((x) => (
        <mesh key={x} position={[x, 0.045, 0]}>
          <boxGeometry args={[0.12, 0.02, ROAD_LENGTH]} />
          <meshStandardMaterial
            color={accent}
            emissive={accent}
            emissiveIntensity={1.1 * tuning.emissiveBoost}
            toneMapped={false}
          />
        </mesh>
      ))}

      {/* scrolling centre dashes */}
      {Array.from({length: DASH_COUNT}).map((_, i) => {
        const z = ((i * DASH_SPACING + scroll + ROAD_LENGTH) % ROAD_LENGTH) - ROAD_LENGTH / 2;
        return (
          <mesh key={i} position={[0, 0.05, z]}>
            <boxGeometry args={[0.22, 0.02, 2.1]} />
            <meshStandardMaterial
              color={palette.text}
              emissive={palette.text}
              emissiveIntensity={0.55 * tuning.emissiveBoost}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      {/* ── street lamps ───────────────────────────────────────── */}
      {lamps.map((z, i) => {
        const side = i % 2 === 0 ? -1 : 1;
        const x = side * 5.2;
        return (
          <group key={z} position={[x, 0, z]}>
            <mesh position={[0, 2.1, 0]}>
              <cylinderGeometry args={[0.07, 0.1, 4.2, 10]} />
              <meshStandardMaterial color={palette.dim} roughness={0.6} metalness={0.5} />
            </mesh>
            <mesh position={[side * -0.45, 4.1, 0]}>
              <boxGeometry args={[1, 0.12, 0.3]} />
              <meshStandardMaterial color={palette.dim} roughness={0.5} metalness={0.6} />
            </mesh>
            <mesh position={[side * -0.85, 3.98, 0]}>
              <sphereGeometry args={[0.19, 16, 12]} />
              <meshStandardMaterial
                color={palette.accent2}
                emissive={palette.accent2}
                emissiveIntensity={2.6 * tuning.emissiveBoost}
                toneMapped={false}
              />
            </mesh>
            <pointLight
              position={[side * -0.85, 3.7, 0]}
              intensity={26}
              distance={13}
              decay={2}
              color={palette.accent2}
            />
          </group>
        );
      })}

      {/* ── motion streaks ─────────────────────────────────────── */}
      {Array.from({length: 10}).map((_, i) => {
        const speed = 12 + (i % 5) * 3.5;
        const z = ((t * speed + i * 5.7) % 34) - 17;
        const x = (i % 2 === 0 ? -1 : 1) * (3.9 + (i % 3) * 0.5);
        return (
          <mesh key={i} position={[x, 0.9 + (i % 4) * 0.5, z]}>
            <boxGeometry args={[0.05, 0.05, 2.4]} />
            <meshBasicMaterial
              color={accent}
              transparent
              opacity={0.32}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      {/* ── the walker ─────────────────────────────────────────── */}
      <group
        position={[0, 0.05, 0]}
        scale={interpolate(enter, [0, 1], [0.72, 1])}
        rotation={[0, Math.sin(t * 0.5) * 0.12, 0]}
      >
        <Humanoid
          palette={palette}
          accent={accent}
          phase={walkPhase}
          walk={walkAmount}
          seed={seed}
        />
      </group>

      {/* contact glow */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.07, 0]}>
        <circleGeometry args={[1.1, 36]} />
        <meshBasicMaterial
          color={accent}
          transparent
          opacity={0.18 + 0.07 * Math.sin(t * tuning.pulseSpeed * 2)}
          depthWrite={false}
        />
      </mesh>

      {/* keep the frame alive even if the scene is very short */}
      <group visible={sceneDurationFrames > 0} />
    </group>
  );
};
