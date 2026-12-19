import React from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import * as THREE from 'three';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';
import type {ObjectType} from '../types';
import {TopicScenes} from './TopicScenes';

type Props = {
  objectType: ObjectType;
  palette: ThemePalette;
  accent: string;
  localFrame: number;
  sceneDurationFrames: number;
  mood: string;
  seed: number;
};

const useBeat = (localFrame: number, offset = 0) => {
  const {fps} = useVideoConfig();
  return spring({
    frame: Math.max(0, localFrame - offset),
    fps,
    config: {damping: 13, mass: 0.7, stiffness: 150},
  });
};

/* ─────────────────────────────── GLOW BOX ─────────────────────────────── */
const GlowBox: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pop = useBeat(localFrame);
  const pulse = 1 + 0.16 * Math.sin(t * tuning.pulseSpeed * 2.4);

  return (
    <group scale={interpolate(pop, [0, 1], [0.4, 1])} rotation={[0, t * 0.35, 0]}>
      <mesh>
        <boxGeometry args={[1.7, 1.7, 1.7]} />
        <meshStandardMaterial
          color={palette.floor}
          emissive={accent}
          emissiveIntensity={0.9 * tuning.emissiveBoost * pulse}
          roughness={0.22}
          metalness={0.55}
        />
      </mesh>
      <mesh scale={1.03}>
        <boxGeometry args={[1.7, 1.7, 1.7]} />
        <meshBasicMaterial color={accent} wireframe transparent opacity={0.32} toneMapped={false} />
      </mesh>
      {[0, 1, 2].map((i) => (
        <mesh
          key={i}
          rotation={[
            (i * Math.PI) / 3 + t * 0.5,
            (i * Math.PI) / 2.5 + t * 0.35,
            t * 0.22,
          ]}
        >
          <torusGeometry args={[1.35 + i * 0.18, 0.035, 8, 48]} />
          <meshBasicMaterial color={i % 2 === 0 ? accent : palette.accent2} transparent opacity={0.85} toneMapped={false} />
        </mesh>
      ))}
      <pointLight intensity={22 * pulse} distance={9} decay={2} color={accent} />
    </group>
  );
};

/* ─────────────────────────────── DOOR ─────────────────────────────────── */
const DoorMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const open = useBeat(localFrame, 10);
  const glow = useBeat(localFrame, 18);
  const swing = interpolate(open, [0, 1], [0, -1.85]);

  return (
    <group position={[0, 0, 0]}>
      {/* frame */}
      <mesh position={[0, 2.1, 0]}>
        <boxGeometry args={[2.6, 0.24, 0.4]} />
        <meshStandardMaterial color={palette.dim} roughness={0.5} metalness={0.6} />
      </mesh>
      {[-1.2, 1.2].map((x) => (
        <mesh key={x} position={[x, 1.05, 0]}>
          <boxGeometry args={[0.24, 2.3, 0.4]} />
          <meshStandardMaterial color={palette.dim} roughness={0.5} metalness={0.6} />
        </mesh>
      ))}

      {/* hinged door */}
      <group position={[-1.08, 0, 0]} rotation={[0, swing, 0]}>
        <mesh position={[1.08, 1.05, 0]}>
          <boxGeometry args={[2.1, 2.1, 0.16]} />
          <meshStandardMaterial
            color={palette.floor}
            emissive={accent}
            emissiveIntensity={0.25 + 0.5 * glow * tuning.emissiveBoost}
            roughness={0.4}
            metalness={0.45}
          />
        </mesh>
        <mesh position={[1.92, 1.05, 0.12]}>
          <sphereGeometry args={[0.11, 16, 12]} />
          <meshStandardMaterial
            color={palette.accent2}
            emissive={palette.accent2}
            emissiveIntensity={1.6}
            roughness={0.2}
            metalness={0.8}
          />
        </mesh>
      </group>

      {/* light spilling out */}
      <mesh position={[0, 1.05, 1.4]} rotation={[0, 0, 0]}>
        <planeGeometry args={[2.2, 2.1]} />
        <meshBasicMaterial
          color={palette.glow}
          transparent
          opacity={0.12 + 0.35 * glow}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </mesh>
      <pointLight position={[0, 1.4, 2.2]} intensity={30 * glow} distance={10} decay={2} color={palette.glow} />
    </group>
  );
};

