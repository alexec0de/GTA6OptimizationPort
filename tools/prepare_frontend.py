"""Prepare the first-run graphics from the local Xbox 1.0.2.1 package."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "vendor" / "leonida"
WORK = ROOT / "local" / "shader-work"
MESA_RELEASE = "26.3.1"
MESA_SHA256 = "64e84cf13d67dd354640bf443ed0445e6a83afd06a5729f0750b3744d633b3f1"
STARTUP_NAMES = re.compile(
    r"bink|imgui|_rage|_IM_|^im[:_]|Passthrough|pass_through|PS_UI|VS_UI|UIOverlay|"
    r"PS_Clear_|VS_Clear_|PS_Texture[^d]|PS_Untextured_|PS_Textured_|screenquad|"
    r"screen.?space.?quad|fullscreen(tri|quad)|2d[_:]|_sprite_|PS_solid|VS_blit|PS_blit",
    re.IGNORECASE,
)
UI_NAMES = re.compile(
    r"sga_dr_|default_[pv]s|[pv]s_(srgb|linear|blend_(srgb|linear))_write|VS_screenTransform(FSQ|S|T)|"
    r"PS_(Downsample(Min|Max)|QrCode|Copy_SRV_To_Depth)|"
    r"(?:F(?:Solid|Tex(?:TG|UV)|Text|Vertex)|V(?:Instanced|Batch|Single)?(?:Solid|Tex(?:TG|UV)|Text|Vertex))"
    r"(?:Cxform|EAlpha|Vertex|Mul|Ac){0,2}_[a-f0-9]{8}|PostFx.*(Output|Final)|PS_.*tonemap",
    re.IGNORECASE,
)
# Scaleform shader identifiers include FTexTG, VBatchTexUV and their glyph, gradient and filter variants.
UI_FAMILIES = re.compile(r"^[^A-Za-z]*[FV](?:[A-Z][a-z]|S[A-Z])")


def install_software_driver():
    build = ROOT / ".build"
    build.mkdir(exist_ok=True)
    archive = build / f"mesa3d-{MESA_RELEASE}-release-msvc.7z"
    url = f"https://github.com/pal1000/mesa-dist-win/releases/download/{MESA_RELEASE}/{archive.name}"
    if not archive.is_file():
        with tempfile.NamedTemporaryFile(dir=build, delete=False) as tmp:
            download = Path(tmp.name)
        try:
            with urllib.request.urlopen(url, timeout=90) as response, download.open("wb") as dest:
                shutil.copyfileobj(response, dest)
            with download.open("rb") as src:
                if hashlib.file_digest(src, "sha256").hexdigest() != MESA_SHA256:
                    raise ValueError("Mesa archive checksum mismatch")
            os.replace(download, archive)
        finally:
            download.unlink(missing_ok=True)
    with archive.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != MESA_SHA256:
            raise ValueError(f"Checksum mismatch in {archive}")
    names = ("x64/lvp_icd.x86_64.json", "x64/vulkan_lvp.dll")
    with tempfile.TemporaryDirectory(dir=build) as staging:
        subprocess.run(["tar", "-xf", archive, "-C", staging, *names], check=True)
        for name in names:
            src = Path(staging) / name
            dest = build / "mesa" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.is_file():
                with src.open("rb") as released, dest.open("rb") as existing:
                    if hashlib.file_digest(existing, "sha256").digest() == hashlib.file_digest(released, "sha256").digest():
                        continue
            os.replace(src, dest)


def tool(name, *args):
    subprocess.run([sys.executable, "-I", UPSTREAM / "tools" / name, *map(str, args)], check=True)


def native_ui_programs(builder, archive, containers, spirv, jobs, *, compute=False):
    hashes = ROOT / ("tools/frontend-compute-shaders.txt" if compute else "tools/frontend-native-shaders.txt")
    revision = hashlib.sha256(hashes.read_bytes()).hexdigest()[:16]
    source = WORK / ("frontend-native-" + revision)
    if not (source / "index.json").is_file():
        tool("shader_library.py", archive, "--compute-hashes" if compute else "--graphics-hashes", hashes, "--out", source,
             "--carve", containers, "--disasm", "--jobs", jobs)
    dest = spirv / ("fspx_compute" if compute else "fspx_gfx")
    compiled = source / "spirv"
    builder.translate(str(source / "disasm"), str(compiled), jobs, emulate=True, fallbacks=("--assembler", "python"))
    index = json.loads((compiled / "index.json").read_bytes())
    expected = {Path(row["file"]).stem for row in json.loads((source / "index.json").read_bytes())}
    if set(index) != expected:
        raise ValueError(f"Incomplete translation of native pipeline stages in {dest}")
    if set(hashes.read_text().split()) - {row.get("fspx_code_sha256") for row in index.values()}:
        raise ValueError(f"Missing a requested UI shader in {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as staging:
        for filename in [*(name + ".spv" for name in index), "index.json"]:
            staged = Path(staging) / filename
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(compiled / filename, staged)
            (dest / filename).parent.mkdir(parents=True, exist_ok=True)
            staged.replace(dest / filename)



def translate_group(builder, containers, selected, group, jobs):
    if not selected:
        raise ValueError(f"No {group} shader families in this package")
    selection = WORK / f"{group}-selection.json"
    selection.write_text(json.dumps(selected), encoding="utf-8")
    key = hashlib.sha256(selection.read_bytes()).hexdigest()[:16]
    listings = containers / (group + "-disasm-" + key)
    output = WORK / (group + "-spirv-" + key)
    tool("shader_disasm.py", containers / "fssm", "--unpack-index", selection, "--out", listings,
         "--mcpu", "gfx1013", "--jobs", jobs, "--skip-existing")
    builder.translate(str(listings), str(output), jobs, emulate=True, fallbacks=("--assembler", "python"))
    index = json.loads((output / "index.json").read_bytes())
    if set(index) != {row["name"] for row in selected}:
        raise ValueError(f"Some {group} shaders did not pass translation and validation")
    return output, index


def publish_groups(spirv, groups):
    spirv.mkdir(parents=True, exist_ok=True)
    merged = {}
    with tempfile.TemporaryDirectory(dir=spirv) as tmp:
        for output, index in groups:
            merged.update(index)
            for shader in index:
                source = output / (shader + ".spv")
                destination = spirv / source.name
                if destination.exists() and source.samefile(destination):
                    continue
                link = Path(tmp) / source.name
                os.link(source, link)
                os.replace(link, destination)
        new_index = Path(tmp) / "index.json"
        new_index.write_text(json.dumps(merged), encoding="utf-8")
        os.replace(new_index, spirv / "index.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--software", action="store_true", help="install and select process-local Mesa software Vulkan")
    args = parser.parse_args()
    if args.software:
        install_software_driver()
    local_tools = ROOT / ".build" / "shader-tools"
    os.environ["PATH"] = str(local_tools) + os.pathsep + os.environ["PATH"]
    if not all(shutil.which(t) for t in ("spirv-as", "spirv-val")):
        parser.error("spirv-as and spirv-val must be on PATH (Vulkan SDK or SPIRV-Tools)")
    if not (os.environ.get("LLVM_MC") or shutil.which("llvm-mc")):
        parser.error("add LLVM 21+ with the AMDGPU target to PATH or set LLVM_MC")
    sys.path.insert(0, str(UPSTREAM))
    import make_game

    directory = os.environ.get("GTA6_GAME_DIR") or (ROOT / "game-dir.txt").read_text(encoding="utf-8-sig").strip()
    game = Path(directory).resolve()
    archive = game / "shaders.rpf"
    reference = json.loads((UPSTREAM / "game/xbox-1.0.2.1.json").read_bytes())
    with archive.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != reference["files"]["shaders.rpf"]["sha256"]:
            parser.error("shaders.rpf does not match Xbox 1.0.2.1")
    signature = make_game.llvm_mc_signature()
    containers = WORK / "shaders/dxbc"
    spirv = WORK / "shaders/spirv"
    if not (containers / "index.json").exists():
        tool("shader_carve.py", archive, containers)
    unpack_index = containers / "fssm_index.json"
    if not unpack_index.exists():
        tool("fssm_unpack.py", containers, "--carve-index", containers / "index.json")
    rows = json.loads(unpack_index.read_bytes())
    jobs = min(4, os.cpu_count() or 1)
    startup = [row for row in rows if STARTUP_NAMES.search(row["name"])]
    ui = [row for row in rows if not STARTUP_NAMES.search(row["name"]) and
          (UI_NAMES.search(row["name"]) or UI_FAMILIES.search(row["name"]))]
    publish_groups(spirv, [translate_group(make_game, containers, items, group, jobs)
                           for group, items in (("startup", startup), ("ui", ui))])
    native_ui_programs(make_game, archive, containers, spirv, jobs)
    native_ui_programs(make_game, archive, containers, spirv, jobs, compute=True)
    make_game.native_pso_hashes(str(containers), str(spirv))
    make_game.exe_shaders(str(game), str(WORK), signature, jobs, emulate=True)
    make_game.bvh_shaders(str(game), str(WORK), signature, jobs, emulate=True)
    make_game.fspx_shaders(str(game), str(WORK), signature, emulate=True)
    trainer = ROOT / ".build/runtime/bcpack_history_train.exe"
    if not trainer.is_file():
        parser.error("run Build.cmd to build bcpack_history_train.exe")
    tool("build_dstorage_history.py", game / "data/ttdb/ui",
         "--extra-pool", game / "data/ttdb/graphics/ttdb_graphics.ttpf", "--out", WORK / "frontend-bcpack/history.bcph",
         "--if-needed", "--trainer", trainer)
    if args.software:
        (ROOT / "local/software-vulkan.txt").write_text(f"Mesa {MESA_RELEASE}\n", encoding="ascii")
    print(f"First-run shader index: {spirv / 'index.json'}")


if __name__ == "__main__":
    main()
