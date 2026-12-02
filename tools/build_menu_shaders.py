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
# The runtime can supply one four-row transform directly in user registers 12..27.
constants, inline, memory, select = [], [], [], []
for row in range(4):
    components = []
    for column in range(4):
        reg = 12 + row * 4 + column
        constants.append(f"%reg{reg} = OpConstant %uint {reg}")
        inline.extend((
            f"%p{reg} = OpAccessChain %pWord %pc %zero %reg{reg}",
            f"%u{reg} = OpLoad %uint %p{reg}",
            f"%f{reg} = OpBitcast %float %u{reg}",
        ))
        components.append(f"%f{reg}")
    inline.append(f"%inline{row} = OpCompositeConstruct %v4 " + " ".join(components))
    memory.append(f"%mem{row} = OpPhi %v4 %r{row} %draw %zeros %empty")
    select.append(f"%final{row} = OpPhi %v4 %inline{row} %inline %mem{row} %done")
for marker, lines in (("INLINE_CONSTANTS", constants), ("INLINE_ROWS", inline),
                      ("MEMORY_RESULT", memory), ("SELECT_ROWS", select)):
    vertex = vertex.replace("; " + marker, "\n".join(lines))
batch = """%selector = OpCompositeExtract %float %f 2
%scaled = OpFMul %float %selector %scale
%biased = OpFAdd %float %scaled %bias
%row = OpConvertFToU %uint %biased"""
modules = {
    "single": vertex.replace("; TRANSFORM_INDEX", "%row = OpCopyObject %uint %zero"),
    "batch": vertex.replace("; TRANSFORM_INDEX", batch),
    "color": (sources / "menu.frag.spvasm").read_text(),
    "loading-portrait": (sources / "loading-portrait.vert.spvasm").read_text(),
    "loading-texture": (sources / "loading-texture.frag.spvasm").read_text(),
}


video = (sources / "video.vert.spvasm").read_text()
push = []
for row in range(5):
    components = []
    for reg in range(12 + row * 4, 16 + row * 4):
        push.extend((f"%vp{reg} = OpAccessChain %pWord %pc %zero %k{reg}",
                     f"%vu{reg} = OpLoad %uint %vp{reg}",
                     f"%vf{reg} = OpBitcast %float %vu{reg}"))
        components.append(f"%vf{reg}")
    push.append(f"%imm{row} = OpCompositeConstruct %v4 " + " ".join(components))
memory = []
offsets = {32}
for block, table, start, rows_count in (("world", "tableAddr", 0, 4), ("proj", "viewTable", 352, 4),
                                         ("uv", "uvTable", 96, 1)):
    memory.extend((
        f"%dp{block} = OpConvertUToPtr %pDesc %{table}",
        f"%ds{block} = OpLoad %u4 %dp{block} Aligned 4",
        f"%len{block} = OpCompositeExtract %uint %ds{block} 2",
        f"%packed{block} = OpCompositeExtract %uint %ds{block} 1",
        f"%shift{block} = OpShiftRightLogical %uint %packed{block} %sixteen",
        f"%stride{block} = OpBitwiseAnd %uint %shift{block} %strideMask",
        f"%rawBuf{block} = OpIEqual %bool %stride{block} %zero",
        f"%step{block} = OpSelect %uint %rawBuf{block} %one %stride{block}",
        f"%step64{block} = OpUConvert %ulong %step{block}",
        f"%len64{block} = OpUConvert %ulong %len{block}",
        f"%extent{block} = OpIMul %ulong %step64{block} %len64{block}",
        f"%ok{block} = OpUGreaterThanEqual %bool %extent{block} %bytes{start + 16 * rows_count}",
        f"OpSelectionMerge %valid{block} None",
        f"OpBranchConditional %ok{block} %valid{block} %empty{block}",
        f"%empty{block} = OpLabel",
        "OpStore %position %outside", "OpStore %o0 %zeros", "OpStore %o1 %zeros", "OpReturn",
        f"%valid{block} = OpLabel",
        f"%lo{block} = OpCompositeExtract %uint %ds{block} 0",
        f"%hi{block} = OpCompositeExtract %uint %ds{block} 1",
        f"%h16{block} = OpBitwiseAnd %uint %hi{block} %mask",
        f"%h64{block} = OpUConvert %ulong %h16{block}",
        f"%l64{block} = OpUConvert %ulong %lo{block}",
        f"%upper{block} = OpShiftLeftLogical %ulong %h64{block} %count",
        f"%raw{block} = OpBitwiseOr %ulong %upper{block} %l64{block}",
        f"%left{block} = OpShiftLeftLogical %ulong %raw{block} %sixteen",
        f"%off{block} = OpShiftRightArithmetic %ulong %left{block} %sixteen",
        f"%base{block} = OpIAdd %ulong %heap %off{block}",
    ))
    offsets.add(start + 16 * rows_count)
    for row in range(rows_count):
        offset = start + 16 * row
        offsets.add(offset)
        name = f"{block}{row}"
        memory.extend((f"%addr{name} = OpIAdd %ulong %base{block} %bytes{offset}",
                       f"%ptr{name} = OpConvertUToPtr %pRow %addr{name}",
                       f"%{name} = OpLoad %v4 %ptr{name} Aligned 4"))
