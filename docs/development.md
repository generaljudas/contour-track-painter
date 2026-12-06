# Developing Contour

`app/` contains the C# host, web UI, Python worker, import/build/install APIs and six regression modules. The project was extracted from the source checkpoint in `SOURCE-PROVENANCE.json`; see [source provenance](source-provenance.md) before reconciling another development copy.

## Current prerequisites

Use Windows, 64-bit Python 3.12 and the pinned NumPy/SciPy/Pillow versions in `requirements.txt`. The existing Stage Lab code, pinned ACR Remixer reader/writer and Node decoder are still external dependencies. `app/DEPENDENCY-INVENTORY.json` is a conservative static import inventory; indirect function imports include old experiments, so it is not a minimal shipping list.

The full suite also reads configured development catalogs/stage inputs. A fresh Git checkout does not reconstruct those yet. Removing those dependencies is the next packaging milestone. Do not download/run unreviewed tools or substitute an unpinned native writer.

Set explicit development locations in the process that starts the worker:

```powershell
$env:ACR_STAGE_LAB = (Resolve-Path '<prepared Stage Lab checkout>').Path
$env:CONTOUR_PYTHON = (Resolve-Path '<Python environment>/Scripts/python.exe').Path
$env:CONTOUR_DATA = '<isolated development data folder>'
# For the legacy prepared Ajo stage, select its existing authoring scene:
$env:ACR_AJO_GREEN_SCENE = (Resolve-Path '<Ajo authoring scene.json>').Path
```

The source no longer defaults to the original workstation's drives. The desktop host uses `CONTOUR_PYTHON`, or a future packaged `runtime/python/python.exe` beside the host. The latter is not included yet. The embedded WebView2 profile/logs also use a local folder beside the built host; keep experimental builds in a writable output directory.

## Build the desktop host

Prepare Microsoft.Web.WebView2 SDK **1.0.2903.40** separately and retain its notices. With the Windows .NET Framework C# compiler available:

```powershell
.\build\BuildHost.ps1 -WebView2Sdk '<unpacked SDK folder>' -OutputDirectory '<new writable output folder>'
```

The recipe compiles the host, copies app source/UI and SDK assemblies to a new output directory, and does not launch, install or download anything. Existing output is never overwritten. This is a development host build, not a standalone release package.

## Run regression checks

From `app/`, with the configured environment:

```powershell
& $env:CONTOUR_PYTHON -B -m unittest test_lidar_import test_imported_track test_new_stage_cook test_new_stage_install test_scenery_policy test_workflow
```

The 21 existing tests cover import constraints, project independence, build guards, original scenery coverage, draft conflicts and isolated installer replacement/restore. The importer tests can also run alone using only NumPy/Pillow. Passing these checks does not validate actual driving, runtime appearance or clean-PC setup.

Use `app/ContourAPI.cmd api.describe` for CLI discovery after setting the worker environment, or JSON-RPC stdio as documented in [AUTOMATION.md](../app/AUTOMATION.md). Prefer API calls to UI automation. Never apply an old install approval to changed files.