/* ─────────────────────────────── SWITCH ───────────────────────────────── */
const SwitchMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;

  // clicking: the lever snaps down, holds, snaps back
  const clickCycle = (t * 1.6) % 3;
  const down = clickCycle < 0.5 ? interpolate(clickCycle, [0, 0.12, 0.42], [0, 1, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : interpolate(clickCycle, [0.42, 0.7], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const leverAngle = interpolate(down, [0, 1], [-0.55, 0.55]);
  const on = down > 0.5;

  // energy pulse travelling along the wire
  const pulseT = (t * 0.9) % 1;

  return (
    <group>
      {/* base plate */}
      <mesh position={[0, 0.12, 0]}>
        <boxGeometry args={[3.2, 0.24, 1.8]} />
        <meshStandardMaterial color={palette.floor} roughness={0.45} metalness={0.55} />
      </mesh>

      {/* lever */}
      <group position={[0, 0.3, 0]}>
        <mesh position={[0, 0.12, 0]}>
          <cylinderGeometry args={[0.16, 0.2, 0.24, 16]} />
          <meshStandardMaterial color={palette.dim} roughness={0.4} metalness={0.7} />
        </mesh>
        <group rotation={[leverAngle, 0, 0]}>
          <mesh position={[0, 0.62, 0]}>
            <capsuleGeometry args={[0.07, 0.9, 5, 12]} />
            <meshStandardMaterial color={palette.dim} roughness={0.35} metalness={0.75} />
          </mesh>
          <mesh position={[0, 1.1, 0]}>
            <sphereGeometry args={[0.16, 18, 14]} />
            <meshStandardMaterial
              color={accent}
              emissive={accent}
              emissiveIntensity={on ? 2.6 : 0.5}
              roughness={0.2}
              metalness={0.5}
            />
          </mesh>
        </group>
      </group>

      {/* circuit path */}
      <mesh position={[0, 0.28, 0.72]}>
        <boxGeometry args={[3.0, 0.06, 0.06]} />
        <meshStandardMaterial
          color={palette.dim}
          emissive={accent}
          emissiveIntensity={on ? 2.2 : 0.2}
          roughness={0.3}
          metalness={0.6}
        />
      </mesh>
      <mesh position={[-1.5, 0.28, 0.36]}>
        <boxGeometry args={[0.06, 0.06, 0.78]} />
        <meshStandardMaterial color={palette.dim} roughness={0.3} metalness={0.6} />
      </mesh>
      <mesh position={[1.5, 0.28, 0.36]}>
        <boxGeometry args={[0.06, 0.06, 0.78]} />
        <meshStandardMaterial color={palette.dim} roughness={0.3} metalness={0.6} />
      </mesh>

      {/* travelling energy */}
      {on ? (
        <mesh position={[-1.45 + pulseT * 2.9, 0.28, 0.72]}>
          <sphereGeometry args={[0.11, 14, 10]} />
          <meshBasicMaterial color={palette.glow} toneMapped={false} />
        </mesh>
      ) : null}

      {/* bulb */}
      <group position={[2.35, 1.05, 0]}>
        <mesh>
          <sphereGeometry args={[0.42, 22, 16]} />
          <meshStandardMaterial
            color={palette.text}
            emissive={palette.accent2}
            emissiveIntensity={on ? 3.2 * tuning.emissiveBoost : 0.05}
            roughness={0.18}
            metalness={0.05}
            transparent
            opacity={0.85}
          />
        </mesh>
        <mesh position={[0, -0.48, 0]}>
          <cylinderGeometry args={[0.17, 0.17, 0.24, 14]} />
          <meshStandardMaterial color={palette.dim} roughness={0.4} metalness={0.8} />
        </mesh>
        <pointLight
          position={[0, 0, 0.4]}
          intensity={on ? 45 : 0}
          distance={9}
          decay={2}
          color={palette.accent2}
        />
      </group>
    </group>
  );
};

/* ─────────────────────────────── GEARS ────────────────────────────────── */
const GearMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number}> = ({
  palette,
  accent,
  localFrame,
}) => {
  const {fps} = useVideoConfig();
  const t = localFrame / fps;
  const pop = useBeat(localFrame);

  const Gear: React.FC<{x: number; z: number; r: number; teeth: number; speed: number; color: string}> = ({
    x,
    z,
    r,
    teeth,
    speed,
    color,
  }) => (
    <group position={[x, 1.2, z]} rotation={[0, 0, t * speed]}>
      <mesh>
        <cylinderGeometry args={[r, r, 0.28, 32]} />
        <meshStandardMaterial
          color={palette.floor}
          emissive={color}
          emissiveIntensity={0.5}
          roughness={0.32}
          metalness={0.72}
        />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[r * 0.62, r * 0.1, 8, 32]} />
        <meshStandardMaterial color={color} roughness={0.3} metalness={0.8} />
      </mesh>
      {Array.from({length: teeth}).map((_, i) => {
        const a = (i / teeth) * Math.PI * 2;
        return (
          <mesh
            key={i}
            position={[Math.cos(a) * (r + r * 0.11), 0, Math.sin(a) * (r + r * 0.11)]}
            rotation={[0, -a, 0]}
          >
            <boxGeometry args={[r * 0.2, 0.3, r * 0.22]} />
            <meshStandardMaterial color={color} roughness={0.3} metalness={0.8} />
          </mesh>
        );
      })}
    </group>
  );

  return (
    <group scale={interpolate(pop, [0, 1], [0.5, 1])}>
      <Gear x={-0.95} z={0} r={0.85} teeth={14} speed={1.5} color={accent} />
      <Gear x={1.05} z={0.25} r={0.62} teeth={10} speed={-2.05} color={palette.accent2} />
      <mesh position={[0, 0.05, 0]}>
        <boxGeometry args={[3.6, 0.16, 1.6]} />
        <meshStandardMaterial color={palette.floor} roughness={0.5} metalness={0.5} />
      </mesh>
    </group>
  );
};

