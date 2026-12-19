import React, {useMemo, useRef} from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';
import type {
  ActionAnimation,
  AssetConcept,
  CustomDynamicScene,
  PrimitiveDef,
} from '../types';

type Props = {
  palette: ThemePalette;
  accent: string;
  localFrame: number;
  sceneDurationFrames: number;
  mood: string;
  seed: number;
  scene: CustomDynamicScene;
};

const PRIMITIVE_MIN = 3;
const PRIMITIVE_MAX = 7;

const useBeat = (localFrame: number, offset = 0) => {
  const {fps} = useVideoConfig();
  return spring({
    frame: Math.max(0, localFrame - offset),
    fps,
    config: {damping: 13, mass: 0.7, stiffness: 150},
  });
};

/** Build a single primitive mesh from its schema definition. */
const Primitive: React.FC<{
  def: PrimitiveDef;
  accent: string;
  t: number;
  pulse: number;
  action: ActionAnimation;
  index: number;
}> = ({def, accent, t, pulse, action, index}) => {
  const {kind, position = [0, 0, 0], rotation = [0, 0, 0], scale = [1, 1, 1]} = def;
  const color = def.color ?? accent;
  const emissive = def.emissive ?? accent;
  const emissiveIntensity = def.emissiveIntensity ?? 1.2;
  const opacity = def.opacity ?? 1;

  const makeGeometry = (): React.ReactElement => {
    switch (kind) {
      case 'box':
        return <boxGeometry args={[def.width ?? 1, def.height ?? 1, def.length ?? 1]} />;
      case 'sphere':
        return <sphereGeometry args={[def.radius ?? 0.7, def.segments ?? 24, def.segments ?? 16]} />;
      case 'cylinder':
        return <cylinderGeometry args={[def.radius ?? 0.4, def.radius ?? 0.4, def.height ?? 1.6, def.segments ?? 20]} />;
      case 'torus':
        return <torusGeometry args={[def.radius ?? 0.7, def.tube ?? 0.1, def.segments ?? 16, def.segments ?? 32]} />;
      case 'cone':
        return <coneGeometry args={[def.radius ?? 0.5, def.height ?? 1, def.segments ?? 20]} />;
      case 'ring':
        return <ringGeometry args={[def.radius ?? 0.6, def.tube ?? 0.18, def.segments ?? 24]} />;
      case 'tube_arc':
        return <torusGeometry args={[def.radius ?? 1.2, def.tube ?? 0.08, def.segments ?? 16, def.segments ?? 32, def.arc ?? Math.PI]} />;
      case 'arrow':
        return <cylinderGeometry args={[0.12, 0.12, 1, 10]} />;
      case 'particle_stream':
        return <sphereGeometry args={[0.08, 12, 8]} />;
      case 'wave_plane':
        return <planeGeometry args={[2.4, 1.2, 24, 16]} />;
      default:
        return <boxGeometry args={[1, 1, 1]} />;
    }
  };

  const useBasic = kind === 'wave_plane' || kind === 'ring' || kind === 'tube_arc';

  return (
    <mesh
      key={index}
      position={position}
      rotation={rotation}
      scale={scale}
    >
      {makeGeometry()}
      {!useBasic ? (
        <meshStandardMaterial
          color={color}
          emissive={emissive}
          emissiveIntensity={emissiveIntensity * pulse}
          roughness={0.25}
          metalness={0.55}
          transparent={opacity < 1}
          opacity={opacity}
        />
      ) : (
        <meshBasicMaterial
          color={color}
          transparent
          opacity={opacity}
          toneMapped={false}
        />
      )}
    </mesh>
  );
};

/** A custom 3D asset concept (beyond basic primitives) decided by NIM.
 * Builds complex assemblies: gear_mechanism, circuit_board, brain_section,
 * liquid_tank, cable_cross_section, engine_piston, atom_model, door_lock,
 * heart_rate, data_stream. */
