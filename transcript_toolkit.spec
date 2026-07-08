# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Transcript Toolkit web launcher."""

from pathlib import Path

block_cipher = None
root = Path(SPECPATH)
scripts = root / "scripts"
frontend_dist = root / "web" / "frontend" / "dist"

datas = [(str(scripts), "scripts")]
if frontend_dist.is_dir():
    datas.append((str(frontend_dist), "web/frontend/dist"))

a = Analysis(
    [str(root / "run_web.py")],
    pathex=[str(root), str(scripts)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "toolkit",
        "toolkit._scripts",
        "toolkit.convert",
        "toolkit.validate",
        "toolkit.corrections",
        "toolkit.filter",
        "toolkit.speed_up",
        "toolkit.pipeline",
        "toolkit.progress",
        "toolkit.srt_utils",
        "toolkit.project",
        "toolkit.web",
        "toolkit.web.app",
        "toolkit.web.jobs",
        "toolkit.web.schemas",
        "toolkit.web.routes.files",
        "toolkit.web.routes.jobs",
        "toolkit.run_transcribe",
        "toolkit.transcribe",
        "toolkit.subtitle_format",
        "fastapi",
        "uvicorn",
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "starlette",
        "pydantic",
        "srt_to_txt",
        "validate_srt",
        "apply_corrections",
        "filter_srt_by_script",
        "speed_up_srt",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "_tkinter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Transcript Toolkit",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Transcript Toolkit",
)

app = BUNDLE(
    coll,
    name="Transcript Toolkit.app",
    icon=None,
    bundle_identifier="com.transcript-toolkit.app",
    info_plist={
        "NSHighResolutionCapable": True,
        "CFBundleName": "Transcript Toolkit",
    },
)
