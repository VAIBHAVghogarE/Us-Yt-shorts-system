/**
 * Remotion configuration for the 3D explainer renderer.
 *
 * Notes:
 *  • `swangle` (Swiftshader on ANGLE) is a CPU-only software WebGL backend, so
 *    the render works on GitHub Actions runners without a GPU.
 *  • `remotion render` / `remotion still` are invoked by
 *    `video-engine/render.py`, which also passes `--gl=swangle` explicitly.
 *
 * Docs: https://remotion.dev/docs/config
 */

import {Config} from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(95);
Config.setChromiumOpenGlRenderer('swangle');
Config.setOverwriteOutput(true);
