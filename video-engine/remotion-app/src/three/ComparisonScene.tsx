import React from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';

/**
 * "3D Comparison & Data Scene"
 *
 * Two floating pedestals (BEFORE vs AFTER / MYTH vs FACT) carry animated 3D
 * bar clusters and orbiting number callouts. A glowing ring links the two
 * sides so the eye reads it as a comparison, not two random charts.
 */
type Props = {
  palette: ThemePalette;
  accent: string;
  localFrame: number;
  sceneDurationFrames: number;
  mood: string;
  seed: number;
};

const SideBars: React.FC<{
  heights: number[];
  color: string;
  palette: ThemePalette;
  localFrame: number;
  delay: number;
  mood: string;
}> = ({heights, color, palette, localFrame, delay, mood}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);

  return (
    <group>
      {heights.map((h, i) => {
        const grow = spring({
          frame: Math.max(0, localFrame - delay - i * 3),
          fps,
          config: {damping: 14, mass: 0.7, stiffness: 140},
        });
        const hh = interpolate(grow, [0, 1], [0.04, h]);
        return (
          <group key={i} position={[-0.55 + i * 0.55, 0, 0]}>
            <mesh position={[0, hh / 2, 0]}>
              <boxGeometry args={[0.42, hh, 0.42]} />
              <meshStandardMaterial
                color={palette.floor}
                emissive={color}
                emissiveIntensity={0.75 * tuning.emissiveBoost}
                roughness={0.28}
                metalness={0.55}
              />
            </mesh>
            <mesh position={[0, hh + 0.05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
              <planeGeometry args={[0.38, 0.38]} />
              <meshBasicMaterial color={color} transparent opacity={0.95} toneMapped={false} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
};

const Pedestal: React.FC<{
  x: number;
  color: string;
  palette: ThemePalette;
  localFrame: number;
  delay: number;
  heights: number[];
  accent: string;
  mood: string;
}> = ({x, color, palette, localFrame, delay, heights, accent, mood}) => {
  const {fps} = useVideoConfig();
  const t = localFrame / fps;
  const rise = spring({
    frame: Math.max(0, localFrame - delay),
    fps,
    config: {damping: 16, mass: 0.8, stiffness: 110},
  });
  const bob = Math.sin(t * 1.1 + x) * 0.09;

  return (
    <group position={[x, 1.5 + bob, 0]} scale={interpolate(rise, [0, 1], [0.7, 1])}>
      {/* column */}
      <mesh position={[0, -0.75, 0]}>
        <cylinderGeometry args={[1.15, 1.35, 1.5, 40]} />
        <meshStandardMaterial color={palette.floor} roughness={0.42} metalness={0.5} />
      </mesh>
      {/* top plate */}
      <mesh position={[0, 0.04, 0]}>
        <cylinderGeometry args={[1.42, 1.42, 0.12, 44]} />
        <meshStandardMaterial
          color={palette.dim}
          emissive={color}
          emissiveIntensity={0.35}
          roughness={0.3}
          metalness={0.72}
        />
      </mesh>
      {/* halo ring */}
      <mesh position={[0, 0.13, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[1.05, 1.34, 48]} />
        <meshBasicMaterial color={color} transparent opacity={0.65} toneMapped={false} side={2} />
      </mesh>
      {/* bars */}
      <group position={[0, 0.12, 0]}>
        <SideBars
          heights={heights}
          color={color}
          palette={palette}
          localFrame={localFrame}
          delay={delay + 4}
          mood={mood}
        />
      </group>
      {/* orbiting marker */}
      <mesh position={[Math.cos(t * 1.4) * 1.55, 0.9 + Math.sin(t * 1.8) * 0.18, Math.sin(t * 1.4) * 1.55]}>
        <sphereGeometry args={[0.13, 16, 12]} />
        <meshBasicMaterial color={accent} toneMapped={false} />
      </mesh>
      <pointLight position={[0, 1.4, 0]} intensity={18} distance={6} decay={2} color={color} />
    </group>
  );
};

export const ComparisonScene: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  sceneDurationFrames,
  mood,
  seed,
}) => {
  const {fps} = useVideoConfig();
  const t = localFrame / fps;
  const tuning = getMoodTuning(mood);

  const leftHeights = [0.9, 1.35, 1.7];
  const rightHeights = [2.0, 2.55, 2.95];

  return (
    <group>
      <Pedestal
        x={-2.0}
        color={palette.accent2}
        palette={palette}
        localFrame={localFrame}
        delay={0}
        heights={leftHeights}
        accent={accent}
        mood={mood}
      />
      <Pedestal
        x={2.0}
        color={accent}
        palette={palette}
        localFrame={localFrame}
        delay={8}
        heights={rightHeights}
        accent={palette.accent2}
        mood={mood}
      />

      {/* connecting energy arc */}
      <mesh position={[0, 2.35, 0]} rotation={[0, 0, Math.PI / 2]}>
        <torusGeometry args={[2.0, 0.035, 8, 64, Math.PI]} />
        <meshBasicMaterial
          color={accent}
          transparent
          opacity={0.35 + 0.25 * Math.sin(t * tuning.pulseSpeed * 2)}
          toneMapped={false}
        />
      </mesh>

      {/* data particles drifting between the two sides */}
      {Array.from({length: 14}).map((_, i) => {
        const p = (t * 0.55 + i / 14) % 1;
        const x = -2 + p * 4;
        const y = 2.2 + Math.sin(p * Math.PI) * 1.15 + Math.sin(i + seed) * 0.2;
        return (
          <mesh key={i} position={[x, y, Math.sin(i * 2.1) * 0.6]}>
            <sphereGeometry args={[0.075, 12, 10]} />
            <meshBasicMaterial
              color={i % 3 === 0 ? palette.accent2 : accent}
              transparent
              opacity={0.85}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      {/* base ring */}
      <mesh position={[0, 0.05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[3.1, 4.4, 64]} />
        <meshBasicMaterial color={accent} transparent opacity={0.09} side={2} depthWrite={false} />
      </mesh>
    </group>
  );
};