const CustomAsset: React.FC<{
  concept: AssetConcept;
  accent: string;
  palette: ThemePalette;
  t: number;
  pulse: number;
  action: ActionAnimation;
}> = ({concept, accent, palette, t, pulse, action}) => {
  const glowMat = (color: string, intensity: number) => (
    <meshBasicMaterial
      color={color}
      transparent
      toneMapped={false}
      opacity={0.9}
    />
  );
  const stdMat = (color: string, emissive: string, intensity: number) => (
    <meshStandardMaterial
      color={color}
      emissive={emissive}
      emissiveIntensity={intensity * pulse}
      roughness={0.3}
      metalness={0.55}
    />
  );

  switch (concept) {
    case 'gear_mechanism': {
      // Three interlocking gears of different sizes
      const gear = (r: number, teeth: number, speed: number, color: string, x: number, z: number) => (
        <group key={r} position={[x, 0, z]} rotation={[0, 0, t * speed]}>
          <mesh>
            <cylinderGeometry args={[r, r, 0.4, 32]} />
            {stdMat(color, accent, 1.2)}
          </mesh>
          <mesh rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[r * 0.65, r * 0.09, 8, 32]} />
            {stdMat(color, accent, 1.0)}
          </mesh>
          {Array.from({length: teeth}).map((_, i) => {
            const a = (i / teeth) * Math.PI * 2;
            return (
              <mesh key={i} position={[Math.cos(a) * (r + r * 0.13), 0, Math.sin(a) * (r + r * 0.13)]} rotation={[0, -a, 0]}>
                <boxGeometry args={[r * 0.22, 0.42, r * 0.25]} />
                {stdMat(color, accent, 1.1)}
              </mesh>
            );
          })}
        </group>
      );
      return (
        <group>
          {gear(0.85, 14, 1.4, '#3a3a3a', -1.1, 0)}
          {gear(0.62, 10, -2.1, palette.accent2, 1.05, 0.25)}
          {gear(0.45, 8, 3.2, accent, 0.1, 0.9)}
        </group>
      );
    }
    case 'circuit_board': {
      // Circuit traces with glowing nodes
      return (
        <group>
          <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
            <planeGeometry args={[3.4, 3.4]} />
            <meshStandardMaterial color="#111520" emissive="#1f2430" emissiveIntensity={0.4} roughness={0.5} metalness={0.3} />
          </mesh>
          {/* traces */}
          {[-1.1, 0, 1.1].map((x) => (
            <mesh key={x} position={[x, 0.03, 0]} rotation={[Math.PI / 2, 0, 0]}>
              <boxGeometry args={[0.05, 2.6, 0.05]} />
              <meshBasicMaterial color={accent} toneMapped={false} opacity={0.7} />
            </mesh>
          ))}
          {[0, 1, 2, 3].map((i) => {
            const a = (i / 4) * Math.PI * 2;
            return (
              <mesh key={i} position={[Math.cos(a) * 1.3, 0.04, Math.sin(a) * 1.3]}>
                <sphereGeometry args={[0.14, 16, 12]} />
                <meshBasicMaterial color={accent} toneMapped={false} opacity={0.95} />
              </mesh>
            );
          })}
          <pointLight intensity={40 * pulse} distance={6} decay={2} color={accent} />
        </group>
      );
    }
    case 'brain_section': {
      // Cross-section brain with lobes and neural filaments
      const lobes = [
        [0, 0.3, 0, 0.7], [-0.55, 0.05, 0.25, 0.55], [0.55, 0.08, 0.2, 0.52],
        [-0.3, -0.45, -0.1, 0.48], [0.32, -0.42, 0.05, 0.46], [0, 0.05, -0.55, 0.5],
      ];
      return (
        <group position={[0, 0.2, 0]}>
          {lobes.map(([x, y, z, r], i) => (
            <mesh key={i} position={[x, y, z]}>
              <sphereGeometry args={[r, 24, 18]} />
              {stdMat(palette.floor, i % 2 === 0 ? accent : palette.accent2, 0.8)}
            </mesh>
          ))}
          {/* neural filaments */}
          {Array.from({length: 6}).map((_, i) => {
            const a = (i / 6) * Math.PI * 2 + t * 0.5;
            return (
              <mesh key={i} position={[Math.cos(a) * 1.1, Math.sin(a * 1.2) * 0.4, Math.sin(a) * 1.1]}>
                <sphereGeometry args={[0.1, 12, 10]} />
                <meshBasicMaterial color={palette.glow} toneMapped={false} opacity={0.8} />
              </mesh>
            );
          })}
          <pointLight intensity={30 * pulse} distance={8} decay={2} color={accent} />
        </group>
      );
    }
    case 'liquid_tank': {
      // Tank container with liquid level and bubbles
      return (
        <group>
          <mesh position={[0, 0, 0]}>
            <boxGeometry args={[2.2, 0.1, 2.2]} />
            {stdMat('#2a2a35', accent, 0.6)}
          </mesh>
          {[-1.05, 1.05].map((x) => (
            <mesh key={x} position={[x, 0, 0]} rotation={[0, 0, 0]}>
              <boxGeometry args={[0.1, 1.6, 0.1]} />
              {stdMat('#3a3a3a', accent, 0.5)}
            </mesh>
          ))}
          {/* liquid */}
          <mesh position={[0, 0.3, 0]}>
            <boxGeometry args={[1.9, 0.6, 1.9]} />
            <meshStandardMaterial
              color={accent}
              emissive={accent}
              emissiveIntensity={1.4}
              roughness={0.15}
              metalness={0.1}
              transparent
              opacity={0.85}
            />
          </mesh>
          {/* bubbles */}
          {Array.from({length: 5}).map((_, i) => {
            const bx = (Math.sin(t * 2 + i) * 0.5);
            const by = ((t * 1.5 + i * 0.7) % 1.2);
            return (
              <mesh key={i} position={[bx, by, 0]}>
                <sphereGeometry args={[0.07, 10, 8]} />
                <meshBasicMaterial color="#ffffff" transparent opacity={0.7} toneMapped={false} />
              </mesh>
            );
          })}
          <pointLight intensity={35 * pulse} distance={7} decay={2} color={accent} />
        </group>
      );
    }
    case 'cable_cross_section': {
      // Multi-layered cable: armor, copper, glass core
      return (
        <group rotation={[Math.PI / 2, 0, 0]}>
          {/* outer armor */}
          <mesh>
            <cylinderGeometry args={[0.85, 0.85, 0.4, 32]} />
            <meshStandardMaterial color="#1a1f2e" emissive="#2a334a" emissiveIntensity={0.4} roughness={0.4} metalness={0.85} />
          </mesh>
          {/* copper */}
          <mesh>
            <cylinderGeometry args={[0.6, 0.6, 0.42, 32]} />
            <meshStandardMaterial color="#b87333" emissive="#7a4a15" emissiveIntensity={0.9} roughness={0.3} metalness={0.9} />
          </mesh>
          {/* glass core */}
          <mesh>
            <cylinderGeometry args={[0.32, 0.32, 0.44, 24]} />
            <meshStandardMaterial
              color="#e0f7ff"
              emissive={palette.glow}
              emissiveIntensity={1.8}
              roughness={0.05}
              metalness={0.1}
              transparent
              opacity={0.9}
            />
          </mesh>
          {/* segments */}
          {Array.from({length: 8}).map((_, i) => {
            const z = -0.2 + i * (0.4 / 7);
            return (
              <mesh key={i} position={[0, 0, z]} rotation={[Math.PI / 2, 0, 0]}>
                <ringGeometry args={[0.55, 0.9, 32]} />
                <meshBasicMaterial color={palette.accent2} transparent opacity={0.85} toneMapped={false} />
              </mesh>
            );
          })}
          <pointLight intensity={45 * pulse} distance={6} decay={2} color={palette.glow} />
        </group>
      );
    }
    case 'engine_piston': {
      // Piston inside cylinder with connecting rod
      return (
        <group>
          <mesh position={[0, 0, 0]}>
            <cylinderGeometry args={[0.9, 0.9, 1.8, 32]} />
            {stdMat('#2a2a35', accent, 0.6)}
          </mesh>
          <mesh position={[0, -0.9 + pulse * 0.6, 0]}>
            <cylinderGeometry args={[0.5, 0.5, 0.9, 24]} />
            {stdMat(accent, accent, 1.3)}
          </mesh>
          <mesh position={[0, -0.4 + pulse * 0.6, 0]}>
            <boxGeometry args={[0.35, 0.08, 0.35]} />
            {stdMat('#4a4a4a', accent, 0.5)}
          </mesh>
          <pointLight position={[0, -0.5, 0]} intensity={40 * pulse} distance={6} decay={2} color={accent} />
        </group>
      );
    }
    case 'atom_model': {
      // Nucleus with orbiting electrons on elliptical paths
      return (
        <group>
          <mesh position={[0, 0, 0]}>
            <sphereGeometry args={[0.35, 24, 18]} />
            {stdMat(accent, accent, 1.6)}
          </mesh>
          {/* orbit rings */}
          {[1.1, 1.6, 2.1].map((r, i) => (
            <mesh key={i} rotation={[Math.PI / 2, 0, 0]}>
              <torusGeometry args={[r, 0.02, 12, 64]} />
              <meshBasicMaterial color={i % 2 === 0 ? accent : palette.accent2} transparent opacity={0.4} toneMapped={false} />
            </mesh>
          ))}
          {/* electrons */}
          {Array.from({length: 3}).map((_, i) => {
            const r = [1.1, 1.6, 2.1][i];
            const speed = [1.2, -0.9, 1.5][i];
            const a = t * speed + i * 2.1;
            return (
              <mesh key={i} position={[Math.cos(a) * r, Math.sin(a * 0.7) * 0.25, Math.sin(a) * r]}>
                <sphereGeometry args={[0.12, 12, 10]} />
                <meshBasicMaterial color="#ffffff" toneMapped={false} opacity={0.95} />
              </mesh>
            );
          })}
          <pointLight intensity={50 * pulse} distance={7} decay={2} color={accent} />
        </group>
      );
    }
    case 'door_lock': {
      // Door frame with lock and keyhole
      return (
        <group>
          <mesh position={[0, 1.0, 0]}>
            <boxGeometry args={[2.4, 2.4, 0.5]} />
            {stdMat('#2a2a35', accent, 0.5)}
          </mesh>
          <mesh position={[0.85, 0, 0.26]}>
            <boxGeometry args={[0.7, 1.1, 0.1]} />
            {stdMat('#4a4a4a', accent, 0.6)}
          </mesh>
          <mesh position={[0.85, 0, 0.31]}>
            <cylinderGeometry args={[0.14, 0.14, 0.1, 24]} />
            {stdMat(accent, accent, 1.5)}
          </mesh>
          <mesh position={[0.85, -0.35, 0.31]}>
            <boxGeometry args={[0.06, 0.18, 0.02]} />
            <meshStandardMaterial color="#1a1f2e" roughness={0.8} metalness={0.2} />
          </mesh>
          <pointLight position={[0.85, 0, 0.6]} intensity={35 * pulse} distance={6} decay={2} color={palette.accent2} />
        </group>
      );
    }
    case 'heart_rate': {
      // Heart shape with pulse line
      return (
        <group position={[0, 0.1, 0]}>
          <mesh>
            <sphereGeometry args={[0.5, 24, 16]} />
            <meshStandardMaterial color={palette.floor} emissive={accent} emissiveIntensity={1.2} roughness={0.3} metalness={0.4} />
          </mesh>
          <mesh position={[0, 0.35, 0]} scale={[1, 0.85, 1]}>
            <sphereGeometry args={[0.5, 24, 16]} />
            <meshStandardMaterial color={palette.floor} emissive={accent} emissiveIntensity={1.2} roughness={0.3} metalness={0.4} />
          </mesh>
          <mesh position={[0, -0.55, 0]} rotation={[0, 0, Math.PI / 2]}>
            <torusGeometry args={[0.25, 0.05, 8, 32]} />
            {stdMat(accent, accent, 1.4)}
          </mesh>
          <pointLight intensity={55 * pulse} distance={8} decay={2} color={accent} />
        </group>
      );
    }
    case 'data_stream': {
      // Flowing data particles in a tube
      return (
        <group>
          <mesh rotation={[Math.PI / 2, 0, 0]}>
            <cylinderGeometry args={[0.35, 0.35, 2.2, 24]} />
            <meshStandardMaterial
              color="#111827"
              emissive="#1f2937"
              emissiveIntensity={0.4}
              roughness={0.5}
              metalness={0.3}
              transparent
              opacity={0.6}
            />
          </mesh>
          {Array.from({length: 6}).map((_, i) => {
            const p = ((t * 2.2 + i * 0.17) % 1);
            return (
              <mesh key={i} position={[0, 0, -1.1 + p * 2.2]}>
                <sphereGeometry args={[0.09, 14, 12]} />
                <meshBasicMaterial color={accent} toneMapped={false} opacity={0.95} />
              </mesh>
            );
          })}
          <pointLight intensity={45 * pulse} distance={7} decay={2} color={accent} />
        </group>
      );
    }
    default:
      return null;
  }
};
const ActionDriver: React.FC<{
  action: ActionAnimation;
  localFrame: number;
  fps: number;
  mood: string;
  accent: string;
  children: React.ReactNode;
}> = ({action, localFrame, fps, mood, accent, children}) => {
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;
  const pulse = useBeat(localFrame);

  let rotX = 0;
  let rotY = 0;
  let rotZ = 0;
  let posX = 0;
  let posY = 0;
  let posZ = 0;
  let sx = 1;
  let sy = 1;
  let sz = 1;
  let opacity = 1;

  switch (action) {
    case 'swing_door': {
      const open = interpolate(pulse, [0, 1], [0, 1.7]);
      rotY = open;
      break;
    }
    case 'piston_press': {
      const press = interpolate(pulse, [0, 1], [0, -1.0]);
      posY = press;
      break;
    }
    case 'shatter_burst': {
      const burst = interpolate(pulse, [0, 1], [0, 1]);
      sx = sy = sz = 1 + 2.5 * burst;
      break;
    }
    case 'collide_impact': {
      const slam = interpolate(pulse, [0, 1], [0, -1.6]);
      posY = slam;
      break;
    }
    case 'zoom_cutaway': {
      opacity = interpolate(pulse, [0, 1], [1, 0.12]);
      break;
    }
    case 'pulse_wave': {
      const ring = (t * 1.8) % 2.2;
      sx = sy = sz = 1 + ring * 1.8;
      opacity = Math.max(0, 1 - ring / 2.2);
      break;
    }
    case 'liquid_flow':
    case 'flow_particles': {
      const flow = ((t * 2) % 1);
      posZ = flow * 2.2;
      break;
    }
    case 'orbit_spin': {
      rotY = t * tuning.pulseSpeed * 2.2;
      break;
    }
    case 'float': {
      posY = Math.sin(t * tuning.pulseSpeed * 2.6) * 0.2;
      break;
    }
    default:
      rotY = t * 0.4;
  }

  return (
    <group
      rotation={[rotX, rotY, rotZ]}
      position={[posX, posY, posZ]}
      scale={[sx, sy, sz]}
    >
      {children}
    </group>
  );
};

