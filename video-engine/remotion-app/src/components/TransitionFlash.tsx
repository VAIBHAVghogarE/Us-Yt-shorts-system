import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Transition} from '../types';
import {rgba} from '../theme';

/**
 * Scene transitions rendered as DOM overlays on top of the 3D stage:
 *  • whip  → a fast horizontal accent bar sweeping across the frame
 *  • zoom  → an expanding ring / vignette punch
 *  • flash → a full-frame accent flash
 *  • rise  → a vertical accent bar rising from the bottom
 */
type Props = {
  transitions: Transition[];
  accent: string;
};

export const TransitionFlash: React.FC<Props> = ({transitions, accent}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();

  if (!transitions?.length) return null;

  return (
    <>
      {transitions.map((tr) => {
        if (frame < tr.startFrame || frame > tr.endFrame) return null;
        const span = Math.max(1, tr.endFrame - tr.startFrame);
        const p = (frame - tr.startFrame) / span;
        const bell = Math.sin(Math.PI * Math.min(1, Math.max(0, p)));

        if (tr.style === 'flash') {
          return (
            <div
              key={`${tr.from}-${tr.to}`}
              style={{
                position: 'absolute',
                inset: 0,
                background: `radial-gradient(circle at 50% 45%, ${rgba('#ffffff', 0.85 * bell)} 0%, ${rgba(accent, 0.45 * bell)} 42%, ${rgba(accent, 0)} 78%)`,
                pointerEvents: 'none',
                mixBlendMode: 'screen',
              }}
            />
          );
        }

        if (tr.style === 'zoom') {
          const size = interpolate(bell, [0, 1], [10, 130]);
          return (
            <div
              key={`${tr.from}-${tr.to}`}
              style={{
                position: 'absolute',
                left: '50%',
                top: '45%',
                width: `${size}%`,
                height: `${size * 0.62}%`,
                transform: 'translate(-50%, -50%)',
                border: `${Math.round(width * 0.012)}px solid ${rgba(accent, 0.75 * bell)}`,
                borderRadius: '50%',
                pointerEvents: 'none',
              }}
            />
          );
        }

        if (tr.style === 'rise') {
          const y = interpolate(p, [0, 1], [110, -10]);
          return (
            <div
              key={`${tr.from}-${tr.to}`}
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                top: `${y}%`,
                height: `${Math.round(height * 0.055)}px`,
                background: `linear-gradient(90deg, ${rgba(accent, 0)}, ${rgba(accent, 0.9 * bell)}, ${rgba(accent, 0)})`,
                pointerEvents: 'none',
              }}
            />
          );
        }

        // whip
        const x = interpolate(p, [0, 1], [-120, 120]);
        return (
          <div
            key={`${tr.from}-${tr.to}`}
            style={{
              position: 'absolute',
              left: `${x}%`,
              top: 0,
              bottom: 0,
              width: `${Math.round(width * 0.16)}px`,
              background: `linear-gradient(90deg, ${rgba(accent, 0)}, ${rgba(accent, 0.85 * bell)}, ${rgba('#ffffff', 0.5 * bell)}, ${rgba(accent, 0)})`,
              transform: 'skewX(-12deg)',
              pointerEvents: 'none',
            }}
          />
        );
      })}
    </>
  );
};
