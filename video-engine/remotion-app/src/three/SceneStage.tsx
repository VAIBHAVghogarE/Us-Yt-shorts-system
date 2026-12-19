import React from 'react';
import type {Scene, VideoProps} from '../types';
import {getTheme} from '../theme';
import {CameraRig} from './CameraRig';
import {Lighting} from './Lighting';
import {Environment} from './Environment';
import {HumanScene} from './HumanScene';
import {ObjectMechanism} from './ObjectMechanism';
import {ComparisonScene} from './ComparisonScene';
import {DynamicGeminiScene} from './DynamicGeminiScene';

type Props = {
  props: VideoProps;
  scene: Scene;
  localFrame: number;
};

/**
 * Renders the active 3D scene inside the single shared `<ThreeCanvas>`.
 *
 * Only one WebGL context exists for the whole video — scenes swap inside it,
 * which keeps CPU (swangle) rendering fast enough for CI.
 */

/**
 * The walking character is ~2.45 units tall (feet at y≈0, crown at y≈2.45).
 * The camera pulls back to keep that whole height inside the frame, so a
 * tight preset never crops the legs off.
 */
const HUMAN_FIT_HEIGHT = 3.1;

export const SceneStage: React.FC<Props> = ({props, scene, localFrame}) => {
  const palette = getTheme(scene.colorTheme);
  const seed = (props.seed || 1) + scene.index * 17;
  const duration = Math.max(1, scene.endFrame - scene.startFrame);

  return (
    <>
      <Environment palette={palette} mood={scene.mood} accent={scene.accent} seed={seed} />
      <Lighting palette={palette} mood={scene.mood} accent={scene.accent} seed={seed} />

      <CameraRig
        angle={scene.camera}
        mood={scene.mood}
        localFrame={localFrame}
        sceneDurationFrames={duration}
        seed={seed}
        fitHeight={scene.template === 'human' ? HUMAN_FIT_HEIGHT : undefined}
        choreography={scene.template === 'custom_dynamic' ? (scene.cameraChoreography ?? 'none') : 'none'}
      />

      {scene.template === 'human' ? (
        <HumanScene
          palette={palette}
          accent={scene.accent}
          localFrame={localFrame}
          sceneDurationFrames={duration}
          mood={scene.mood}
          seed={seed}
        />
      ) : null}

      {scene.template === 'object' ? (
        <ObjectMechanism
          objectType={scene.objectType}
          palette={palette}
          accent={scene.accent}
          localFrame={localFrame}
          sceneDurationFrames={duration}
          mood={scene.mood}
          seed={seed}
        />
      ) : null}

      {scene.template === 'comparison' ? (
        <ComparisonScene
          palette={palette}
          accent={scene.accent}
          localFrame={localFrame}
          sceneDurationFrames={duration}
          mood={scene.mood}
          seed={seed}
        />
      ) : null}

      {scene.template === 'custom_dynamic' ? (
        <DynamicGeminiScene
          palette={palette}
          accent={scene.accent}
          localFrame={localFrame}
          sceneDurationFrames={duration}
          mood={scene.mood}
          seed={seed}
          scene={{
            primitives: scene.primitives ?? [],
            action: scene.actionAnimation ?? 'none',
            camera: scene.cameraChoreography ?? 'none',
            label: scene.customLabel ?? undefined,
            labelPosition: scene.customLabelPosition ?? [0, 2.4, 0],
            assetConcept: scene.assetConcept ?? 'none',
          }}
        />
      ) : null}
    </>
  );
};
