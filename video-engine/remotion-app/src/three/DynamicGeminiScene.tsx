import React, {useMemo, useRef} from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import type {ThemePalette} from '../theme';
import {getMoodTuning} from '../theme';
import type {
  ActionAnimation,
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
          roughness={0.3}
          metalness={0.5}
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

/** Action animation driver: applies the action transform + renders children. */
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
      const open = interpolate(pulse, [0, 1], [0, 1.6]);
      rotY = open;
      break;
    }
    case 'piston_press': {
      const press = interpolate(pulse, [0, 1], [0, -0.9]);
      posY = press;
      break;
    }
    case 'shatter_burst': {
      const burst = interpolate(pulse, [0, 1], [0, 1]);
      sx = sy = sz = 1 + 2 * burst;
      break;
    }
    case 'collide_impact': {
      const slam = interpolate(pulse, [0, 1], [0, -1.4]);
      posY = slam;
      break;
    }
    case 'zoom_cutaway': {
      opacity = interpolate(pulse, [0, 1], [1, 0.15]);
      break;
    }
    case 'pulse_wave': {
      const ring = (t * 1.8) % 2.2;
      sx = sy = sz = 1 + ring * 1.6;
      opacity = Math.max(0, 1 - ring / 2.2);
      break;
    }
    case 'liquid_flow':
    case 'flow_particles': {
      const flow = ((t * 2) % 1);
      posZ = flow * 2;
      break;
    }
    case 'orbit_spin': {
      rotY = t * tuning.pulseSpeed * 2;
      break;
    }
    case 'float': {
      posY = Math.sin(t * tuning.pulseSpeed * 2.4) * 0.18;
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

/** A billboard sprite badge that always faces the camera. */
const SpriteLabel: React.FC<{
  position: [number, number, number];
  text: string;
  accent: string;
}> = ({position, text, accent}) => {
  const {camera} = useThree();
  const canvasRef = useRef<HTMLCanvasElement>(null!);
  const texRef = useRef<THREE.Texture | null>(null);

  // Draw the badge text onto a canvas once (lazily).
  if (!texRef.current && canvasRef.current) {
    const c = canvasRef.current;
    c.width = 256;
    c.height = 96;
    const ctx = c.getContext('2d')!;
    ctx.fillStyle = '#0a0c18';
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.strokeStyle = accent;
    ctx.lineWidth = 6;
    ctx.strokeRect(4, 4, c.width - 8, c.height - 8);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 42px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, c.width / 2, c.height / 2 + 2);
    const tex = new THREE.CanvasTexture(c);
    tex.needsUpdate = true;
    texRef.current = tex;
  }

  // Billboard: face the camera.
  React.useEffect(() => {
    const handle = () => {
      // handled by lookAt below each frame via the sprite's built-in behavior is
      // not automatic; we rotate manually in the render loop is not available here,
      // so we just let it be a fixed-facing sprite.
    };
    handle();
  }, []);

  return (
    <sprite
      position={position}
      material={new THREE.SpriteMaterial({
        map: texRef.current ?? undefined,
        transparent: true,
        toneMapped: false,
      })}
      scale={[1.6, 0.6, 1]}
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
        return [0, 0, interpolate(pulse, [0, 1], [0, -1.6])];
      case 'orbit_sweep':
        return [
          Math.sin(t * tuning.cameraSpeed * 0.5) * 1.2,
          0,
          Math.cos(t * tuning.cameraSpeed * 0.5) * 1.2,
        ];
      case 'impact_shake': {
        const shake = (action === 'shatter_burst' || action === 'collide_impact') ? pulse : 0;
        return [
          (Math.sin(t * 45) - 0.5) * 0.12 * shake,
          (Math.cos(t * 31) - 0.5) * 0.12 * shake,
          0,
        ];
      }
      case 'isometric_pan':
        return [0, interpolate(pulse, [0, 1], [0, 0.9]), 0];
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

        {action === 'shatter_burst' && (
          <group>
            {Array.from({length: 10}).map((_, i) => {
              const ang = (i / 10) * Math.PI * 2;
              const fly = interpolate(pulse, [0, 1], [0, 2.4]);
              return (
                <mesh
                  key={i}
                  position={[Math.cos(ang) * fly, Math.sin(ang) * 0.6, Math.sin(ang) * fly]}
                  rotation={[0, 0, t * 10 + i]}
                >
                  <boxGeometry args={[0.14, 0.14, 0.3]} />
                  <meshStandardMaterial
                    color={accent}
                    emissive={accent}
                    emissiveIntensity={2 * pulse}
                    toneMapped={false}
                  />
                </mesh>
              );
            })}
            <pointLight intensity={60 * pulse} distance={7} decay={2} color={accent} />
          </group>
        )}
        {action === 'collide_impact' && (
          <mesh position={[0, 0.2, 0]}>
            <sphereGeometry args={[0.35 + 0.9 * pulse, 16, 12]} />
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
            <mesh position={[0, -0.95, 0]} rotation={[Math.PI / 2, 0, 0]}>
              <ringGeometry args={[0.35, 0.62, 24]} />
              <meshBasicMaterial
                color={accent}
                transparent
                opacity={0.7 + 0.3 * pulse}
                toneMapped={false}
              />
            </mesh>
            <pointLight position={[0, -1, 0]} intensity={45 * pulse} distance={6} decay={2} color={accent} />
          </group>
        )}
        {action === 'zoom_cutaway' && (
          <pointLight position={[0, 0, 0]} intensity={50 * pulse} distance={8} decay={2} color={accent} />
        )}
        {action === 'pulse_wave' && (
          <group>
            {[0, 1, 2].map((i) => (
              <mesh
                key={i}
                position={[0, 0.02, 0]}
                rotation={[Math.PI / 2, 0, 0]}
              >
                <ringGeometry args={[0.6 + i * 0.5, 0.7 + i * 0.5, 48]} />
                <meshBasicMaterial
                  color={i % 2 === 0 ? accent : palette.glow}
                  transparent
                  opacity={0.7 * (1 - ((t * 1.8 + i * 1.1) % 2.2) / 2.2)}
                  toneMapped={false}
                />
              </mesh>
            ))}
          </group>
        )}
        {(action === 'liquid_flow' || action === 'flow_particles') && (
          <group>
            {Array.from({length: 6}).map((_, i) => {
              const p = ((t * 2 + i * 0.18) % 1);
              return (
                <mesh
                  key={i}
                  position={[0, 0, -0.6 + p * 2.4]}
                >
                  <sphereGeometry args={[0.09, 12, 10]} />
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
            {Array.from({length: 3}).map((_, i) => {
              const ang = t * 0.9 + (i * Math.PI * 2) / 3;
              return (
                <mesh
                  key={i}
                  position={[Math.cos(ang) * 1.1, Math.sin(ang) * 0.35, Math.sin(ang) * 1.1]}
                >
                  <sphereGeometry args={[0.16, 14, 10]} />
                  <meshStandardMaterial
                    color={accent}
                    emissive={accent}
                    emissiveIntensity={1.4}
                  />
                </mesh>
              );
            })}
          </group>
        )}
        {action === 'float' && (
          <group>
            {[0, 1].map((i) => (
              <mesh key={i} position={[0, 0, i === 0 ? -0.5 : 0.5]}>
                <torusGeometry args={[0.55 + i * 0.2, 0.04, 8, 32]} />
                <meshBasicMaterial
                  color={accent}
                  transparent
                  opacity={0.7}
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
