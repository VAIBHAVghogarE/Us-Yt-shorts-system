import React from 'react';
import {
  AbsoluteFill,
  Audio,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import type {Scene, VideoProps} from './types';
import {getTheme} from './theme';
import {FontLoader, FONT_BLACK} from './fonts';
import {SceneStage} from './three/SceneStage';
import {Hud} from './components/Hud';
import {KineticCaptions} from './components/KineticCaptions';
import {SceneCallout} from './components/SceneCallout';
import {TransitionFlash} from './components/TransitionFlash';

const pickActiveScene = (scenes: Scene[], frame: number): Scene | null => {
  if (!scenes || scenes.length === 0) return null;
  let active: Scene = scenes[0];
  for (const scene of scenes) {
    if (frame >= scene.startFrame) {
      active = scene;
    } else {
      break;
    }
  }
  return active;
};

/**
 * The 3D explainer composition.
 *
 * Layers (bottom → top):
 *   1. one shared <ThreeCanvas> rendering the active 3D scene
 *   2. vignette + grain-ish gradient for cinematic depth
 *   3. HUD (title, handle, progress)
 *   4. scene chrome — comparison labels and a compact stat pill only;
 *      the centre of the frame is left completely clear for the 3D subject
 *   5. Hormozi-style kinetic captions
 *   6. transition flashes between scenes
 */
export const ExplainerVideo: React.FC<VideoProps> = (props) => {
  const {width, height} = useVideoConfig();
  const frame = useCurrentFrame();

  const palette = getTheme(props.theme);
  const active = pickActiveScene(props.scenes, frame);
  const localFrame = active ? Math.max(0, frame - active.startFrame) : frame;
  const scenePalette = getTheme(active?.colorTheme ?? props.theme);
  const accent = active?.accent ?? palette.accents[0];

  return (
    <AbsoluteFill
      style={{
        backgroundColor: palette.bgBottom,
        overflow: 'hidden',
        fontFamily: FONT_BLACK,
      }}
    >
      <FontLoader />

      {/* ── 3D stage ───────────────────────────────────────────── */}
      {active ? (
        <ThreeCanvas
          width={width}
          height={height}
          orthographic={false}
          shadows={false}
          dpr={1}
          gl={{antialias: true, alpha: false, powerPreference: 'high-performance'}}
          camera={{fov: 42, position: [0, 2.2, 9], near: 0.1, far: 160}}
          style={{position: 'absolute', inset: 0}}
        >
          <SceneStage props={props} scene={active} localFrame={localFrame} />
        </ThreeCanvas>
      ) : null}

      {/* ── cinematic vignette ─────────────────────────────────── */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          background: `radial-gradient(ellipse at 50% 42%, ${'rgba(0,0,0,0)'} 38%, rgba(0,0,0,0.42) 78%, rgba(0,0,0,0.72) 100%)`,
        }}
      />

      {/* ── HUD ────────────────────────────────────────────────── */}
      <Hud
        title={props.title}
        handle={props.handle}
        theme={scenePalette}
        accent={accent}
        totalFrames={props.durationInFrames}
        sceneIndex={active?.index ?? 0}
        sceneCount={props.scenes?.length ?? 1}
        showCta={props.cta}
      />

      {/* ── scene chrome (no centre keyword — the 3D stays clear) ─── */}
      {active ? (
        <SceneCallout
          scene={active}
          theme={scenePalette}
          accent={accent}
          localFrame={localFrame}
          visible
        />
      ) : null}

      {/* ── kinetic captions ───────────────────────────────────── */}
      <KineticCaptions
        captions={props.captions}
        theme={scenePalette}
        accent={accent}
        bottomOffset={Math.round(height * 0.165)}
        enabled={props.captionsEnabled}
      />

      {/* ── transitions ────────────────────────────────────────── */}
      <TransitionFlash transitions={props.transitions} accent={accent} />

      {/* ── optional in-render audio ───────────────────────────── */}
      {props.mixAudioInRemotion && props.audioSrc ? (
        <Audio src={staticFile(props.audioSrc)} />
      ) : null}
    </AbsoluteFill>
  );
};
