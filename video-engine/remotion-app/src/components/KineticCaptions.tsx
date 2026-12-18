import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {CaptionChunk} from '../types';
import type {ThemePalette} from '../theme';
import {rgba} from '../theme';
import {FONT_BLACK} from '../fonts';

/**
 * Hormozi-style kinetic captions.
 *
 * - Chunks of 2-4 words, huge bold uppercase type.
 * - Each word springs into place; the word currently being spoken lights up
 *   in bright yellow, the next one flashes cyan.
 * - Words are separated by a real space (no letter gluing) and the active
 *   word gets a punchy scale + slight vertical bounce.
 */

type Props = {
  captions: CaptionChunk[];
  theme: ThemePalette;
  accent: string;
  bottomOffset?: number;
  enabled?: boolean;
};

type WordStyle = {
  opacity: number;
  scale: number;
  y: number;
  color: string;
  textShadow: string;
};

const ACTIVE_YELLOW = '#FFD400';
const NEXT_CYAN = '#38F2FF';

export const KineticCaptions: React.FC<Props> = ({
  captions,
  theme,
  accent,
  bottomOffset = 0,
  enabled = true,
}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();

  if (!enabled || !captions.length) return null;

  const chunk =
    captions.find(
      (c) => frame >= c.startFrame && frame < c.endFrame,
    ) ?? null;

  if (!chunk) return null;

  const fadeIn = interpolate(frame, [chunk.startFrame - 4, chunk.startFrame + 2], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fadeOut = interpolate(
    frame,
    [chunk.endFrame - 5, chunk.endFrame],
    [1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );
  const opacity = Math.min(fadeIn, fadeOut);
  if (opacity <= 0.01) return null;

  const activeIndex = chunk.words.reduce(
    (acc, w, i) => (frame >= w.startFrame ? i : acc),
    -1,
  );

  const baseSize = Math.round(width * 0.082);
  const fontSize = baseSize;

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: bottomOffset,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'flex-end',
        padding: '0 5%',
        opacity,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'baseline',
          gap: `${Math.round(fontSize * 0.22)}px ${Math.round(fontSize * 0.26)}px`,
          rowGap: `${Math.round(fontSize * 0.12)}px`,
          maxWidth: '92%',
        }}
      >
        {chunk.words.map((word, i) => {
          const isActive = i === activeIndex;
          const isNext = i === activeIndex + 1;
          const local = frame - word.startFrame;

          const pop = spring({
            frame: Math.max(0, local),
            fps,
            config: {damping: 14, mass: 0.55, stiffness: 190},
          });

          const scale = isActive
            ? interpolate(pop, [0, 1], [0.72, 1.16], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })
            : interpolate(pop, [0, 1], [0.86, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });

          const y = isActive
            ? interpolate(pop, [0, 1], [fontSize * 0.22, 0], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })
            : 0;

          const color = isActive
            ? ACTIVE_YELLOW
            : isNext
              ? NEXT_CYAN
              : theme.text;

          const style: WordStyle = {
            opacity: interpolate(pop, [0, 1], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
            scale,
            y,
            color,
            textShadow: isActive
              ? `0 0 ${Math.round(fontSize * 0.42)}px ${rgba(ACTIVE_YELLOW, 0.55)}, 0 ${Math.round(fontSize * 0.055)}px 0 #000, 0 ${Math.round(fontSize * 0.11)}px 0 rgba(0,0,0,0.55)`
              : `0 ${Math.round(fontSize * 0.05)}px 0 #000, 0 ${Math.round(fontSize * 0.1)}px 0 rgba(0,0,0,0.5), 0 0 ${Math.round(fontSize * 0.3)}px ${rgba(accent, 0.22)}`,
          };

          return (
            <span
              key={`${chunk.id}-${i}-${word.text}`}
              style={{
                display: 'inline-block',
                transform: `translateY(${style.y}px) scale(${style.scale})`,
                transformOrigin: 'center bottom',
                fontFamily: FONT_BLACK,
                fontWeight: 900,
                fontSize,
                lineHeight: 1.02,
                letterSpacing: '-0.015em',
                color: style.color,
                textShadow: style.textShadow,
                opacity: style.opacity,
                whiteSpace: 'pre',
                textTransform: 'uppercase',
              }}
            >
              {word.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
