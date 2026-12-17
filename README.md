# bbbroKits — Interactive Science & Engineering Toolbox

[中文](README.zh-CN.md) | **English**

`bbbroKits` is a desktop toolbox of **32 interactive Tkinter tools plus a unified
manager**: algorithm visualizations, function test benches, math and physics
simulations, optics workbenches, media utilities and general codec tools. Every
tool ships with a pure-logic core (self-testable without a GUI), a Tk/Matplotlib
view, and its own Readme.

![manager](utils/screenshots/manager.png)

| Mandelbrot (`mandelbrot`) | Electron cloud (`electronCloud`) | Graph trace (`graphTrace`) |
|---|---|---|
| <img src="utils/screenshots/mandelbrot.png" width="280"> | <img src="utils/screenshots/electronCloud.png" width="280"> | <img src="utils/screenshots/graphTrace.png" width="280"> |

More representative screenshots (33 in total): [utils/screenshots](utils/screenshots/screenshotsReadme.md).

## Quick start

```bash
pip install numpy scipy matplotlib pillow pymupdf jieba wordcloud
# optional: cryptography (codecBox strong encryption), torch (mandelbrot CUDA), pyvista (remotePlot 3D)
python start.py
```

`start.py` opens the manager workbench (`utils/manager/managerGUI.py`), from which
you can run self-tests, launch any GUI, preview docs, check dependencies, export a
tool as standalone scripts/folder, or package it with PyInstaller. Every tool can
also be launched directly, e.g. `python Algorithm/graphTrace/graphTraceGUI.py`.

## Tools

### Algorithm — visualization of algorithms and iteration

| Tool | Description |
|---|---|
| [graphTrace](Algorithm/graphTrace/graphTraceReadme.md) | Graph workbench: shortest paths, TSP, ant colony, MST; auto-adapts graph types to task/algorithm requirements |
| [optTrace](Algorithm/optTrace/optTraceReadme.md) | Optimization visualizer: PSO, differential evolution, simulated annealing, coordinate descent, SciPy |
| [sortTrace](Algorithm/sortTrace/sortTraceReadme.md) | Step-by-step sorting animation: bubble/selection/insertion/quick/merge/heap with live counters |

### FuncTest — function test benches

| Tool | Description |
|---|---|
| [ImgTest](FuncTest/ImgTest/ImgTestReadme.md) | Image algorithm bench: NumPy/SciPy filtering, FFT, morphology and geometry on bundled images |
| [LibTest](FuncTest/LibTest/LibTestReadme.md) | Dynamic library inspector: discovers unknown modules/classes/functions by signature and plots probe results |
| [PlotTest](FuncTest/PlotTest/PlotTestReadme.md) | Function plotting bench: curves, heatmaps, subplots, animations, 3D surfaces and test-code generation |
| [TextTest](FuncTest/TextTest/TextTestReadme.md) | Function text bench: parameter combinations with structured textual result reports |

### Math — mathematical demonstrations

| Tool | Description |
|---|---|
| [curveTrace](Math/curveTrace/curveTraceReadme.md) | Parametric curve generation animation with geometric construction |
| [distRelations](Math/distRelations/distRelationsReadme.md) | Probability distribution relations diagram and PDF/CDF comparison |
| [dynSys](Math/dynSys/dynSysReadme.md) | Dynamical systems toolbox: 9 systems, 9 plot modes (animation, phase portraits, Poincaré, bifurcation, Lyapunov…) |
| [fourier](Math/fourier/fourierReadme.md) | Series approximation: Fourier/Taylor/Legendre/Chebyshev term-by-term animation |
| [fractal](Math/fractal/fractalReadme.md) | 23 fractal generators (Koch, Hilbert, IFS, function series…) with stepwise refinement |
| [mandelbrot](Math/mandelbrot/mandelbrotReadme.md) | Mandelbrot/Julia explorer: click to open Julia windows, deep zoom, optional PyTorch CUDA |
| [rot](Math/rot/rotReadme.md) | 3D rotation workbench: Euler/axis-angle/quaternion/4×4 matrix conversion with textured sphere and cube |
| [scipyDist](Math/scipyDist/scipyDistReadme.md) | SciPy distributions: PDF curves and sampled histograms with parameter comparison |
| [surfaceQuadrics](Math/surfaceQuadrics/surfaceQuadricsReadme.md) | Quadric surface generation with sections, generating curves and live equation readouts |

### MediaLib — media processing

