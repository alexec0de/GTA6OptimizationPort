@echo off
setlocal EnableExtensions
cd /d "%~dp0" || exit /b 1
set "VSTOOLS=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSTOOLS%" goto :novs
for /f "usebackq delims=" %%I in (`"%VSTOOLS%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%I"
if not defined VSROOT goto :novs
call "%VSROOT%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set "PATH=%VSROOT%\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;%VSROOT%\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
chcp 65001 >nul
if not exist ".build" mkdir ".build" || exit /b 1
cl /nologo /std:c++17 /O2 /EHsc /utf-8 /W4 /DUNICODE /D_UNICODE /DNOMINMAX src\splash.cpp /Fo.build\splash.obj /Fe.build\GTA6-Splash.exe /link /SUBSYSTEM:WINDOWS user32.lib gdi32.lib gdiplus.lib ole32.lib shlwapi.lib xmllite.lib shell32.lib || exit /b 1
if /I "%~1"=="splash" exit /b 0
if not exist "vendor\leonida\runtime\CMakeLists.txt" git submodule update --init vendor/leonida || exit /b 1
for %%P in (mesh-signature-diagnostic frontend-native-shaders ui-table-trace frontend-missing-dispatch initial-window-size loading-intro console-heap-page-compare startup-shader-misses menu-keyboard video-writeback software-cached-graphics performance-hud changed-heap-ranges gpu-frontend-signature gpu-alpha-target gpu-alpha-console-size gpu-push-address-tail gpu-menu-frame menu-plane-readback gpu-menu-upload gpu-scaleform-shaders gpu-geometry-input gpu-menu-clip gpu-menu-matrix startup-allocation-result gpu-movie-output story-texture-profile graphics-bc7-tolerance native-graphics-base-stream story-value-waits gpu-ui-submit-refresh story-draw-sample story-bc7-capture descriptor-copy-count descriptor-watched-write descriptor-first-slot descriptor-free-head null-virtual-call-mapping wait-readable-value mapped-descriptor-table unaligned-stack-trace queue-release-deadline placed-sampled-image-pool descriptor-table-relocation pending-texture-trace) do (
    git -C vendor\leonida apply --reverse --check "%CD%\patches\%%P.patch" 2>nul
    if errorlevel 1 git -C vendor\leonida apply "%CD%\patches\%%P.patch" || exit /b 1
)
cmake -S vendor/leonida/runtime -B .build/runtime -G Ninja -DCMAKE_BUILD_TYPE=Release -DLEONIDA_REQUIRE_VULKAN=ON -DLEONIDA_VULKAN_HEADERS_FETCH=ON -DLEONIDA_D3D12_SHIM_TESTS=ON -DLEONIDA_SDL3_FETCH=ON || exit /b 1
cmake --build .build/runtime --parallel 4 --target gta6rt bink_play bcpack_history_train || exit /b 1
exit /b 0
:novs
echo Install Visual Studio C++ x64 Build Tools, CMake tools and Windows SDK 10.0.26100 or newer.
exit /b 1
