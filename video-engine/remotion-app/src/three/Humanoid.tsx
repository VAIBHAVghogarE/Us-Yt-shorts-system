import React from 'react';
import type {ThemePalette} from '../theme';

/**
 * A stylized low-poly humanoid built entirely from procedural primitives.
 * No external models → nothing to download, everything is deterministic.
 *
 * The walk cycle is driven by a single `phase` value (radians) so the caller
 * controls speed and blending.
 */
type Props = {
  palette: ThemePalette;
  accent: string;
  phase: number;
  walk: number;
  seed: number;
};

export const Humanoid: React.FC<Props> = ({palette, accent, phase, walk, seed}) => {
  const swing = Math.sin(phase) * 0.72 * walk;
  const bob = Math.abs(Math.sin(phase)) * 0.1 * walk;
  const lean = Math.sin(phase * 2) * 0.035 * walk;
  const breathe = 1 + 0.015 * Math.sin(phase * 0.5 + seed);

  const skin = palette.text;
  const cloth = palette.floor;
  const shoe = palette.accent2;

  return (
    <group position={[0, bob, 0]} rotation={[0, 0, lean]}>
      {/* ── torso ─────────────────────────────────────────────── */}
      <group position={[0, 1.02, 0]}>
        <mesh position={[0, 0.45, 0]} scale={[1, breathe, 1]}>
          <capsuleGeometry args={[0.3, 0.52, 6, 20]} />
          <meshStandardMaterial color={cloth} roughness={0.55} metalness={0.2} />
        </mesh>

        {/* chest glow panel */}
        <mesh position={[0, 0.55, 0.27]}>
          <boxGeometry args={[0.3, 0.36, 0.06]} />
          <meshStandardMaterial
            color={accent}
            emissive={accent}
            emissiveIntensity={1.6}
            roughness={0.25}
            metalness={0.4}
          />
        </mesh>

        {/* shoulders */}
        <mesh position={[0, 0.78, 0]}>
          <capsuleGeometry args={[0.34, 0.16, 5, 18]} />
          <meshStandardMaterial color={cloth} roughness={0.5} metalness={0.25} />
        </mesh>

        {/* ── head ─────────────────────────────────────────────── */}
        <group position={[0, 1.12, 0]}>
          {/* cranium — one clean sphere */}
          <mesh>
            <sphereGeometry args={[0.235, 32, 24]} />
            <meshStandardMaterial color={skin} roughness={0.34} metalness={0.12} />
          </mesh>

          {/* jaw shell — breaks the plain-ball silhouette */}
          <mesh position={[0, -0.105, 0.025]} scale={[1, 0.7, 1]}>
            <sphereGeometry args={[0.185, 24, 18]} />
            <meshStandardMaterial color={skin} roughness={0.42} metalness={0.1} />
          </mesh>

          {/* sleek visor — a slim dark band across the face */}
          <mesh position={[0, 0.015, 0.205]} rotation={[0, 0, Math.PI / 2]}>
            <capsuleGeometry args={[0.05, 0.26, 8, 20]} />
            <meshStandardMaterial color="#0A0D16" roughness={0.1} metalness={0.9} />
          </mesh>

          {/* glowing eyes */}
          {[-0.078, 0.078].map((x) => (
            <mesh key={x} position={[x, 0.015, 0.262]} rotation={[0, 0, Math.PI / 2]}>
              <capsuleGeometry args={[0.016, 0.045, 4, 12]} />
              <meshStandardMaterial
                color={accent}
                emissive={accent}
                emissiveIntensity={3.4}
                roughness={0.12}
                toneMapped={false}
              />
            </mesh>
          ))}

          {/* a soft accent glow so the face reads as lit */}
          <pointLight
            position={[0, 0.02, 0.34]}
            intensity={1.8}
            distance={1.5}
            decay={2}
            color={accent}
          />

          {/* neck */}
          <mesh position={[0, -0.245, 0]}>
            <cylinderGeometry args={[0.085, 0.105, 0.17, 14]} />
            <meshStandardMaterial color={skin} roughness={0.55} />
          </mesh>

          {/* collar ring */}
          <mesh position={[0, -0.305, 0]} rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[0.115, 0.022, 10, 24]} />
            <meshStandardMaterial color={palette.dim} roughness={0.4} metalness={0.65} />
          </mesh>
        </group>

        {/* ── arms ─────────────────────────────────────────────── */}
        <group position={[0.38, 0.72, 0]} rotation={[swing * 0.85, 0, 0.1]}>
          <mesh position={[0, -0.3, 0]}>
            <capsuleGeometry args={[0.085, 0.4, 5, 14]} />
            <meshStandardMaterial color={cloth} roughness={0.6} metalness={0.15} />
          </mesh>
          <mesh position={[0, -0.58, 0]}>
            <sphereGeometry args={[0.095, 16, 12]} />
            <meshStandardMaterial color={skin} roughness={0.5} />
          </mesh>
        </group>
        <group position={[-0.38, 0.72, 0]} rotation={[-swing * 0.85, 0, -0.1]}>
          <mesh position={[0, -0.3, 0]}>
            <capsuleGeometry args={[0.085, 0.4, 5, 14]} />
            <meshStandardMaterial color={cloth} roughness={0.6} metalness={0.15} />
          </mesh>
          <mesh position={[0, -0.58, 0]}>
            <sphereGeometry args={[0.095, 16, 12]} />
            <meshStandardMaterial color={skin} roughness={0.5} />
          </mesh>
        </group>
      </group>

      {/* ── legs ──────────────────────────────────────────────── */}
      <group position={[0.18, 1.0, 0]} rotation={[swing, 0, 0]}>
        <mesh position={[0, -0.42, 0]}>
          <capsuleGeometry args={[0.105, 0.56, 5, 14]} />
          <meshStandardMaterial color={cloth} roughness={0.65} metalness={0.12} />
        </mesh>
        <mesh position={[0, -0.84, 0.07]}>
          <boxGeometry args={[0.2, 0.12, 0.34]} />
          <meshStandardMaterial color={shoe} roughness={0.45} metalness={0.25} />
        </mesh>
      </group>
      <group position={[-0.18, 1.0, 0]} rotation={[-swing, 0, 0]}>
        <mesh position={[0, -0.42, 0]}>
          <capsuleGeometry args={[0.105, 0.56, 5, 14]} />
          <meshStandardMaterial color={cloth} roughness={0.65} metalness={0.12} />
        </mesh>
        <mesh position={[0, -0.84, 0.07]}>
          <boxGeometry args={[0.2, 0.12, 0.34]} />
          <meshStandardMaterial color={shoe} roughness={0.45} metalness={0.25} />
        </mesh>
      </group>
    </group>
  );
};