/** A billboard sprite badge that always faces the camera, drawn on an offscreen canvas. */
const SpriteLabel: React.FC<{
  position: [number, number, number];
  text: string;
  accent: string;
}> = ({position, text, accent}) => {
  const texRef = useRef<THREE.Texture | null>(null);

  React.useEffect(() => {
    if (texRef.current) return;
    // Offscreen canvas for the badge text.
    const c = document.createElement('canvas');
    c.width = 256;
    c.height = 96;
    const ctx = c.getContext('2d')!;
    // Dark rounded badge background.
    ctx.fillStyle = '#0a0c18';
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.strokeStyle = accent;
    ctx.lineWidth = 7;
    ctx.strokeRect(5, 5, c.width - 10, c.height - 10);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 40px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, c.width / 2, c.height / 2 + 2);
    const tex = new THREE.CanvasTexture(c);
    tex.needsUpdate = true;
    texRef.current = tex;
  }, [text, accent]);

  return (
    <sprite
      position={position}
      material={new THREE.SpriteMaterial({
        map: texRef.current ?? undefined,
        transparent: true,
        toneMapped: false,
      })}
      scale={[1.8, 0.65, 1]}
    />
  );
};

export const DynamicGeminiScene: React.FC<Props> = (props) => {
  const {palette, accent, localFrame, sceneDurationFrames, mood, seed, scene} = props;
  const {fps} = useVideoConfig();
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;

  const action: ActionAnimation = scene.action ?? 'none';
  const choreography = scene.camera ?? 'none';
  const assetConcept: AssetConcept = scene.assetConcept ?? 'none';

  const primitives = useMemo(() => {
    const arr = scene.primitives || [];
    if (arr.length >= PRIMITIVE_MIN && arr.length <= PRIMITIVE_MAX) {
      return arr;
    }
    // Schema validation: 3 to 7 composable primitives. When the planner did
    // not supply an assembly, build a sensible default from the action so
    // every custom_dynamic scene still renders something meaningful.
    const def = (kind: PrimitiveDef["kind"], p: [number, number, number], c: string = accent): PrimitiveDef => ({
      kind, position: p, color: c,
    });
    const builds: Record<ActionAnimation, PrimitiveDef[]> = {
      swing_door: [
        def('box', [-1.1, 0, 0], '#2a2a35'),
        def('box', [0.55, 0, 0.08], '#2a2a35'),
        def('sphere', [1.5, 0.9, 0.14], palette.accent2),
      ],
      shatter_burst: [
        def('box', [-0.5, 0, 0], '#cfcfcf'),
        def('box', [0.5, 0, 0], '#cfcfcf'),
        def('sphere', [0, 0.7, 0], accent),
      ],
      piston_press: [
        def('box', [-0.9, 0, 0], '#3a3a3a'),
        def('box', [0.9, 0, 0], '#3a3a3a'),
        def('cylinder', [0, -0.95, 0], accent),
      ],
      liquid_flow: [
        def('cylinder', [0, 0, 0], '#111827'),
        def('sphere', [0, 0, -0.6], accent),
        def('sphere', [0, 0, 0.6], accent),
      ],
      flow_particles: [
        def('tube_arc', [0, 0, 0], '#111827'),
        def('sphere', [0, 0, -0.8], accent),
        def('sphere', [0, 0, 0.8], accent),
      ],
      zoom_cutaway: [
        def('box', [0, 0, 0], '#2a2a35'),
        def('sphere', [0, 0, 0], palette.glow),
        def('ring', [0, 0, 0], accent),
      ],
      pulse_wave: [
        def('ring', [0, 0, 0], accent),
        def('ring', [0, 0, 0], palette.glow),
        def('sphere', [0, 0, 0], accent),
      ],
      collide_impact: [
        def('box', [-1.1, 0, 0], '#5a5a5a'),
        def('box', [1.1, 0, 0], '#5a5a5a'),
        def('sphere', [0, 0.2, 0], '#ffffff'),
      ],
      orbit_spin: [
        def('sphere', [0, 0, 0], accent),
        def('torus', [0, 0, 0], palette.accent2),
        def('sphere', [0, 0, 0], palette.glow),
      ],
      float: [
        def('sphere', [0, 0, 0], accent),
        def('torus', [0, 0, -0.5], palette.accent2),
        def('torus', [0, 0, 0.5], palette.glow),
      ],
      none: [
        def('box', [0, 0, 0], accent),
        def('sphere', [0, 0, 0], palette.glow),
        def('ring', [0, 0, 0], accent),
      ],
    };
    return builds[action] ?? builds['none'];
  }, [scene.primitives, action, accent, palette]);

  const pulse = useBeat(localFrame);

  // Per-action camera pivot baked into a group offset so CameraRig can layer
  // its own choreography on top cleanly.
  const cameraPivot = React.useMemo<[number, number, number]>(() => {
    switch (choreography) {
      case 'dolly_in':
        return [0, 0, interpolate(pulse, [0, 1], [0, -1.8])];
      case 'orbit_sweep':
        return [
          Math.sin(t * tuning.cameraSpeed * 0.5) * 1.4,
          0,
          Math.cos(t * tuning.cameraSpeed * 0.5) * 1.4,
        ];
      case 'impact_shake': {
        const shake = (action === 'shatter_burst' || action === 'collide_impact') ? pulse : 0;
        return [
          (Math.sin(t * 45) - 0.5) * 0.15 * shake,
          (Math.cos(t * 31) - 0.5) * 0.15 * shake,
          0,
        ];
      }
      case 'isometric_pan':
        return [0, interpolate(pulse, [0, 1], [0, 1.0]), 0];
      default:
        return [0, 0, 0];
    }
  }, [choreography, action, pulse, t, tuning.cameraSpeed]);

  const label = scene.label ?? undefined;
  const labelPos: [number, number, number] =
    scene.labelPosition ?? ([0, 2.4, 0] as [number, number, number]);

  return (
    <group position={cameraPivot}>
      <ActionDriver
        action={action}
        localFrame={localFrame}
        fps={fps}
        mood={mood}
        accent={accent}
      >
        {primitives.map((def, i) => (
          <Primitive
            key={i}
            def={def}
            accent={accent}
            t={t}
            pulse={pulse}
            action={action}
            index={i}
          />
        ))}
        {assetConcept !== 'none' && (
          <CustomAsset
            concept={assetConcept}
            accent={accent}
            palette={palette}
            t={t}
            pulse={pulse}
            action={action}
          />
        )}

        {action === 'shatter_burst' && (
          <group>
            {Array.from({length: 12}).map((_, i) => {
              const ang = (i / 12) * Math.PI * 2;
              const fly = interpolate(pulse, [0, 1], [0, 2.8]);
              return (
                <mesh
                  key={i}
                  position={[Math.cos(ang) * fly, Math.sin(ang) * 0.8, Math.sin(ang) * fly]}
                  rotation={[0, 0, t * 12 + i]}
                >
                  <boxGeometry args={[0.16, 0.16, 0.35]} />
                  <meshStandardMaterial
                    color={accent}
                    emissive={accent}
                    emissiveIntensity={2.5 * pulse}
                    toneMapped={false}
                  />
                </mesh>
              );
            })}
            <pointLight intensity={80 * pulse} distance={8} decay={2} color={accent} />
          </group>
        )}
        {action === 'collide_impact' && (
          <mesh position={[0, 0.2, 0]}>
            <sphereGeometry args={[0.4 + 1.0 * pulse, 18, 14]} />
            <meshBasicMaterial
              color="#ffffff"
              transparent
              opacity={0.85 * (1 - pulse)}
              toneMapped={false}
            />
          </mesh>
        )}
        {action === 'piston_press' && (
          <group>
            <mesh position={[0, -1.0, 0]} rotation={[Math.PI / 2, 0, 0]}>
              <ringGeometry args={[0.4, 0.7, 28]} />
              <meshBasicMaterial
                color={accent}
                transparent
                opacity={0.75 + 0.25 * pulse}
                toneMapped={false}
              />
            </mesh>
            <pointLight position={[0, -1.1, 0]} intensity={55 * pulse} distance={7} decay={2} color={accent} />
          </group>
        )}
        {action === 'zoom_cutaway' && (
          <pointLight position={[0, 0, 0]} intensity={60 * pulse} distance={9} decay={2} color={accent} />
        )}
        {action === 'pulse_wave' && (
          <group>
            {[0, 1, 2].map((i) => (
              <mesh
                key={i}
                position={[0, 0.02, 0]}
                rotation={[Math.PI / 2, 0, 0]}
              >
                <ringGeometry args={[0.7 + i * 0.55, 0.8 + i * 0.55, 48]} />
                <meshBasicMaterial
                  color={i % 2 === 0 ? accent : palette.glow}
                  transparent
                  opacity={0.75 * (1 - ((t * 1.8 + i * 1.1) % 2.2) / 2.2)}
                  toneMapped={false}
                />
              </mesh>
            ))}
          </group>
        )}
        {(action === 'liquid_flow' || action === 'flow_particles') && (
          <group>
            {Array.from({length: 8}).map((_, i) => {
              const p = ((t * 2 + i * 0.15) % 1);
              return (
                <mesh
                  key={i}
                  position={[0, 0, -0.7 + p * 2.6]}
                >
                  <sphereGeometry args={[0.1, 14, 12]} />
                  <meshBasicMaterial
                    color={accent}
                    toneMapped={false}
                    opacity={0.95}
                  />
                </mesh>
              );
            })}
          </group>
        )}
        {action === 'orbit_spin' && (
          <group>
            {Array.from({length: 4}).map((_, i) => {
              const ang = t * 0.9 + (i * Math.PI * 2) / 4;
              return (
                <mesh
                  key={i}
                  position={[Math.cos(ang) * 1.2, Math.sin(ang) * 0.4, Math.sin(ang) * 1.2]}
                >
                  <sphereGeometry args={[0.18, 16, 12]} />
                  <meshStandardMaterial
                    color={accent}
                    emissive={accent}
                    emissiveIntensity={1.5}
                  />
                </mesh>
              );
            })}
          </group>
        )}
        {action === 'float' && (
          <group>
            {[0, 1].map((i) => (
              <mesh key={i} position={[0, 0, i === 0 ? -0.6 : 0.6]}>
                <torusGeometry args={[0.6 + i * 0.25, 0.05, 10, 36]} />
                <meshBasicMaterial
                  color={accent}
                  transparent
                  opacity={0.75}
                  toneMapped={false}
                />
              </mesh>
            ))}
          </group>
        )}

        {label && (
          <SpriteLabel
            position={labelPos}
            text={label}
            accent={accent}
          />
        )}
      </ActionDriver>
    </group>
  );
};