/* ─────────────────────────────── BRAIN ────────────────────────────────── */
const BrainMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pop = useBeat(localFrame);
  const pulse = 1 + 0.11 * Math.sin(t * tuning.pulseSpeed * 2.2);

  const lobes: [number, number, number, number][] = [
    [0, 0.35, 0, 0.62],
    [-0.45, 0.05, 0.2, 0.5],
    [0.45, 0.08, 0.16, 0.48],
    [-0.2, -0.42, -0.1, 0.44],
    [0.22, -0.4, 0.08, 0.42],
    [0, 0.05, -0.45, 0.46],
  ];

  const nodes = Array.from({length: 5});

  return (
    <group position={[0, 1.65, 0]} scale={interpolate(pop, [0, 1], [0.45, 1])}>
      {lobes.map(([x, y, z, r], i) => (
        <mesh key={i} position={[x, y, z]} scale={pulse}>
          <sphereGeometry args={[r, 22, 16]} />
          <meshStandardMaterial
            color={palette.floor}
            emissive={i % 2 === 0 ? accent : palette.accent2}
            emissiveIntensity={0.55 * tuning.emissiveBoost * pulse}
            roughness={0.38}
            metalness={0.35}
          />
        </mesh>
      ))}

      {/* neural filaments */}
      {nodes.map((_, i) => {
        const a = (i / nodes.length) * Math.PI * 2 + t * 0.6;
        const r = 1.5;
        return (
          <mesh
            key={`n-${i}`}
            position={[Math.cos(a) * r, Math.sin(a * 1.3) * 0.5, Math.sin(a) * r]}
          >
            <sphereGeometry args={[0.11, 14, 10]} />
            <meshBasicMaterial
              color={i % 2 === 0 ? palette.glow : palette.accent2}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      {/* halo */}
      <mesh rotation={[Math.PI / 2.3, 0, t * 0.4]}>
        <torusGeometry args={[1.85, 0.028, 8, 64]} />
        <meshBasicMaterial color={accent} transparent opacity={0.8} toneMapped={false} />
      </mesh>
      <pointLight intensity={26 * pulse} distance={9} decay={2} color={accent} />
    </group>
  );
};

/* ─────────────────────────────── CHART ────────────────────────────────── */
const ChartBar: React.FC<{
  index: number;
  height: number;
  color: string;
  palette: ThemePalette;
  accent: string;
  localFrame: number;
  mood: string;
}> = ({index, height, color, palette, accent, localFrame, mood}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const grow = useBeat(localFrame, index * 4);
  const hh = interpolate(grow, [0, 1], [0.05, height]);

  return (
    <group position={[-1.8 + index * 0.9, 0, 0]}>
      <mesh position={[0, hh / 2, 0]}>
        <boxGeometry args={[0.6, hh, 0.6]} />
        <meshStandardMaterial
          color={palette.floor}
          emissive={color}
          emissiveIntensity={0.6 * tuning.emissiveBoost}
          roughness={0.3}
          metalness={0.5}
        />
      </mesh>
      <mesh position={[0, hh + 0.06, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[0.56, 0.56]} />
        <meshBasicMaterial color={color} transparent opacity={0.9} toneMapped={false} />
      </mesh>
      <pointLight position={[0, hh + 0.4, 0]} intensity={6} distance={3.2} decay={2} color={accent} />
    </group>
  );
};

const ChartMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const heights = [1.1, 1.9, 1.45, 2.6, 2.05];

  return (
    <group position={[0, 0, 0]}>
      {heights.map((h, i) => (
        <ChartBar
          key={i}
          index={i}
          height={h}
          color={i % 2 === 0 ? accent : palette.accents[(i + 1) % palette.accents.length]}
          palette={palette}
          accent={accent}
          localFrame={localFrame}
          mood={mood}
        />
      ))}
      <mesh position={[0, 0.06, 0]}>
        <boxGeometry args={[4.6, 0.12, 1.2]} />
        <meshStandardMaterial color={palette.dim} roughness={0.4} metalness={0.6} />
      </mesh>
    </group>
  );
};

/* ─────────────────────────────── BULB ─────────────────────────────────── */
const BulbMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pop = useBeat(localFrame);
  const flicker = 0.85 + 0.15 * Math.sin(t * 18) * Math.sin(t * 5.3);
  const glow = interpolate(pop, [0, 1], [0.2, 1]) * flicker;

  return (
    <group position={[0, 1.7, 0]} scale={interpolate(pop, [0, 1], [0.5, 1])}>
      <mesh>
        <sphereGeometry args={[0.85, 28, 20]} />
        <meshStandardMaterial
          color={palette.text}
          emissive={palette.accent2}
          emissiveIntensity={3.4 * glow * tuning.emissiveBoost}
          roughness={0.12}
          metalness={0.02}
          transparent
          opacity={0.72}
        />
      </mesh>
      <mesh position={[0, -0.82, 0]}>
        <cylinderGeometry args={[0.32, 0.32, 0.5, 20]} />
        <meshStandardMaterial color={palette.dim} roughness={0.35} metalness={0.85} />
      </mesh>
      <mesh position={[0, -0.42, 0]}>
        <cylinderGeometry args={[0.42, 0.34, 0.24, 20]} />
        <meshStandardMaterial color={palette.dim} roughness={0.35} metalness={0.85} />
      </mesh>
      {/* filament */}
      <mesh position={[0, 0.05, 0]}>
        <torusGeometry args={[0.24, 0.035, 8, 24]} />
        <meshBasicMaterial color={palette.accent2} toneMapped={false} />
      </mesh>
      {/* rays */}
      {[0, 1, 2, 3, 4, 5].map((i) => {
        const a = (i / 6) * Math.PI * 2 + t * 0.35;
        return (
          <mesh
            key={i}
            position={[Math.cos(a) * 1.35, Math.sin(a * 1.2) * 0.4, Math.sin(a) * 1.35]}
            rotation={[0, -a, 0]}
          >
            <boxGeometry args={[0.05, 0.05, 0.9]} />
            <meshBasicMaterial color={palette.accent2} transparent opacity={0.55 * glow} toneMapped={false} />
          </mesh>
        );
      })}
      <pointLight intensity={55 * glow} distance={12} decay={2} color={palette.accent2} />
    </group>
  );
};

/* ─────────────────────────────── ORB ──────────────────────────────────── */
const OrbMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pop = useBeat(localFrame);
  const pulse = 1 + 0.13 * Math.sin(t * tuning.pulseSpeed * 2.6);

  return (
    <group position={[0, 1.7, 0]} scale={interpolate(pop, [0, 1], [0.35, 1])}>
      <mesh scale={pulse}>
        <sphereGeometry args={[0.95, 32, 24]} />
        <meshStandardMaterial
          color={palette.floor}
          emissive={accent}
          emissiveIntensity={1.5 * tuning.emissiveBoost * pulse}
          roughness={0.18}
          metalness={0.6}
        />
      </mesh>
      <mesh scale={1.04}>
        <sphereGeometry args={[0.95, 24, 18]} />
        <meshBasicMaterial color={accent} wireframe transparent opacity={0.22} toneMapped={false} />
      </mesh>
      {[0, 1, 2].map((i) => (
        <mesh
          key={i}
          rotation={[(i * Math.PI) / 3, t * (0.6 + i * 0.25), t * 0.4]}
          scale={1.35}
        >
          <torusGeometry args={[1, 0.035, 8, 56]} />
          <meshBasicMaterial
            color={i === 1 ? palette.accent2 : accent}
            transparent
            opacity={0.9}
            toneMapped={false}
          />
        </mesh>
      ))}
      <pointLight intensity={32 * pulse} distance={11} decay={2} color={accent} />
    </group>
  );
};

/* ─────────────────────────────── CUBES ────────────────────────────────── */
const FallingCube: React.FC<{
  index: number;
  size: number;
  color: string;
  palette: ThemePalette;
  accent: string;
  localFrame: number;
  mood: string;
}> = ({index, size, color, palette, accent, localFrame, mood}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const s = useBeat(localFrame, index * 5);
  const y = interpolate(s, [0, 1], [4.6 - index * 0.1, 0.35 + index * (size + 0.04)]);
  const rot = interpolate(s, [0, 1], [Math.PI * 0.5, 0]);

  return (
    <group position={[0, y, 0]} rotation={[0, rot, 0]}>
      <mesh>
        <boxGeometry args={[size, size, size]} />
        <meshStandardMaterial
          color={palette.floor}
          emissive={color}
          emissiveIntensity={0.5 * tuning.emissiveBoost}
          roughness={0.3}
          metalness={0.55}
        />
      </mesh>
      <mesh>
        <boxGeometry args={[size * 1.02, size * 1.02, size * 1.02]} />
        <meshBasicMaterial color={color} wireframe transparent opacity={0.3} toneMapped={false} />
      </mesh>
    </group>
  );
};

const CubeMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const size = 0.68;

  return (
    <group>
      {[0, 1, 2, 3].map((i) => (
        <FallingCube
          key={i}
          index={i}
          size={size}
          color={palette.accents[i % palette.accents.length]}
          palette={palette}
          accent={accent}
          localFrame={localFrame}
          mood={mood}
        />
      ))}
      <mesh position={[0, 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[2.4, 48]} />
        <meshBasicMaterial color={accent} transparent opacity={0.14} depthWrite={false} />
      </mesh>
    </group>
  );
};

/* ─────────────────────────────── LOCK ─────────────────────────────────── */
const LockMechanism: React.FC<{palette: ThemePalette; accent: string; localFrame: number; mood: string}> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pop = useBeat(localFrame);
  const unlock = useBeat(localFrame, 14);
  const lift = interpolate(unlock, [0, 1], [0, 0.85]);

  return (
    <group position={[0, 1.35, 0]} scale={interpolate(pop, [0, 1], [0.5, 1])}>
      {/* body */}
      <mesh position={[0, 0, 0]}>
        <boxGeometry args={[1.5, 1.25, 0.75]} />
        <meshStandardMaterial
          color={palette.floor}
          emissive={accent}
          emissiveIntensity={0.45 * tuning.emissiveBoost}
          roughness={0.32}
          metalness={0.68}
        />
      </mesh>
      {/* shackle */}
      <group position={[0, 0.62 + lift, 0]}>
        <mesh rotation={[0, 0, 0]} position={[0, 0, 0]}>
          <torusGeometry args={[0.46, 0.11, 12, 32, Math.PI]} />
          <meshStandardMaterial color={palette.dim} roughness={0.28} metalness={0.85} />
        </mesh>
        <mesh position={[-0.46, -0.35, 0]}>
          <cylinderGeometry args={[0.11, 0.11, 0.72, 14]} />
          <meshStandardMaterial color={palette.dim} roughness={0.28} metalness={0.85} />
        </mesh>
        <mesh position={[0.46, -0.35, 0]}>
          <cylinderGeometry args={[0.11, 0.11, 0.72, 14]} />
          <meshStandardMaterial color={palette.dim} roughness={0.28} metalness={0.85} />
        </mesh>
      </group>
      {/* keyhole */}
      <mesh position={[0, -0.1, 0.39]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.16, 0.16, 0.06, 20]} />
        <meshStandardMaterial
          color={palette.accent2}
          emissive={palette.accent2}
          emissiveIntensity={1.8 + 0.6 * Math.sin(t * 4)}
          roughness={0.25}
          metalness={0.6}
        />
      </mesh>
      <pointLight position={[0, 0, 1.2]} intensity={20} distance={6} decay={2} color={palette.accent2} />
    </group>
  );
};

/* ─────────────────────────────── DISPATCH ─────────────────────────────── */
export const ObjectMechanism: React.FC<Props> = (props) => {
  switch (props.objectType) {
    case 'door':
      return <DoorMechanism {...props} />;
    case 'switch':
      return <SwitchMechanism {...props} />;
    case 'gear':
      return <GearMechanism {...props} />;
    case 'brain':
      return <BrainMechanism {...props} />;
    case 'chart':
      return <ChartMechanism {...props} />;
    case 'bulb':
      return <BulbMechanism {...props} />;
    case 'orb':
      return <OrbMechanism {...props} />;
    case 'cube':
      return <CubeMechanism {...props} />;
    case 'lock':
      return <LockMechanism {...props} />;
    // Topic-specific procedural 3D scenes
    case 'undersea_cable':
    case 'ocean_globe':
    case 'shark_ocean':
    case 'ship_anchor':
    case 'laser_beam':
    case 'garden_hose':
    case 'fridge_door':
    case 'mechanical_switch':
    case 'brain_waves':
    case 'car_windshield':
    case 'bar_chart':
    case 'split_pedestals':
    case 'walking_character':
      return <TopicScenes {...props} />;
    case 'box':
    default:
      return <GlowBox {...props} />;
  }
};
