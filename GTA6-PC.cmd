@echo off
setlocal EnableExtensions
cd /d "%~dp0" || exit /b 1
if not defined GTA6_GAME_DIR set /p GTA6_GAME_DIR=<game-dir.txt
if not exist "%GTA6_GAME_DIR%\MicrosoftGame.Config" (
    echo Package missing. Set its path in game-dir.txt or GTA6_GAME_DIR.
    exit /b 2
)
if /i "%~1"=="splash" goto :splash
if /i "%~1"=="intro" goto :intro
if /i "%~1"=="gpu" goto :hardware
if /i "%~1"=="low" goto :low
if /i "%~1"=="fast" goto :fast
if /i "%~1"=="cpu" goto :software
if not "%~1"=="" if /i not "%~1"=="boot" (
    echo Usage: GTA6-PC.cmd [boot ^| fast ^| low ^| gpu ^| cpu ^| splash ^| intro]
    exit /b 2
)
if defined VK_DRIVER_FILES goto :boot
if defined VK_ICD_FILENAMES goto :boot
if exist "local\software-vulkan.txt" goto :low
goto :boot
:hardware
if not defined GTA6_MAPPED_DESCRIPTOR_TABLE set "GTA6_MAPPED_DESCRIPTOR_TABLE=1"
if not defined GTA6_CAPTURE_STORY_LOAD set "GTA6_CAPTURE_STORY_LOAD=1"
if not defined LEONIDA_SLOT31_CPU_TWIN set "LEONIDA_SLOT31_CPU_TWIN=1"
if "%GTA6_FULL_VALUE_WAITS%"=="1" if not defined LEONIDA_VALUE_WAIT_TIMEOUT_MS set "LEONIDA_VALUE_WAIT_TIMEOUT_MS=2000"
if not defined GTA6_APPROXIMATE_GRAPHICS_BC7 set "GTA6_APPROXIMATE_GRAPHICS_BC7=1"
rem The story load exhausts the default 64 MiB of GPU-visible title windows.
if not defined LEONIDA_TITLE_WINDOWS_MB set "LEONIDA_TITLE_WINDOWS_MB=96"
if not defined LEONIDA_POOL_ZERO_PAGES set "LEONIDA_POOL_ZERO_PAGES=1"
if not defined GTA6_GPU_MENU_MATRIX set "GTA6_GPU_MENU_MATRIX=1"
if not defined LEONIDA_REFRESH_PER_FRAME set "LEONIDA_REFRESH_PER_FRAME=1"
if not defined GTA6_GPU_COPY_GEOMETRY set "GTA6_GPU_COPY_GEOMETRY=1"
if not defined LEONIDA_CACHED_GRAPHICS_RAM set "LEONIDA_CACHED_GRAPHICS_RAM=1"
if not defined GTA6_GPU_MENU_SHADERS set "GTA6_GPU_MENU_SHADERS=%CD%\src\menu-shaders"
if not defined LEONIDA_COMPUTE_WARMUP set "LEONIDA_COMPUTE_WARMUP=0"
if not defined GTA6_GPU_UI_UPLOAD_SHADOW set "GTA6_GPU_UI_UPLOAD_SHADOW=1"
if not defined GTA6_GPU_ALPHA_TARGET set "GTA6_GPU_ALPHA_TARGET=1"
if not defined GTA6_GPU_MESH_SIGNATURE set "GTA6_GPU_MESH_SIGNATURE=1"
if not defined LEONIDA_DEVICE_TYPE set "LEONIDA_DEVICE_TYPE=6"
if not defined LEONIDA_PROBE_SKIP_MISSING_DISPATCH set "LEONIDA_PROBE_SKIP_MISSING_DISPATCH=1"
set "VK_DRIVER_FILES="
set "VK_ICD_FILENAMES="
goto :boot
:low
if not defined LEONIDA_WINDOW set "LEONIDA_WINDOW=640x360"
if not defined LP_PERF set "LP_PERF=no_linear,no_mip_linear"
if not defined LP_NUM_THREADS set "LP_NUM_THREADS=6"
if not defined LEONIDA_CACHED_GRAPHICS_RAM set "LEONIDA_CACHED_GRAPHICS_RAM=1"
if not defined GTA6_NEAREST_PRESENT set "GTA6_NEAREST_PRESENT=1"
if not defined LEONIDA_TITLE_TEXTURE_PERIOD_MS set "LEONIDA_TITLE_TEXTURE_PERIOD_MS=300"
if not defined LEONIDA_TITLE_TEXTURE_FILL_MS set "LEONIDA_TITLE_TEXTURE_FILL_MS=3"
if not defined LEONIDA_TITLE_VIEW_REFRESH_MS set "LEONIDA_TITLE_VIEW_REFRESH_MS=33"
:fast
if not defined LEONIDA_XMEM_BACKING_DIR if exist "%CD%\local\fast-xmem-dir.txt" set "GTA6_USE_FAST_XMEM=1"
if not defined LEONIDA_DEVICE_TYPE set "LEONIDA_DEVICE_TYPE=6"
if not defined LEONIDA_WINDOW set "LEONIDA_WINDOW=960x540"
if not defined LEONIDA_REFRESH_PER_FRAME set "LEONIDA_REFRESH_PER_FRAME=2"
if not defined LEONIDA_TITLE_TEXTURE_PERIOD_MS set "LEONIDA_TITLE_TEXTURE_PERIOD_MS=100"
if not defined LP_NUM_THREADS set "LP_NUM_THREADS=4"
:software
set "VK_DRIVER_FILES=%CD%\.build\mesa\x64\lvp_icd.x86_64.json"
if not exist "%VK_DRIVER_FILES%" (
    echo Missing software Vulkan driver. Run python tools\prepare_frontend.py --software.
    exit /b 2
)
if not defined LEONIDA_PROBE_SKIP_MISSING_DISPATCH set "LEONIDA_PROBE_SKIP_MISSING_DISPATCH=1"
if not defined LEONIDA_IMPORT_BELOW_ARENA set "LEONIDA_IMPORT_BELOW_ARENA=1"
if not defined LEONIDA_COMPUTE_WARMUP set "LEONIDA_COMPUTE_WARMUP=0"
echo Vulkan renderer: Mesa llvmpipe on the CPU.
:boot
if not exist ".build\runtime\gta6rt.exe" goto :nobuild
if not exist "%GTA6_GAME_DIR%\game_scarlett_master.exe" (
    echo game_scarlett_master.exe is missing from the package.
    exit /b 2
)
if not exist "local" mkdir "local" || exit /b 1
:runfolder
set "RUN=%CD%\local\runs\%RANDOM%-%RANDOM%"
if exist "%RUN%" goto :runfolder
mkdir "%RUN%" || exit /b 1
if not defined GTA6_WINDOW_TITLE set "GTA6_WINDOW_TITLE=GTA VI on PC"
if not defined LEONIDA_TITLE_HUD set "LEONIDA_TITLE_HUD=1"
if not defined LEONIDA_WINDOW set "LEONIDA_WINDOW=1280x720"
if not defined LEONIDA_PACKAGE_SPLASH set "LEONIDA_PACKAGE_SPLASH=0"
if not defined LEONIDA_SHADERS if exist "local\shader-work\shaders\spirv\index.json" set "LEONIDA_SHADERS=%CD%\local\shader-work\shaders\spirv"
if not defined LEONIDA_DSTORAGE_HISTORY if not exist "%LEONIDA_SHADERS%\..\bcpack\history.bcph" if exist "local\shader-work\frontend-bcpack\history.bcph" set "LEONIDA_DSTORAGE_HISTORY=%CD%\local\shader-work\frontend-bcpack\history.bcph"
if not defined LEONIDA_SAVE_DIR set "LEONIDA_SAVE_DIR=%CD%\local\saves"
if not defined LEONIDA_XMEM_BACKING_DIR set "LEONIDA_XMEM_BACKING_DIR=%CD%\local\xmem"
if not exist "%LEONIDA_XMEM_BACKING_DIR%" mkdir "%LEONIDA_XMEM_BACKING_DIR%" || exit /b 1
echo Keyboard: F2 or Y = select account, Enter = PLAYER / confirm, arrows = navigate, Backspace = back.
echo Boot trace and runtime log: "%RUN%"
if "%GTA6_BOOT_INTRO%"=="0" goto :directgame
if not exist ".build\runtime\bink_play.exe" goto :directgame
where python >nul 2>nul || goto :directgame
python -I "%CD%\tools\launch_with_intro.py" "%GTA6_GAME_DIR%" "%RUN%"
goto :gameresult
:directgame
".build\runtime\gta6rt.exe" --first-run-ui "%GTA6_GAME_DIR%\game_scarlett_master.exe" --overlay "%CD%\local\overlay" --trace "%RUN%\boot.jsonl" >"%RUN%\modules.log" 2>"%RUN%\runtime.log"
:gameresult
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Runtime exited with code %RC%. See "%RUN%\runtime.log".
if not "%RC%"=="0" findstr /l /c:"CreateCommandSignature(DISPATCH_MESH): selected Vulkan device has no mesh shader support" "%RUN%\runtime.log" >nul && echo This GPU rejected the game's mesh command signature. Try GTA6-PC.cmd cpu.
exit /b %RC%
:splash
if not exist ".build\GTA6-Splash.exe" goto :nobuild
start "" /wait ".build\GTA6-Splash.exe" "%GTA6_GAME_DIR%"
exit /b %ERRORLEVEL%
:intro
if not exist ".build\runtime\bink_play.exe" goto :nobuild
python -I "vendor\leonida\tools\bink_play.py" Stinger/RSG_STINGER.bk2 --game-dir "%GTA6_GAME_DIR%" --exe "%CD%\.build\runtime\bink_play.exe"
exit /b %ERRORLEVEL%
:nobuild
echo Run Build.cmd to build the Windows executables.
exit /b 2
