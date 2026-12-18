import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ThemePalette} from '../theme';
import {rgba} from '../theme';
import {FONT_BLACK, FONT_EXTRABOLD} from '../fonts';

/**
 * Top/bottom chrome: episode title, handle, live progress bar and a small
 * scene counter. Deliberately minimal so the 3D stage stays the hero.
 */
type Props = {
  title: string;
  handle: string;
  theme: ThemePalette;
  accent: string;
  totalFrames: number;
  sceneIndex: number;
  sceneCount: number;
  showCta?: boolean;
};

export const Hud: React.FC<Props> = ({
  title,
  handle,
  theme,
  accent,
  totalFrames,
  sceneIndex,
  sceneCount,
  showCta = true,
}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();

  const progress = Math.min(1, frame / Math.max(1, totalFrames));
  const intro = spring({
    frame,
    fps,
    config: {damping: 200, mass: 0.6, stiffness: 90},
  });

  const titleSize = Math.round(width * 0.032);
  const pad = Math.round(width * 0.055);

  const ctaPulse = 0.55 + 0.45 * Math.sin((frame / fps) * 2.4);

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        fontFamily: FONT_BLACK,
      }}
    >
      {/* ── Header ─────────────────────────────────────────────── */}
      <div
        style={{
          position: 'absolute',
          top: Math.round(height * 0.045),
          left: pad,
          right: pad,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          opacity: interpolate(intro, [0, 1], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          }),
          transform: `translateY(${interpolate(intro, [0, 1], [-30, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })}px)`,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: Math.round(width * 0.018),
            background: 'rgba(6,8,16,0.55)',
            border: `2px solid ${rgba(accent, 0.45)}`,
            borderRadius: 999,
            padding: `${Math.round(titleSize * 0.42)}px ${Math.round(titleSize * 0.95)}px`,
          }}
        >
          <div
            style={{
              width: Math.round(titleSize * 0.5),
              height: Math.round(titleSize * 0.5),
              borderRadius: 999,
              background: accent,
              boxShadow: `0 0 ${Math.round(titleSize * 0.9)}px ${rgba(accent, 0.9)}`,
            }}
          />
          <span
            style={{
              fontSize: titleSize,
              fontWeight: 800,
              fontFamily: FONT_EXTRABOLD,
              letterSpacing: '0.02em',
              color: theme.text,
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              maxWidth: Math.round(width * 0.62),
            }}
          >
            {title}
          </span>
        </div>

        <div
          style={{
            fontSize: Math.round(titleSize * 0.78),
            fontWeight: 800,
            fontFamily: FONT_EXTRABOLD,
            color: theme.dim,
            letterSpacing: '0.06em',
          }}
        >
          {String(sceneIndex + 1).padStart(2, '0')}
          <span style={{ opacity: 0.45 }}>/{String(sceneCount).padStart(2, '0')}</span>
        </div>
      </div>

      {/* ── CTA ────────────────────────────────────────────────── */}
      {showCta && handle ? (
        <div
          style={{
            position: 'absolute',
            top: Math.round(height * 0.108),
            left: 0,
            right: 0,
            display: 'flex',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              fontSize: Math.round(width * 0.028),
              fontWeight: 800,
              fontFamily: FONT_EXTRABOLD,
              letterSpacing: '0.16em',
              color: theme.accent2,
              textShadow: `0 0 ${Math.round(width * 0.02)}px ${rgba(theme.accent2, 0.35 + 0.4 * ctaPulse)}`,
              opacity: 0.75 + 0.25 * ctaPulse,
            }}
          >
            FOLLOW {handle.toUpperCase()}
          </div>
        </div>
      ) : null}

      {/* ── Progress bar ───────────────────────────────────────── */}
      <div
        style={{
          position: 'absolute',
          left: pad,
          right: pad,
          bottom: Math.round(height * 0.028),
          height: Math.max(4, Math.round(height * 0.005)),
          borderRadius: 999,
          background: 'rgba(255,255,255,0.12)',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            width: `${progress * 100}%`,
            height: '100%',
            borderRadius: 999,
            background: `linear-gradient(90deg, ${accent}, ${theme.accent2})`,
            boxShadow: `0 0 ${Math.round(width * 0.02)}px ${rgba(accent, 0.8)}`,
          }}
        />
      </div>
    </div>
  );
};
