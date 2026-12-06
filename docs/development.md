# Developing and packaging Contour

`app/` contains the C# host, web UI and Python worker. `app/engine/` vendors the required Stage Lab source closure and pinned ACR Remixer source. [Source provenance](source-provenance.md) records the original checkpoint and subsequent dependency extraction.

## Source and runtime dependencies

Use Windows x64, Python 3.12 and `requirements.txt` (NumPy 2.3.5, SciPy 1.16.3, Pillow 13.0.0). The bundled engine is the default. No sibling Stage Lab checkout, prebuilt asset catalog, private reflection map or runtime Git command is required for the portable new-track path. Catalogs are read from the owner's supported ACR installation.

For legacy prepared-stage development only, `ACR_STAGE_LAB` can select an explicit prepared checkout. `CONTOUR_DATA` selects an isolated workspace; `CONTOUR_GAME_ROOT` selects the supported game. `CONTOUR_PYTHON` overrides the native host's worker. Do not set those overrides when testing standalone behavior.

The host resolves its packaged worker at `runtime/python/python.exe`. User setup lives outside the application under Local AppData. Projects, logs, WebView2 profile, exports and builds use the selected workspace. Preserve manual Save Draft/Ctrl+S and existing development paintings.

## Assemble the portable ZIP

Prepare these build inputs separately:

- x64 Python 3.12 and the locked site-packages, including native library dependencies and notices.
- Node 24.22.3 with its complete official license.
- Microsoft WebView2 SDK **1.0.2903.40**.
- Clean ACR Remixer checkout at **36bb09ed3487b1b52a5954679dfe27072a34e3c9**.
- The pinned `ooz-wasm-2.0.0.tgz` archive; SHA-512 and embedded-WASM SHA-256 are checked by the packager.

From the repository root:

```powershell
python -B .\build\Package.py --python-base '<Python root>' --site-packages '<locked site-packages>' --node '<node.exe>' --node-license '<official Node LICENSE>' --webview-sdk '<SDK root>' --upstream '<pinned ACR Remixer checkout>' --decoder-archive '<ooz-wasm-2.0.0.tgz>'
```

The recipe compiles the C# host with the Windows .NET Framework compiler, assembles the engine and isolated Python runtime, checks dependency versions and bundled API startup, and writes a new folder/ZIP under ignored `dist/`. It refuses to overwrite existing previews. `PACKAGE-MANIFEST.json` hashes every payload file; the ZIP has a `.sha256` sidecar. The upstream empty-Pak code stub is copied from the pin; no stock game resources or user projects are packaged.

The standalone package needs WebView2 Runtime on the user's PC. The host offers Microsoft's official page if absent. No SDK/compiler is required at runtime. Public distribution is still gated by the [license review](licensing.md), independent Windows test and imported-world driving validation.

For a host-only development output, use `build/BuildHost.ps1` with `-WebView2Sdk` and a new `-OutputDirectory`. This alone does not assemble the runtime.

## Regression and portable checks

From `app/`, with an isolated `CONTOUR_DATA` and a prepared legacy checkout if exercising legacy stage tests:

```powershell
python -B -m unittest test_lidar_import test_imported_track test_new_stage_cook test_new_stage_install test_scenery_policy test_workflow test_bootstrap test_collaboration test_application
```

Tests cover input constraints, native build/install guards, manual-draft conflicts, setup safety, isolated bundled startup and three-way sharing/recovery. Some inherited tests still need prepared Ajo/Elatia inputs. The bundled-startup test explicitly removes development configuration.

`build/PortableSmoke.py` launches the packaged interpreter with development environment variables removed. It creates two isolated creators from a supplied survey example, shares and combines their painting, and can cook a native stage with `--cook`. The cook reads the owner's installed stock assets but redirects **all install/restore writes to a generated fixture**, asserting the destination. It does not approve a real-game installation.

```powershell
python -B .\build\PortableSmoke.py --package '<extracted package>' --raster '<ground GeoTIFF>' --sample '<matching route sample.json>' --work '<new isolated test folder>' --cook
```

Passing package/fixture tests does not validate driving, clean-PC prerequisites or in-game performance. [Current evidence](preview-0.2.md) · [Automation API](../app/AUTOMATION.md)
