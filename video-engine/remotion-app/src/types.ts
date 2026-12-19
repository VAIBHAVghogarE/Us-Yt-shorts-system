/**
 * Shared prop types for the Remotion + Three.js explainer engine.
 *
 * The `VideoProps` shape is produced by `video-engine/scene_planner.py`
 * (written to `props.json`) and consumed by `src/Root.tsx`.
 */

export type SceneTemplate = 'human' | 'object' | 'comparison' | 'custom_dynamic';

export type ObjectType =
  | 'box'
  | 'door'
  | 'switch'
  | 'gear'
  | 'brain'
  | 'chart'
  | 'bulb'
  | 'orb'
  | 'cube'
  | 'lock'
  // Topic-specific procedural 3D scenes (one per narration topic):
  | 'undersea_cable'
  | 'ocean_globe'
  | 'shark_ocean'
  | 'ship_anchor'
  | 'laser_beam'
  | 'garden_hose'
  | 'fridge_door'
  | 'mechanical_switch'
  | 'brain_waves'
  | 'car_windshield'
  | 'bar_chart'
  | 'split_pedestals'
  | 'walking_character';

export type ActionAnimation =
  | 'swing_door'
  | 'shatter_burst'
  | 'piston_press'
  | 'liquid_flow'
  | 'flow_particles'
  | 'zoom_cutaway'
  | 'pulse_wave'
  | 'collide_impact'
  | 'orbit_spin'
  | 'float'
  | 'none';

export type CameraChoreography =
  | 'dolly_in'
  | 'orbit_sweep'
  | 'impact_shake'
  | 'isometric_pan'
  | 'none';

export type PrimitiveDef = {
  kind: 'box' | 'sphere' | 'cylinder' | 'torus' | 'cone' | 'ring' | 'tube_arc' | 'arrow' | 'particle_stream' | 'wave_plane';
  position: [number, number, number];
  rotation?: [number, number, number];
  scale?: [number, number, number];
  color?: string;
  emissive?: string;
  emissiveIntensity?: number;
  opacity?: number;
  radius?: number;
  length?: number;
  width?: number;
  height?: number;
  arc?: number;
  tube?: number;
  segments?: number;
};

export type AssetConcept =
  | 'gear_mechanism'
  | 'circuit_board'
  | 'brain_section'
  | 'liquid_tank'
  | 'cable_cross_section'
  | 'engine_piston'
  | 'atom_model'
  | 'door_lock'
  | 'heart_rate'
  | 'data_stream'
  | 'none';

export type CustomDynamicScene = {
  primitives: PrimitiveDef[];
  action: ActionAnimation;
  camera: CameraChoreography;
  label?: string;
  labelPosition?: [number, number, number];
  // Custom 3D asset concept (beyond basic primitives) decided by NIM:
  assetConcept?: AssetConcept;
};

export type CameraAngle =
  | 'orbit-low'
  | 'orbit-high'
  | 'close-up'
  | 'wide'
  | 'top-down'
  | 'side'
  | 'dolly-in';

export type ColorThemeName =
  | 'box-world'
  | 'box-world neon'
  | 'box-world chapters';

export type Mood =
  | 'curious'
  | 'dramatic'
  | 'energizing'
  | 'calm'
  | 'mysterious'
  | 'playful';

export type TimedWord = {
  text: string;
  start: number;
  end: number;
  startFrame: number;
  endFrame: number;
};

export type CaptionChunk = {
  id: number;
  start: number;
  end: number;
  showEnd: number;
  startFrame: number;
  endFrame: number;
  words: TimedWord[];
};

export type Scene = {
  id: number;
  index: number;
  text: string;
  startFrame: number;
  endFrame: number;
  start: number;
  end: number;
  template: SceneTemplate;
  objectType: ObjectType;
  camera: CameraAngle;
  colorTheme: ColorThemeName;
  mood: Mood;
  keyword: string;
  number: string | null;
  pair: [string, string] | string[] | null;
  accent: string;
  accentRgb: [number, number, number];
  words: TimedWord[];
  // Custom dynamic 3D action scene (template === 'custom_dynamic'):
  actionAnimation?: ActionAnimation;
  cameraChoreography?: CameraChoreography;
  primitives?: PrimitiveDef[];
  customLabel?: string;
  customLabelPosition?: [number, number, number];
  // Custom 3D asset concept decided by NIM:
  assetConcept?: AssetConcept;
};

export type Transition = {
  from: number;
  to: number;
  style: 'whip' | 'zoom' | 'flash' | 'rise';
  startFrame: number;
  endFrame: number;
  durationInFrames: number;
};

export type VideoProps = {
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  durationSeconds: number;
  title: string;
  handle: string;
  theme: ColorThemeName;
  seed: number;
  cta: boolean;
  audioSrc: string;
  mixAudioInRemotion: boolean;
  captionsEnabled: boolean;
  planner: string;
  scenes: Scene[];
  captions: CaptionChunk[];
  transitions: Transition[];
};

export const defaultProps: VideoProps = {
  width: 480,
  height: 854,
  fps: 30,
  durationInFrames: 900,
  durationSeconds: 30,
  title: 'The Maybe Loop',
  handle: '@TheMaybeLoop',
  theme: 'box-world',
  seed: 42,
  cta: true,
  audioSrc: '',
  mixAudioInRemotion: false,
  captionsEnabled: true,
  planner: 'fallback:keywords',
  scenes: [],
  captions: [],
  transitions: [],
};
