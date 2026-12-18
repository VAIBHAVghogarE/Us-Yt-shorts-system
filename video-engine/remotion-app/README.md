# The Maybe Loop — 3D Explainer Renderer (Remotion + Three.js)

Renders the viral-style **3D & Motion Graphics** explainer videos used by
`video-engine/render.py`.

* **Resolution** 480×854 (vertical Shorts) @ 30 fps — override with `VIDEO_QUALITY`
  (`360p` / `480p` / `720p` / `1080p`) or `VIDEO_WIDTH` / `VIDEO_HEIGHT`
* **Renderer** [Remotion](https://www.remotion.dev) 4.0.550
* **3D** [`@remotion/three`](https://www.remotion.dev/docs/three) 4.0.550 (React Three Fiber) + `three` 0.185.0
* **Headless WebGL** `--gl=swangle` (Swiftshader on ANGLE) → works on CPU-only CI runners

## Setup

```bash
cd video-engine/remotion-app
npm install          # or: npm ci
```

## Commands

```bash
npm run dev          # Remotion Studio (interactive preview)
npm run typecheck    # tsc --noEmit
npm run render       # render the default props to out/video.mp4
npm run still        # render the cover still to out/cover.jpg
```

The real pipeline is driven by Python:

```bash
python video-engine/render.py <job.json>
```

### Resolution presets

`render.py` picks the output size from the `VIDEO_QUALITY` env var
(default: `480p`):

| `VIDEO_QUALITY` | Output | fps | CRF | Notes |
| --- | --- | --- | --- | --- |
| `360p` | 360×640 | 24 | 28 | fastest — good for smoke tests |
| `480p` *(default)* | 480×854 | 30 | 23 | YouTube's vertical minimum, ~5× faster than 1080p |
| `720p` | 720×1280 | 30 | 21 | sharp, still quick on CPU WebGL |
| `1080p` | 1080×1920 | 30 | 20 | full HD, slowest |

`VIDEO_WIDTH` / `VIDEO_HEIGHT` / `VIDEO_FPS` override individual values.
Framing is identical across all presets: every overlay scales off `width` and
the Three.js camera is fov-based (resolution independent).

`render.py` writes `props.json` (via `video-engine/scene_planner.py`) and calls:

```bash
npx remotion render src/index.ts ExplainerVideo out.mp4 --props=props.json --gl=swangle
npx remotion still src/index.ts ExplainerVideo cover.jpg --props=props.json --gl=swangle --frame=30
```

## Project layout

```
src/
  index.ts              registerRoot()
  Root.tsx              <Composition id="ExplainerVideo"> + calculateMetadata
  ExplainerVideo.tsx    main composition (3D canvas + overlays)
  types.ts              props contract (mirrors scene_planner.py)
  theme.ts              box-world colour palettes + mood tuning
  fonts.tsx             local Inter font loading
  components/
    KineticCaptions.tsx Hormozi-style kinetic captions (yellow/cyan active word)
    SceneCallout.tsx    big keyword / stat counter / comparison labels
    Hud.tsx             title, handle, progress bar, CTA
    TransitionFlash.tsx whip / zoom / flash / rise transitions
  three/
    SceneStage.tsx      dispatches the active scene template
    CameraRig.tsx       spring punch-in + subtle orbit / dolly / drift
    Lighting.tsx        dynamic three-point lighting rig
    Environment.tsx     floor, grid, platform, dust motes, fog
    HumanScene.tsx      3D walking character on a lit road
    Humanoid.tsx        procedural stylized humanoid
    ObjectMechanism.tsx box / door / switch / gear / brain / chart / bulb / orb / cube / lock
    ComparisonScene.tsx BEFORE vs AFTER pedestals + animated 3D bars
public/
  fonts/                Inter (Black / ExtraBold / Bold)
```

## Scene templates

| Template | What it renders | Triggered by |
| --- | --- | --- |
| `human` | Stylized humanoid walking a lit road/grid | walking, habits, human behaviour |
| `object` | One procedural glowing mechanism that animates | how something works, gadgets, physics |
| `comparison` | Two floating pedestals with animated 3D bars | before/after, myth/fact, data |

The scene planner (`video-engine/scene_planner.py`) picks the template,
object type, camera angle, colour theme and mood for every narration line —
using Gemini 3.5 Flash Lite when `GEMINI_API_KEY` is present and a keyword
heuristic otherwise.

## CI notes

Headless Chrome needs a few system libraries on Ubuntu runners:

```
libnss3 libatk1.0-0 libgbm1 libasound2
```

Ubuntu 24.04 renamed several of those with a `t64` suffix (`libasound2` →
`libasound2t64`, `libatk1.0-0` → `libatk1.0-0t64`, …) and left the old names
as virtual packages that apt refuses to install.

The workflows call `.github/scripts/install-chrome-deps.sh`, which probes apt
for each library and installs whichever variant the runner actually has — so it
keeps working across Ubuntu releases without editing the workflow.
