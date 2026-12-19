import React from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import * as THREE from 'three';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';
import type {ObjectType} from '../types';
import {Humanoid} from './Humanoid';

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

const waterSurface = (palette: ThemePalette, t: number, x: number, z: number) => {
  return (
    0.55 * Math.sin(t * 1.1 + x * 0.6 + z * 0.15) +
    0.3 * Math.cos(t * 0.7 + z * 0.5 - x * 0.2) +
    0.15 * Math.sin(t * 2.0 + x * 0.9)
  );
};

/* ────────────────────────────── UNDERSEA CABLE ────────────────────────────── */
/**
 * 3D multi-layered concentric cylinder:
 *   black outer armor, copper tube, glowing glass core
 * with animated laser light pulses shooting through the center.
 */
const UnderseaCable: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  const cableLen = 9;
  const pulsePos = ((t * 2.2) % 1);

  return (
    <group position={[0, 1.4, 0]}>
      {/* seabed */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <planeGeometry args={[26, cableLen + 4]} />
        <meshStandardMaterial
          color={palette.floor}
          roughness={0.9}
          metalness={0.1}
        />
      </mesh>

      {/* outer armor cylinder (black) */}
      <mesh position={[0, 1.6, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.26, 0.26, cableLen, 24]} />
        <meshStandardMaterial
          color="#111520"
          emissive="#222a3a"
          emissiveIntensity={0.15}
          roughness={0.35}
          metalness={0.85}
        />
      </mesh>
      {/* copper tube */}
      <mesh position={[0, 1.6, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.165, 0.165, cableLen, 24]} />
        <meshStandardMaterial
          color="#b87333"
          emissive="#7a4a15"
          emissiveIntensity={0.6}
          roughness={0.25}
          metalness={0.9}
        />
      </mesh>
      {/* glowing glass core */}
      <mesh position={[0, 1.6, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.075, 0.075, cableLen, 16]} />
        <meshStandardMaterial
          color="#e0f7ff"
          emissive={palette.glow}
          emissiveIntensity={1.6 * tuning.emissiveBoost}
          roughness={0.05}
          metalness={0.1}
          transparent
          opacity={0.85}
        />
      </mesh>

      {/* segmented rings along the armor */}
      {Array.from({length: 18}).map((_, i) => {
        const z = -cableLen / 2 + i * (cableLen / 17);
        return (
          <mesh key={i} position={[0, 1.6, z]} rotation={[Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.16, 0.28, 24]} />
            <meshBasicMaterial
              color={palette.accent2}
              transparent
              opacity={0.9}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      {/* animated laser light pulses through the glass core */}
      {Array.from({length: 4}).map((_, i) => {
        const p = (pulsePos + i * 0.25) % 1;
        const z = -cableLen / 2 + p * cableLen;
        const bright = interpolate(pulse, [0, 1], [0.6, 1.4]);
        return (
          <mesh key={i} position={[0, 1.6, z]}>
            <cylinderGeometry args={[0.05, 0.05, 0.5, 12]} />
            <meshBasicMaterial
              color="#ffffff"
              toneMapped={false}
              opacity={0.95 * bright}
            />
          </mesh>
        );
      })}

      <pointLight
        position={[0, 1.6, -cableLen / 2 + pulsePos * cableLen]}
        intensity={40 * pulse}
        distance={6}
        decay={2}
        color={palette.glow}
      />
    </group>
  );
};

/* ────────────────────────────── OCEAN GLOBE ────────────────────────────── */
/**
 * 3D Earth sphere with glowing fiber optic arcs connecting continents
 * across the ocean.
 */
const OceanGlobe: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  // "continents" as offset bumps on the sphere surface
  const continents = [
    [-1.6, 0.4, 0.6], [1.4, -0.2, 0.5], [-1.1, -1.1, 0.3],
    [0.9, 1.2, 0.7], [-0.4, -1.6, 0.4], [1.7, 0.7, 0.2],
  ];

  return (
    <group position={[0, 1.6, 0]}>
      {/* ocean sphere */}
      <mesh position={[0, 0, 0]}>
        <sphereGeometry args={[1.5, 40, 32]} />
        <meshStandardMaterial
          color="#0b3d66"
          emissive="#082540"
          emissiveIntensity={0.8}
          roughness={0.35}
          metalness={0.4}
        />
      </mesh>

      {/* glowing fiber-optic arcs across the ocean */}
      {continents.map(([x1, y1, z1], i) => {
        const [x2, y2, z2] = continents[(i + 1) % continents.length];
        return (
          <mesh
            key={i}
            position={[0, 0, 0]}
            rotation={[
              Math.atan2(y2 - y1, Math.sqrt((x2 - x1) ** 2 + (z2 - z1) ** 2)),
              0,
              Math.atan2(x2 - x1, z2 - z1),
            ]}
          >
            <torusKnotGeometry args={[0.55 + i * 0.08, 0.025, 64, 16]} />
            <meshBasicMaterial
              color={palette.glow}
              transparent
              opacity={0.7 + 0.3 * Math.sin(t * tuning.pulseSpeed + i)}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      {/* continent bumps */}
      {continents.map(([x, y, z], i) => (
        <mesh key={i} position={[x, y, z]}>
          <icosahedronGeometry args={[0.42, 0]} />
          <meshStandardMaterial
            color="#2e5a3a"
            emissive="#1a3a24"
            emissiveIntensity={0.5}
            roughness={0.6}
            metalness={0.2}
          />
        </mesh>
      ))}

      <pointLight
        position={[3, 3, 3]}
        intensity={25 * pulse}
        distance={12}
        decay={2}
        color={palette.accent2}
      />
    </group>
  );
};

/* ────────────────────────────── SHARK OCEAN ────────────────────────────── */
/**
 * Dark blue animated 3D ocean surface with a sleek 3D shark dorsal fin
 * slicing through the water toward a glowing seabed line.
 */
const SharkOcean: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  const swim = (t * 1.6) % 4; // shark swims left->right then resets
  const sharkX = interpolate(swim, [0, 1, 2, 3, 4], [-4, -1, 1.5, 3, -4], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <group position={[0, 1.4, 0]}>
      {/* deep ocean surface */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <planeGeometry args={[30, 30, 64, 64]} />
        <meshStandardMaterial
          color="#0b2545"
          emissive="#061a30"
          emissiveIntensity={0.6}
          roughness={0.55}
          metalness={0.35}
        />
      </mesh>

      {/* rolling waves via vertex displacement on a grid */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
        <planeGeometry args={[26, 26, 40, 40]} />
        <meshStandardMaterial
          color="#123a5f"
          emissive="#0b2a4a"
          emissiveIntensity={0.4 * tuning.emissiveBoost}
          roughness={0.5}
          metalness={0.4}
          transparent
          opacity={0.95}
        />
      </mesh>

      {/* shark body */}
      <group
        position={[sharkX, 0.6, 0]}
        rotation={[0, swim > 2 ? Math.PI : 0, Math.sin(t * 8) * 0.15]}
        scale={pulse}
      >
        {/* torso */}
        <mesh>
          <cylinderGeometry args={[0.5, 0.18, 2.2, 16]} />
          <meshStandardMaterial
            color="#16283d"
            emissive="#0f1e2e"
            emissiveIntensity={0.4}
            roughness={0.35}
            metalness={0.5}
          />
        </mesh>
        {/* dorsal fin slicing the surface */}
        <mesh position={[0, 0.55, 0]} rotation={[-Math.PI / 4, 0, 0]}>
          <coneGeometry args={[0.5, 0.9, 8]} />
          <meshStandardMaterial
            color="#0e1a2d"
            emissive="#142a40"
            emissiveIntensity={0.5}
            roughness={0.3}
            metalness={0.6}
          />
        </mesh>
        {/* tail */}
        <mesh position={[-1.05, 0, 0]} rotation={[0, 0, Math.sin(t * 12) * 0.3]}>
          <coneGeometry args={[0.4, 0.7, 6]} />
          <meshStandardMaterial color="#16283d" roughness={0.35} metalness={0.5} />
        </mesh>
      </group>

      {/* glowing seabed line */}
      <mesh position={[0, -0.05, 2]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.04, 0.04, 14, 12]} />
        <meshBasicMaterial
          color="#3be6c8"
          toneMapped={false}
          opacity={0.9}
        />
      </mesh>
      {Array.from({length: 7}).map((_, i) => {
        const z = -7 + i * (14 / 6);
        return (
          <mesh key={i} position={[0, -0.05, z]} rotation={[Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.05, 0.14, 16]} />
            <meshBasicMaterial
              color="#3be6c8"
              transparent
              opacity={0.85 + 0.15 * Math.sin(t + i)}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      <pointLight
        position={[sharkX, 1.2, 1]}
        intensity={18 * pulse}
        distance={8}
        decay={2}
        color={palette.glow}
      />
    </group>
  );
};

/* ────────────────────────────── SHIP ANCHOR ────────────────────────────── */
/**
 * 3D metallic anchor descending through deep water and snagging a glowing cable.
 */
const ShipAnchor: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const descend = useBeat(localFrame, 8);
  const y = interpolate(descend, [0, 1], [3.2, 0.35]);

  return (
    <group position={[0, 1.4 + y, 0]}>
      {/* deep water column */}
      <mesh position={[0, 1.4, 0]}>
        <cylinderGeometry args={[6, 6, 9, 24]} />
        <meshStandardMaterial
          color="#081a2d"
          emissive="#05101a"
          emissiveIntensity={0.5}
          roughness={0.6}
          metalness={0.3}
          transparent
          opacity={0.85}
        />
      </mesh>

      {/* anchor shank */}
      <mesh position={[0, 0.7, 0]} rotation={[0, 0, 0]}>
        <cylinderGeometry args={[0.22, 0.22, 1.6, 16]} />
        <meshStandardMaterial
          color="#7a7a7a"
          emissive="#4a4a4a"
          emissiveIntensity={0.3}
          roughness={0.25}
          metalness={0.9}
        />
      </mesh>
      {/* anchor arms / flukes */}
      {[-0.55, 0.55].map((sx) => (
        <mesh
          key={sx}
          position={[sx * 0.75, -0.3, 0]}
          rotation={[0, 0, sx * 0.9]}
        >
          <boxGeometry args={[1.1, 0.18, 0.5]} />
          <meshStandardMaterial
            color="#6e6e6e"
            emissive="#3f3f3f"
            emissiveIntensity={0.3}
            roughness={0.3}
            metalness={0.92}
          />
        </mesh>
      ))}
      {/* ring at top */}
      <mesh position={[0, 1.55, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.16, 0.28, 24]} />
        <meshStandardMaterial
          color="#8a8a8a"
          emissive="#5a5a5a"
          emissiveIntensity={0.4}
          roughness={0.25}
          metalness={0.95}
        />
      </mesh>

      {/* glowing cable snagged by the anchor */}
      <mesh position={[0, -0.3, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.05, 0.05, 3.4, 12]} />
        <meshStandardMaterial
          color="#111"
          emissive={palette.accent2}
          emissiveIntensity={1.4}
          roughness={0.1}
          metalness={0.05}
        />
      </mesh>
      {Array.from({length: 6}).map((_, i) => {
        const z = -1.7 + i * (3.4 / 5);
        return (
          <mesh key={i} position={[0, -0.3, z]} rotation={[Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.05, 0.15, 20]} />
            <meshBasicMaterial
              color={palette.accent2}
              transparent
              opacity={0.9 + 0.1 * Math.sin(t * 3 + i)}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      <pointLight
        position={[0, 1.55, 0]}
        intensity={22 * descend}
        distance={9}
        decay={2}
        color={palette.accent2}
      />
    </group>
  );
};

/* ────────────────────────────── LASER BEAM ────────────────────────────── */
/**
 * High-speed glowing laser pulse bouncing inside a transparent glass tube
 * (total internal reflection visual).
 */
const LaserBeam: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  const tubeLen = 7;
  // laser bounces back and forth inside the tube
  const laserZ = Math.abs(((t * 3.5) % (tubeLen * 2)) - tubeLen);

  return (
    <group position={[0, 1.6, 0]}>
      {/* transparent glass tube */}
      <mesh position={[0, 0, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.22, 0.22, tubeLen, 20]} />
        <meshStandardMaterial
          color="#e3f2ff"
          emissive="#b8d4ff"
          emissiveIntensity={0.4}
          roughness={0.02}
          metalness={0.05}
          transparent
          opacity={0.55}
        />
      </mesh>
      {/* end caps */}
      {[-tubeLen / 2, tubeLen / 2].map((z) => (
        <mesh key={z} position={[0, 0, z]} rotation={[Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.18, 0.26, 24]} />
          <meshBasicMaterial
            color="#cfdef6"
            transparent
            opacity={0.9}
            toneMapped={false}
          />
        </mesh>
      ))}

      {/* total internal reflection: laser pulse bouncing */}
      <mesh position={[0, 0, laserZ]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.07, 0.07, 0.6, 12]} />
        <meshBasicMaterial
          color="#ff2a6d"
          toneMapped={false}
          opacity={0.95}
        />
      </mesh>
      {/* glow trail behind the pulse */}
      <mesh position={[0, 0, laserZ]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.11, 0.11, 1.4, 12]} />
        <meshBasicMaterial
          color="#ff2a6d"
          transparent
          opacity={0.35}
          toneMapped={false}
        />
      </mesh>

      {/* reflection sparkles at the bounce points */}
      {[0, 1].map((side) => {
        const z = side === 0 ? -tubeLen / 2 : tubeLen / 2;
        return (
          <mesh key={side} position={[0, 0, z]} rotation={[Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.22, 0.4, 24]} />
            <meshBasicMaterial
              color="#ff2a6d"
              transparent
              opacity={0.5 + 0.4 * Math.sin(t * 6 + side)}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      <pointLight
        position={[0, 0, laserZ]}
        intensity={45 * pulse}
        distance={7}
        decay={2}
        color="#ff2a6d"
      />
    </group>
  );
};

/* ────────────────────────────── GARDEN HOSE ────────────────────────────── */
/**
 * Flexible curved 3D tube bending/snapping under tension.
 */
const GardenHose: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const snap = useBeat(localFrame, 10);
  // tension cycles: straight -> bent -> snapped back
  const tension = Math.sin(t * 1.3) * 0.9;

  const points = [];
  const segments = 14;
  for (let i = 0; i <= segments; i++) {
    const u = i / segments;
    const x = Math.sin(u * Math.PI * 1.6 + tension * 0.9) * 1.4;
    const y = 0;
    const z = (u - 0.5) * 5;
    points.push(new THREE.Vector3(x, y, z));
  }
  const curve = new THREE.CatmullRomCurve3(points);

  return (
    <group position={[0, 1.3, 0]}>
      {/* ground */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <planeGeometry args={[16, 16]} />
        <meshStandardMaterial color={palette.floor} roughness={0.9} metalness={0.1} />
      </mesh>

      {/* the hose tube following the curve */}
      <mesh>
        <tubeGeometry args={[curve, 16, 0.13, 12, false]} />
        <meshStandardMaterial
          color="#2e5a1e"
          emissive="#1a3a10"
          emissiveIntensity={0.5}
          roughness={0.35}
          metalness={0.15}
        />
      </mesh>
      {/* inner glow showing water pressure */}
      <mesh>
        <tubeGeometry args={[curve, 16, 0.07, 8, false]} />
        <meshBasicMaterial
          color={palette.glow}
          transparent
          opacity={0.7 + 0.3 * snap}
          toneMapped={false}
        />
      </mesh>

      {/* kink point where it snaps */}
      <mesh position={[Math.sin(tension * 0.9) * 1.4, 0, 0]}>
        <sphereGeometry args={[0.28, 16, 12]} />
        <meshStandardMaterial
          color={accent}
          emissive={accent}
          emissiveIntensity={1.8 * snap}
          roughness={0.2}
          metalness={0.8}
        />
      </mesh>

      <pointLight
        position={[Math.sin(tension * 0.9) * 1.4, 0.4, 0]}
        intensity={20 * snap}
        distance={6}
        decay={2}
        color={palette.accent2}
      />
    </group>
  );
};

/* ────────────────────────────── FRIDGE DOOR ────────────────────────────── */
/**
 * 3D fridge door swinging open with the interior light snapping on,
 * revealing shelves.
 */
const FridgeDoor: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const open = useBeat(localFrame, 6);
  const swing = interpolate(open, [0, 1], [0, 1.9]);
  const light = interpolate(open, [0, 1], [0.05, 3.2]);

  return (
    <group position={[0, 1.5, 0]}>
      {/* fridge body */}
      <mesh position={[0, 1.0, 0]}>
        <boxGeometry args={[2.2, 2.2, 0.7]} />
        <meshStandardMaterial
          color="#2a2a35"
          emissive="#1f1f28"
          emissiveIntensity={0.3}
          roughness={0.3}
          metalness={0.85}
        />
      </mesh>
      {/* door, hinged on the left */}
      <group position={[-1.05, 0, 0]} rotation={[0, swing, 0]}>
        <mesh position={[1.05, 0, 0]}>
          <boxGeometry args={[2.0, 2.0, 0.14]} />
          <meshStandardMaterial
            color="#2a2a35"
            emissive="#1f1f28"
            emissiveIntensity={0.3}
            roughness={0.3}
            metalness={0.85}
          />
        </mesh>
        <mesh position={[1.85, 0, 0.12]}>
          <sphereGeometry args={[0.1, 14, 10]} />
          <meshStandardMaterial color={palette.accent2} roughness={0.2} metalness={0.9} />
        </mesh>
      </group>
      {/* interior light + shelves */}
      <group position={[0.55, 0, 0.45]} rotation={[0, swing, 0]}>
        <pointLight
          position={[0, 0.3, 0]}
          intensity={light}
          distance={5}
          decay={2}
          color="#fdf6e3"
        />
        <mesh position={[0, 0.55, 0.02]}>
          <boxGeometry args={[1.4, 0.05, 0.5]} />
          <meshStandardMaterial color="#e3f2ff" emissive="#e3f2ff" emissiveIntensity={1.2} toneMapped={false} />
        </mesh>
        <mesh position={[0, -0.35, 0.02]}>
          <boxGeometry args={[1.4, 0.05, 0.5]} />
          <meshStandardMaterial color="#e3f2ff" emissive="#e3f2ff" emissiveIntensity={1.2} toneMapped={false} />
        </mesh>
      </group>
    </group>
  );
};

/* ────────────────────────────── MECHANICAL SWITCH ────────────────────────────── */
/**
 * 3D toggle switch: a lever snaps down, completing a glowing circuit.
 */
const MechanicalSwitch: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;

  const clickCycle = (t * 1.7) % 3;
  const down = clickCycle < 0.5
    ? interpolate(clickCycle, [0, 0.12, 0.42], [0, 1, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})
    : interpolate(clickCycle, [0.42, 0.7], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const leverAngle = interpolate(down, [0, 1], [-0.6, 0.6]);
  const on = down > 0.5;

  const pulseT = (t * 1.0) % 1;

  return (
    <group position={[0, 1.4, 0]}>
      {/* base plate */}
      <mesh position={[0, 0.12, 0]}>
        <boxGeometry args={[3.2, 0.24, 1.8]} />
        <meshStandardMaterial color={palette.floor} roughness={0.45} metalness={0.55} />
      </mesh>
      {/* lever pivot */}
      <mesh position={[0, 0.3, 0]}>
        <cylinderGeometry args={[0.16, 0.2, 0.24, 16]} />
        <meshStandardMaterial color={palette.dim} roughness={0.4} metalness={0.7} />
      </mesh>
      {/* lever arm */}
      <group rotation={[leverAngle, 0, 0]}>
        <mesh position={[0, 0.62, 0]}>
          <capsuleGeometry args={[0.07, 0.9, 5, 12]} />
          <meshStandardMaterial color={palette.dim} roughness={0.35} metalness={0.75} />
        </mesh>
        <mesh position={[0, 1.12, 0]}>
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
      {/* circuit path with travelling energy */}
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
      {on ? (
        <mesh position={[-1.45 + pulseT * 2.9, 0.28, 0.72]}>
          <sphereGeometry args={[0.11, 14, 10]} />
          <meshBasicMaterial color={palette.glow} toneMapped={false} />
        </mesh>
      ) : null}
      {/* indicator bulb */}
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
        <pointLight position={[0, 0, 0.4]} intensity={on ? 45 : 0} distance={9} decay={2} color={palette.accent2} />
      </group>
    </group>
  );
};

/* ────────────────────────────── BRAIN WAVES ────────────────────────────── */
/**
 * 3D human brain with pulsing neural wave activity radiating outward.
 */
const BrainWaves: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  const lobes: [number, number, number, number][] = [
    [0, 0.35, 0, 0.62], [-0.45, 0.05, 0.2, 0.5], [0.45, 0.08, 0.16, 0.48],
    [-0.2, -0.42, -0.1, 0.44], [0.22, -0.4, 0.08, 0.42], [0, 0.05, -0.45, 0.46],
  ];

  const wavePhase = (t * 2.4) % (Math.PI * 2);

  return (
    <group position={[0, 1.7, 0]} scale={interpolate(pulse, [0, 1], [0.55, 1])}>
      {lobes.map(([x, y, z, r], i) => {
        const lobePulse = 1 + 0.25 * Math.sin(wavePhase + i * 1.3);
        return (
          <mesh key={i} position={[x, y, z]} scale={lobePulse}>
            <sphereGeometry args={[r, 22, 16]} />
            <meshStandardMaterial
              color={palette.floor}
              emissive={i % 2 === 0 ? accent : palette.accent2}
              emissiveIntensity={0.7 * tuning.emissiveBoost * lobePulse}
              roughness={0.38}
              metalness={0.35}
            />
          </mesh>
        );
      })}
      {/* neural wave rings radiating from center */}
      {[0, 1, 2].map((i) => {
        const wave = (t * 1.6 + i * 1.1) % 2.2;
        return (
          <mesh
            key={i}
            position={[0, 0.35, 0]}
            rotation={[Math.PI / 2, 0, 0]}
            scale={1 + wave * 0.9}
          >
            <ringGeometry args={[0.5 + i * 0.4, 0.6 + i * 0.4, 48]} />
            <meshBasicMaterial
              color={i % 2 === 0 ? accent : palette.glow}
              transparent
              opacity={0.8 * (1 - wave / 2.2)}
              toneMapped={false}
            />
          </mesh>
        );
      })}
      <pointLight intensity={30 * pulse} distance={11} decay={2} color={accent} />
    </group>
  );
};

/* ────────────────────────────── CAR WINDSHIELD ────────────────────────────── */
/**
 * 3D car front: hood + windshield glass with a sweeping light streak
 * (rain-clear / headlight beam) across the glass.
 */
const CarWindshield: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  const sweep = (t * 1.5) % 2.4; // wiper / beam sweeps across glass

  return (
    <group position={[0, 1.5, 0]} scale={interpolate(pulse, [0, 1], [0.6, 1])}>
      {/* car body / hood */}
      <mesh position={[0, 0.25, 0]}>
        <boxGeometry args={[2.6, 0.7, 1.6]} />
        <meshStandardMaterial
          color="#242a35"
          emissive="#161b22"
          emissiveIntensity={0.3}
          roughness={0.28}
          metalness={0.9}
        />
      </mesh>
      {/* windshield glass */}
      <mesh position={[0, 0.85, 0.65]} rotation={[0.25, 0, 0]}>
        <boxGeometry args={[2.2, 1.1, 0.06]} />
        <meshStandardMaterial
          color="#e8f4ff"
          emissive="#b8d4ff"
          emissiveIntensity={0.5}
          roughness={0.05}
          metalness={0.1}
          transparent
          opacity={0.75}
        />
      </mesh>
      {/* sweeping light streak across the glass */}
      <mesh
        position={[interpolate(sweep, [0, 2.4], [-1.1, 1.1]), 0.85, 0.68]}
        rotation={[0.25, 0, 0]}
      >
        <boxGeometry args={[0.7, 0.14, 0.04]} />
        <meshBasicMaterial
          color="#ffffff"
          toneMapped={false}
          opacity={0.95}
        />
      </mesh>
      {/* headlight */}
      {[-0.85, 0.85].map((sx) => (
        <mesh key={sx} position={[sx * 1.1, 0.05, -0.85]}>
          <sphereGeometry args={[0.17, 16, 12]} />
          <meshStandardMaterial
            color="#fff3d4"
            emissive="#fff3d4"
            emissiveIntensity={2.2 * tuning.emissiveBoost}
            roughness={0.1}
            metalness={0.05}
          />
        </mesh>
      ))}
      <pointLight position={[0, 0.85, 1.2]} intensity={35 * pulse} distance={8} decay={2} color={palette.glow} />
    </group>
  );
};

/* ────────────────────────────── BAR CHART ────────────────────────────── */
/**
 * 3D animated bar chart with rising bars and glowing value markers.
 */
const BarChart: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;

  const heights = [1.2, 1.9, 1.4, 2.6, 2.05, 2.9];

  return (
    <group position={[0, 1.4, 0]}>
      <mesh position={[0, 0.06, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[6.4, 4.2]} />
        <meshStandardMaterial color={palette.floor} roughness={0.8} metalness={0.2} />
      </mesh>
      {heights.map((h, i) => {
        const grow = spring({
          frame: Math.max(0, localFrame - i * 4),
          fps,
          config: {damping: 14, mass: 0.7, stiffness: 140},
        });
        const hh = interpolate(grow, [0, 1], [0.05, h]);
        return (
          <group key={i} position={[-1.5 + i * 0.6, 0, 0]}>
            <mesh position={[0, hh / 2, 0]}>
              <boxGeometry args={[0.42, hh, 0.42]} />
              <meshStandardMaterial
                color={palette.floor}
                emissive={palette.accents[i % palette.accents.length]}
                emissiveIntensity={0.75 * tuning.emissiveBoost}
                roughness={0.3}
                metalness={0.55}
              />
            </mesh>
            <mesh position={[0, hh + 0.05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
              <planeGeometry args={[0.38, 0.38]} />
              <meshBasicMaterial
                color={palette.accents[i % palette.accents.length]}
                transparent
                opacity={0.95}
                toneMapped={false}
              />
            </mesh>
            <pointLight position={[0, hh + 0.4, 0]} intensity={6} distance={3.2} decay={2} color={accent} />
          </group>
        );
      })}
    </group>
  );
};

/* ────────────────────────────── SPLIT PEDESTALS ────────────────────────────── */
/**
 * Two floating 3D pedestals with a glowing energy gap between them —
 * for before/after, myth/fact, or split-topic visuals.
 */
const SplitPedestals: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  const Pedestal: React.FC<{x: number; color: string; delay: number}> = ({
    x,
    color,
    delay,
  }) => (
    <group
      position={[x, 1.4 + Math.sin(t * 1.1 + x) * 0.08, 0]}
      scale={interpolate(useBeat(localFrame, delay), [0, 1], [0.7, 1])}
    >
      <mesh position={[0, -0.7, 0]}>
        <cylinderGeometry args={[1.2, 1.35, 1.4, 40]} />
        <meshStandardMaterial color={palette.floor} roughness={0.42} metalness={0.5} />
      </mesh>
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
      <mesh position={[0, 0.13, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[1.05, 1.34, 48]} />
        <meshBasicMaterial color={color} transparent opacity={0.65} toneMapped={false} side={2} />
      </mesh>
      <pointLight position={[0, 1.4, 0]} intensity={18} distance={6} decay={2} color={color} />
    </group>
  );

  return (
    <group>
      <Pedestal x={-2.0} color={palette.accent2} delay={0} />
      <Pedestal x={2.0} color={accent} delay={8} />
      {/* connecting energy arc */}
      <mesh position={[0, 2.2, 0]} rotation={[0, 0, Math.PI / 2]}>
        <torusGeometry args={[2.0, 0.03, 8, 64, Math.PI]} />
        <meshBasicMaterial
          color={accent}
          transparent
          opacity={0.4 + 0.25 * Math.sin(t * tuning.pulseSpeed * 2)}
          toneMapped={false}
        />
      </mesh>
      {Array.from({length: 12}).map((_, i) => {
        const p = (t * 0.5 + i / 12) % 1;
        return (
          <mesh key={i} position={[-2 + p * 4, 2.1 + Math.sin(p * Math.PI) * 1, 0]}>
            <sphereGeometry args={[0.07, 12, 10]} />
            <meshBasicMaterial color={i % 2 === 0 ? palette.accent2 : accent} transparent opacity={0.85} toneMapped={false} />
          </mesh>
        );
      })}
    </group>
  );
};

/* ────────────────────────────── WALKING CHARACTER ────────────────────────────── */
/**
 * Stylized 3D humanoid walking a lit road — reserved ONLY for human
 * habit / walking lines (max 1-2 times per video).
 */
const WalkingCharacter: React.FC<Props> = ({
  palette,
  accent,
  localFrame,
  mood,
  seed,
}) => {
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const walkPhase = localFrame * 0.24;
  const scroll = (t * 7.2) % 4.2;

  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]}>
        <planeGeometry args={[7.2, 25]} />
        <meshStandardMaterial color={palette.floor} roughness={0.85} metalness={0.2} />
      </mesh>
      {[-3.5, 3.5].map((x) => (
        <mesh key={x} position={[x, 0.045, 0]}>
          <boxGeometry args={[0.12, 0.02, 25]} />
          <meshStandardMaterial
            color={accent}
            emissive={accent}
            emissiveIntensity={1.1 * tuning.emissiveBoost}
            toneMapped={false}
          />
        </mesh>
      ))}
      {Array.from({length: 8}).map((_, i) => {
        const z = ((i * 4.2 + scroll + 25) % 25) - 12.5;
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
      <group
        position={[0, 0.05, 0]}
        rotation={[0, Math.sin(t * 0.5) * 0.12, 0]}
      >
        <Humanoid
          palette={palette}
          accent={accent}
          phase={walkPhase}
          walk={1}
          seed={seed}
        />
      </group>
    </group>
  );
};

/* ────────────────────────────── DISPATCH ────────────────────────────── */
export const TopicScenes: React.FC<Props> = (props) => {
  switch (props.objectType) {
    case 'undersea_cable':
      return <UnderseaCable {...props} />;
    case 'ocean_globe':
      return <OceanGlobe {...props} />;
    case 'shark_ocean':
      return <SharkOcean {...props} />;
    case 'ship_anchor':
      return <ShipAnchor {...props} />;
    case 'laser_beam':
      return <LaserBeam {...props} />;
    case 'garden_hose':
      return <GardenHose {...props} />;
    case 'fridge_door':
      return <FridgeDoor {...props} />;
    case 'mechanical_switch':
      return <MechanicalSwitch {...props} />;
    case 'brain_waves':
      return <BrainWaves {...props} />;
    case 'car_windshield':
      return <CarWindshield {...props} />;
    case 'bar_chart':
      return <BarChart {...props} />;
    case 'split_pedestals':
      return <SplitPedestals {...props} />;
    case 'walking_character':
      return <WalkingCharacter {...props} />;
    default:
      return null;
  }
};