constants = [f"%k{k} = OpConstant %uint {k}" for k in (10, *range(12, 32))]
constants.extend(f"%bytes{i} = OpConstant %ulong {i}" for i in sorted(offsets))
video = video.replace("; VIDEO_MEMORY_ROWS", "\n".join(memory)).replace("; VIDEO_PUSH_ROWS", "\n".join(push))
for name, offset in (("video", 192), ("video-noalpha", 160)):
    modules[name] = video.replace("; VIDEO_CONSTANTS", "\n".join(
        [*constants, f"%viewOffset = OpConstant %ulong {offset}"]))


fragment = (sources / "video-color.frag.spvasm").read_text()
registers = (0, 1, 2, 3, 4, 5, 6, 7, 11)
fragment = fragment.replace("; VIDEO_COLOR_REGISTERS", "\n".join(
    f"%reg{r} = OpConstant %uint {r}" for r in registers))
loads, planes, coefficients, channels = [], [], [], []
for r in registers:
    loads.extend((f"%ptr{r} = OpAccessChain %wordPtr %pc %zero %reg{r}",
                  f"%word{r} = OpLoad %uint %ptr{r}"))
for i, coords in enumerate(("xy", "zw", "zw")):
    component = f"%fetched{i}" if i else "%plane0"
    if i:
        planes.extend((f"%have{i} = OpINotEqual %bool %word{i} %zero",
                       f"OpSelectionMerge %end{i} None",
                       f"OpBranchConditional %have{i} %read{i} %neutral{i}",
                       f"%read{i} = OpLabel"))
    planes.extend((
        f"%ip{i} = OpAccessChain %imagePtr %images %word{i}",
        f"%im{i} = OpLoad %image %ip{i}",
        f"%size{i} = OpImageQuerySizeLod %i2 %im{i} %level",
        f"%floatSize{i} = OpConvertSToF %f2 %size{i}",
        f"%texel{i} = OpFMul %f2 %{coords} %floatSize{i}",
        f"%ij{i} = OpConvertFToS %i2 %texel{i}",
        f"%last{i} = OpISub %i2 %size{i} %ones",
        f"%at{i} = OpExtInst %i2 %glsl SClamp %ij{i} %zeros %last{i}",
        f"%sample{i} = OpImageFetch %f4 %im{i} %at{i} Lod %level",
        f"{component} = OpCompositeExtract %float %sample{i} 0",
    ))
    if i:
        planes.extend((f"OpBranch %end{i}", f"%neutral{i} = OpLabel", f"OpBranch %end{i}",
                       f"%end{i} = OpLabel", f"%plane{i} = OpPhi %float {component} %read{i} %half %neutral{i}"))
for i, reg in enumerate(registers[3:]):
    coefficients.extend((f"%pair{i} = OpExtInst %f2 %glsl UnpackSnorm2x16 %word{reg}",
                         f"%scaled{i} = OpVectorTimesScalar %f2 %pair{i} %four"))
    for k in range(2):
        coefficients.append(f"%coeff{2*i+k} = OpCompositeExtract %float %scaled{i} {k}")
for i in range(3):
    row = " ".join(f"%coeff{4*i+k}" for k in range(4))
    channels.extend((f"%row{i} = OpCompositeConstruct %f4 {row}",
                     f"%channel{i} = OpDot %float %row{i} %terms"))
for name, lines in (("VIDEO_COLOR_LOADS", loads), ("VIDEO_PLANES", planes),
                    ("VIDEO_COEFFICIENTS", coefficients), ("VIDEO_CHANNELS", channels)):
    fragment = fragment.replace("; " + name, "\n".join(lines))
modules["video-color"] = fragment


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
