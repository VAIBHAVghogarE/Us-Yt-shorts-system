import React from 'react';
import {Composition} from 'remotion';
import {ExplainerVideo} from './ExplainerVideo';
import {defaultProps, type VideoProps} from './types';

/**
 * The single composition rendered by `video-engine/render.py`.
 *
 * `calculateMetadata` lets the planner (`scene_planner.py`) dictate the
 * duration / fps / resolution by writing them into `props.json`.
 */
export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ExplainerVideo"
      component={ExplainerVideo}
      durationInFrames={defaultProps.durationInFrames}
      fps={defaultProps.fps}
      width={defaultProps.width}
      height={defaultProps.height}
      defaultProps={defaultProps}
      calculateMetadata={async ({props}) => {
        const safe = (props ?? defaultProps) as VideoProps;
        return {
          durationInFrames: Math.max(
            1,
            Math.round(safe.durationInFrames || defaultProps.durationInFrames),
          ),
          fps: Math.max(1, Math.round(safe.fps || defaultProps.fps)),
          width: Math.max(16, Math.round(safe.width || defaultProps.width)),
          height: Math.max(16, Math.round(safe.height || defaultProps.height)),
          props: safe,
        };
      }}
    />
  );
};
