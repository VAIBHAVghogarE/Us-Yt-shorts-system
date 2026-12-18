import React, {useRef} from 'react';
import {loadFont} from '@remotion/fonts';
import {staticFile} from 'remotion';

/**
 * Loads the local Inter font files that ship in `public/fonts/`.
 *
 * `loadFont()` registers its own `delayRender()` handle internally, so the
 * very first frame is never captured with a fallback font. It is invoked
 * during the first render of the composition (never at module scope) so that
 * `staticFile()` is guaranteed to have the correct static base URL.
 */
export const FontLoader: React.FC = () => {
  const started = useRef(false);

  if (!started.current) {
    started.current = true;
    loadFont({
      family: 'InterBlack',
      url: staticFile('fonts/Inter-Black.ttf'),
      weight: '900',
      style: 'normal',
    });
    loadFont({
      family: 'InterExtraBold',
      url: staticFile('fonts/Inter-ExtraBold.ttf'),
      weight: '800',
      style: 'normal',
    });
    loadFont({
      family: 'InterBold',
      url: staticFile('fonts/Inter-Bold.ttf'),
      weight: '700',
      style: 'normal',
    });
  }

  return null;
};

export const FONT_BLACK = 'InterBlack, Inter, Impact, sans-serif';
export const FONT_EXTRABOLD = 'InterExtraBold, Inter, Impact, sans-serif';
export const FONT_BOLD = 'InterBold, Inter, Arial, sans-serif';
