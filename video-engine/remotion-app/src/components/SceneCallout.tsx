import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../types';
import type {ThemePalette} from '../theme';
import {rgba} from '../theme';
import {FONT_BLACK} from '../fonts';

/**
 * Scene chrome layered over the 3D stage.
 *
 * The middle of the frame belongs to the 3D scene — the character's face and
 * the objects must never be covered. So there is deliberately NO big centre
 * keyword here any more: the only things that live above the 3D are the
 * BEFORE/AFTER comparison labels, the VS badge and a compact stat pill that
 * sits in the top-left corner next to the CTA. The narration lives in the
 * bottom kinetic captions.
 */

type Props = {
  scene: Scene;
  theme: ThemePalette;
  accent: string;
  localFrame: number;
  visible: boolean;
};

const countUp = (text: string, t: number): string => {
  const m = text.match(/^([^\d]*)([\d][\d,]*(?:\.\d+)?)(.*)$/);
  if (!m) return text;
  const [, pre, raw, post] = m;
  const value = parseFloat(raw.replace(/,/g, ''));
  if (Number.isNaN(value)) return text;
  const eased = 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);
  const shown = raw.includes('.')
    ? (value * eased).toFixed(1)
    : String(Math.round(value * eased));
  return `${pre}${shown}${post}`;
};

export const SceneCallout: React.FC<Props> = ({
  scene,
  theme,
  accent,
  localFrame,
  visible,
}) => {
  const {fps, width, height} = useVideoConfig();

  const pop = spring({
    frame: Math.max(0, localFrame - 6),
    fps,
    config: {damping: 12, mass: 0.7, stiffness: 170},
  });

  if (!visible || pop <= 0.001) return null;

  const isComparison = scene.template === 'comparison';
  const showNumber = Boolean(scene.number);

  const pair = scene.pair && scene.pair.length >= 2 ? scene.pair : ['BEFORE', 'AFTER'];
  const pairDelay = 10;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        fontFamily: FONT_BLACK,
      }}
    >
      {/* ── Comparison labels ─────────────────────────────────── */}
      {isComparison ? (
        <>
          {(['left', 'right'] as const).map((side, i) => {
            const s = spring({
              frame: Math.max(0, localFrame - pairDelay - i * 6),
              fps,
              config: {damping: 16, mass: 0.6, stiffness: 180},
            });
            const x = interpolate(s, [0, 1], [side === 'left' ? -180 : 180, 0], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            const color = i === 0 ? theme.accent2 : accent;
            return (
              <div
                key={side}
                style={{
                  position: 'absolute',
                  top: Math.round(height * 0.235),
                  left: side === 'left' ? Math.round(width * 0.08) : undefined,
                  right: side === 'right' ? Math.round(width * 0.08) : undefined,
                  transform: `translateX(${x}px) scale(${0.7 + 0.3 * s})`,
                  opacity: s,
                  fontSize: Math.round(width * 0.05),
                  fontWeight: 900,
                  letterSpacing: '0.04em',
                  color,
                  padding: `${Math.round(width * 0.012)}px ${Math.round(width * 0.032)}px`,
                  borderRadius: Math.round(width * 0.016),
                  background: 'rgba(5,7,14,0.62)',
                  border: `3px solid ${rgba(color, 0.75)}`,
                  boxShadow: `0 0 ${Math.round(width * 0.035)}px ${rgba(color, 0.35)}`,
                  textShadow: `0 ${Math.round(width * 0.004)}px 0 #000`,
                  whiteSpace: 'nowrap',
                }}
              >
                {pair[i]}
              </div>
            );
          })}

          <div
            style={{
              position: 'absolute',
              top: Math.round(height * 0.222),
              left: 0,
              right: 0,
              textAlign: 'center',
              fontSize: Math.round(width * 0.075),
              fontWeight: 900,
              color: theme.text,
              opacity: interpolate(pop, [0, 1], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              }),
              transform: `scale(${0.6 + 0.4 * pop})`,
              textShadow: `0 0 ${Math.round(width * 0.03)}px ${rgba(accent, 0.6)}, 0 ${Math.round(width * 0.005)}px 0 #000`,
            }}
          >
            VS
          </div>
        </>
      ) : null}

      {/* ── Stat pill (top-left, clear of the 3D subject) ───────── */}
      {showNumber ? (
        <div
          style={{
            position: 'absolute',
            top: Math.round(height * 0.108),
            left: Math.round(width * 0.055),
            display: 'flex',
            alignItems: 'baseline',
            gap: Math.round(width * 0.014),
            padding: `${Math.round(width * 0.008)}px ${Math.round(width * 0.028)}px`,
            borderRadius: 999,
            background: 'rgba(6,8,16,0.6)',
            border: `2px solid ${rgba(accent, 0.5)}`,
            boxShadow: `0 0 ${Math.round(width * 0.03)}px ${rgba(accent, 0.28)}`,
            transform: `scale(${0.7 + 0.3 * pop}) translateY(${interpolate(pop, [0, 1], [-14, 0], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            })}px)`,
            opacity: interpolate(pop, [0, 1], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
          }}
        >
          <span
            style={{
              fontSize: Math.round(width * 0.058),
              fontWeight: 900,
              letterSpacing: '-0.02em',
              color: accent,
              lineHeight: 1,
              textShadow: `0 0 ${Math.round(width * 0.03)}px ${rgba(accent, 0.55)}, ${Math.round(width * 0.004)}px ${Math.round(width * 0.006)}px 0 #000`,
            }}
          >
            {countUp(String(scene.number), Math.min(1, Math.max(0, (localFrame - 6) / (fps * 0.9))))}
          </span>
          <span
            style={{
              fontSize: Math.round(width * 0.024),
              fontWeight: 800,
              letterSpacing: '0.12em',
              color: theme.dim,
            }}
          >
            DATA
          </span>
        </div>
      ) : null}
    </div>
  );
};
