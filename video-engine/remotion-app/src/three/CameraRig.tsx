import React from 'react';
import {useThree} from '@react-three/fiber';
import {interpolate, spring, useVideoConfig} from 'remotion';
import type * as THREE from 'three';
import type {CameraAngle, CameraChoreography} from '../types';
import {getMoodTuning} from '../theme';
import {drift} from '../utils/math';

type Rig = {
  radius: number;
  height: number;
  fov: number;
  target: [number, number, number];
  orbit: number;
  drift: number;
};

/**
 * Camera presets. Every scene gets a slightly different angle so consecutive
 * shots never feel identical.
 */
export const CAMERA_RIGS: Record<CameraAngle, Rig> = {
  'orbit-low': {
    radius: 7.6,
    height: 1.35,
    fov: 40,
    target: [0, 1.5, 0],
    orbit: 0.40,
    drift: 0.16,
  },
  'orbit-high': {
    radius: 8.4,
    height: 4.8,
    fov: 38,
    target: [0, 1.1, 0],
    orbit: 0.34,
    drift: 0.13,
  },
  'close-up': {
    radius: 4.5,
    height: 2.0,
    fov: 32,
    target: [0, 1.55, 0],
    orbit: 0.26,
    drift: 0.10,
  },
  wide: {
    radius: 12.2,
    height: 3.6,
    fov: 48,
    target: [0, 1.35, 0],
    orbit: 0.22,
    drift: 0.09,
  },
  'top-down': {
    radius: 7.4,
    height: 9.0,
    fov: 42,
    target: [0, 0.5, 0],
    orbit: 0.16,
    drift: 0.07,
  },
  side: {
    radius: 9.0,
    height: 2.3,
    fov: 36,
    target: [0, 1.5, 0],
    orbit: 0.08,
    drift: 0.08,
  },
  'dolly-in': {
    radius: 11.0,
    height: 2.7,
    fov: 44,
    target: [0, 1.4, 0],
    orbit: 0.18,
    drift: 0.10,
  },
};

type Props = {
  angle: CameraAngle;
  mood: string;
  localFrame: number;
  sceneDurationFrames: number;
  seed: number;
  /**
   * Minimum height of the subject that must stay inside the frame. When it
   * is set the camera pulls back far enough to fit the whole subject and
   * re-centres on it, so a full-body character is never cropped by a tight
   * preset like `close-up`.
   */
  fitHeight?: number;
  /**
   * Per-scene camera choreography layered on top of the base angle preset:
   * dolly_in, orbit_sweep, impact_shake, isometric_pan, or none.
   */
  choreography?: CameraChoreography;
};

/**
 * Drives the shared perspective camera: a spring "punch-in" when the scene
 * starts, a constant slow orbit, a subtle organic drift and (for
 * `dolly-in`) a slow push towards the subject.
 */
export const CameraRig: React.FC<Props> = ({
  angle,
  mood,
  localFrame,
  sceneDurationFrames,
  seed,
  fitHeight,
  choreography = 'none',
}) => {
  const camera = useThree((state) => state.camera) as THREE.PerspectiveCamera;
  const {fps} = useVideoConfig();

  const rig = CAMERA_RIGS[angle] ?? CAMERA_RIGS['orbit-low'];
  const tuning = getMoodTuning(mood);
  const t = localFrame / fps;

  // ── Per-scene camera choreography ───────────────────────────────
  let choreoDx = 0;
  let choreoDy = 0;
  let choreoDz = 0;
  let choreoPush = 1;

  switch (choreography) {
    case 'dolly_in': {
      // Slow dramatic push-in on secrets / reveals.
      const push = interpolate(localFrame, [0, Math.max(1, sceneDurationFrames)], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      choreoPush = 1 - 0.3 * push;
      break;
    }
    case 'orbit_sweep': {
      // Smooth 25° cinematic arc around 3D models.
      const arc = (t * tuning.cameraSpeed * 0.5) % (Math.PI * 2);
      choreoDx = Math.sin(arc) * 1.5;
      choreoDz = Math.cos(arc) * 1.5;
      choreoDy = Math.sin(arc * 0.5) * 0.6;
      break;
    }
    case 'impact_shake': {
      // Subtle micro-shake synced with shatter_burst / collide_impact.
      const shake = spring({
        frame: Math.max(0, localFrame),
        fps,
        config: {damping: 16, mass: 0.5, stiffness: 300},
      });
      const amp = 0.14 * shake;
      choreoDx = Math.sin(t * 52 + seed) * amp;
      choreoDy = Math.cos(t * 41 + seed * 1.3) * amp;
      choreoDz = Math.sin(t * 29 + seed * 2.1) * amp * 0.5;
      break;
    }
    case 'isometric_pan': {
      // Clean angled overview for diagrams and comparisons.
      choreoDx = Math.sin(t * tuning.cameraSpeed * 0.35) * 0.9;
      choreoDy = 1.1 + Math.cos(t * tuning.cameraSpeed * 0.22) * 0.5;
      choreoDz = Math.cos(t * tuning.cameraSpeed * 0.35) * 0.9;
      break;
    }
    default:
      break;
  }

  // Spring the camera into the shot.
  const enter = spring({
    frame: Math.max(0, localFrame),
    fps,
    config: {damping: 200, mass: 0.9, stiffness: 70},
  });

  let radius = interpolate(enter, [0, 1], [rig.radius * 1.22, rig.radius]);

  if (angle === 'dolly-in') {
    const push = interpolate(
      localFrame,
      [0, Math.max(1, sceneDurationFrames)],
      [0, 1],
      {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
    );
    radius = radius * (1 - 0.34 * push);
  }

  // Keep the whole subject in frame: pull back far enough for the requested
  // height and look at the middle of it.
  let targetY = rig.target[1];
  if (fitHeight && fitHeight > 0) {
    const halfFov = ((rig.fov * Math.PI) / 180) / 2;
    const margin = fitHeight * 0.1;
    const needed = (fitHeight / 2 + margin) / Math.tan(halfFov);
    radius = Math.max(radius, needed);
    targetY = fitHeight / 2;
  }

  const orbit =
    Math.sin(t * tuning.cameraSpeed * 0.32 + seed * 0.7) * rig.orbit +
    Math.sin(t * tuning.cameraSpeed * 0.13 + seed * 1.9) * rig.orbit * 0.22;

  const wobble = drift(t * 0.6, seed) * rig.drift;

  const x = Math.sin(orbit) * radius * choreoPush + choreoDx;
  const z = Math.cos(orbit) * radius * choreoPush + choreoDz;
  const y = rig.height + Math.sin(t * tuning.cameraSpeed * 0.45 + seed) * 0.22 + wobble + choreoDy;

  camera.position.set(x, y, z);
  camera.fov = rig.fov;
  camera.updateProjectionMatrix();
  camera.lookAt(
    rig.target[0] + wobble * 0.4 + choreoDx * 0.3,
    targetY + Math.sin(t * 0.4 + seed) * 0.06 + choreoDy * 0.3,
    rig.target[2] + choreoDz * 0.3,
  );

  return null;
};