| Tool | Description |
|---|---|
| [pdfBox](MediaLib/pdfBox/pdfBoxReadme.md) | Local PDF workbench: preview, split/merge, rotate, text/image extraction, metadata, compression, AES-256 encryption |
| [wordCloud](MediaLib/wordCloud/wordCloudReadme.md) | Word-cloud studio: jieba segmentation, TF-IDF/TextRank keywords, image masks/shapes, shading and presets |

### Optics — optics and wave phenomena

| Tool | Description |
|---|---|
| [cavity](Optics/cavity/cavityReadme.md) | Resonator analysis: ABCD matrices, Gaussian modes, stability diagram, parameter scans |
| [crystal](Optics/crystal/crystalReadme.md) | Crystal optics and polarization: refractive-index ellipsoid, wave plates, conoscopy, Malus law |
| [diffraction](Optics/diffraction/diffractionReadme.md) | Single-frame diffraction: angular spectrum, Fresnel, Fraunhofer, Kirchhoff and lens Fourier |
| [foxLi](Optics/foxLi/foxLiReadme.md) | Fox-Li cavity-mode iteration for rectangular/circular cavities |
| [gain](Optics/gain/gainReadme.md) | Gain medium and longitudinal modes: line shapes, saturation, mode frequencies |
| [interfere](Optics/interfere/interfereReadme.md) | Interference demonstrations: Young, Lloyd, Newton, Michelson, Fabry–Pérot and more |
| [rateEq](Optics/rateEq/rateEqReadme.md) | Laser rate equations: editable level/transition tables with time-domain dynamics |
| [raypath](Optics/raypath/raypathReadme.md) | 2D geometric ray tracing with custom surface sequences, Snell/Fresnel laws |
| [spectrum](Optics/spectrum/spectrumReadme.md) | Wavelength/color and spectra: CIE chromaticity, blackbody radiation, Balmer lines, additive mixing |

### Physics — physical simulations

| Tool | Description |
|---|---|
| [atomic](Physics/atomic/atomicReadme.md) | Periodic table and atomic states: electron configurations, terms, Hund ordering, M1 transitions, ionization |
| [electronCloud](Physics/electronCloud/electronCloudReadme.md) | Hydrogen-like electron clouds: wavefunctions, probability sampling, 3D clouds, density slices, radial PDFs |
| [gravSim](Physics/gravSim/gravSimReadme.md) | N-body gravity simulation: 2D/3D orbits, 25 built-in systems, conservation diagnostics, exact step-back |

### Tools — general utilities

| Tool | Description |
|---|---|
| [codecBox](Tools/codecBox/codecBoxReadme.md) | Side-by-side encoding workbench: 25 formats, compression and AES-GCM/ChaCha20/Fernet/XOR |
| [remotePlot](Tools/remotePlot/remotePlotReadme.md) | TCP remote plotting: per-client/window plots driven by JSON messages |

## Project layout

```text
bbbroKits/
├─ start.py                 # unified launcher -> utils/manager/managerGUI.py
├─ README.md / README.zh-CN.md
├─ Algorithm/  FuncTest/  Math/  MediaLib/  Optics/  Physics/  Tools/
│  └─ <tool>/               # <tool>GUI.py, core (<tool>Core.py + <tool>Dict.py or <tool>.py), <tool>Readme.md
└─ utils/
   ├─ manager/              # manager core, GUI, settings, English/Chinese texts
   ├─ kits/                 # shared UI/computation kits (uiKit, funcKit, testViewKit, resourceKit…)
   ├─ resources/            # imgs/ (images) and texts/ (text corpora) shared by tools
   └─ screenshots/          # 33 GUI screenshots + screenshotsReadme.md index
```

- Tools are discovered by scanning the top-level folders (outside `utils/`) for `*GUI.py`;
  adding a folder with `<name>GUI.py`, core and Readme makes it appear in the manager.
- Images and text corpora are loaded only from `utils/resources/imgs` and
  `utils/resources/texts` via `resourceKit.resource_path(tool, filename)`; folder export
  from the manager bundles the declared `TOOL_INFO['resources']` / `resource_dirs`.

## Testing

Every tool has a pure-logic core that can be self-tested from the command line, e.g.
`python Algorithm/graphTrace/graphTrace.py`; the manager self-test is
`python utils/manager/manager.py`. On 2026-12-17 all 32 tool core self-tests and the
manager self-test pass, and screenshots were captured from the running GUIs.
See [utils/screenshots/screenshotsReadme.md](utils/screenshots/screenshotsReadme.md)
for the full list and the [manager Readme](utils/manager/managerReadme.md) for the
manager's full feature set.
