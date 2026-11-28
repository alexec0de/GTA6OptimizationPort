"""Assemble the three Vulkan menu modules shipped beside their source."""
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
sources = root / "src/menu-shaders"
vertex = (sources / "menu.vert.spvasm").read_text()
rows = []
for i, constant in enumerate(("zero", "one", "two", "three")):
    rows.extend((
        f"%index{i} = OpIAdd %uint %row %{constant}",
        f"%distance{i} = OpIMul %uint %index{i} %stride",
        f"%wide{i} = OpUConvert %ulong %distance{i}",
        f"%addr{i} = OpIAdd %ulong %base %wide{i}",
        f"%ptr{i} = OpConvertUToPtr %pRow %addr{i}",
        f"%r{i} = OpLoad %v4 %ptr{i} Aligned 4",
    ))
vertex = vertex.replace("; TRANSFORM_ROWS", "\n".join(rows))
batch = """%selector = OpCompositeExtract %float %f 2
%scaled = OpFMul %float %selector %scale
%biased = OpFAdd %float %scaled %bias
%row = OpConvertFToU %uint %biased"""
modules = {
    "single": vertex.replace("; TRANSFORM_INDEX", "%row = OpCopyObject %uint %zero"),
    "batch": vertex.replace("; TRANSFORM_INDEX", batch),
    "color": (sources / "menu.frag.spvasm").read_text(),
}


def tool(name):
    bundled = root / ".build/shader-tools" / (name + ".exe")
    return str(bundled) if bundled.exists() else name


with tempfile.TemporaryDirectory(dir=root / ".build") as directory:
    for name, source in modules.items():
        binary = Path(directory) / (name + ".spv")
        subprocess.run([tool("spirv-as"), "--target-env", "vulkan1.2", "-o", binary, "-"],
                       input=source.encode(), check=True)
        subprocess.run([tool("spirv-val"), "--target-env", "vulkan1.2", binary], check=True)
    for binary in Path(directory).glob("*.spv"):
        shutil.copyfile(binary, sources / binary.name)
