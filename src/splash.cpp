#include <windows.h>
#include <gdiplus.h>
#include <shlwapi.h>
#include <xmllite.h>
#include <wrl/client.h>
#include <shellapi.h>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <string>
#include <stdexcept>
#include <string_view>

using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;

namespace {
fs::path configured_game() {
    std::wstring exe(32768, L'\0');
    const DWORD length = GetModuleFileNameW(nullptr, exe.data(), static_cast<DWORD>(exe.size()));
    if (!length || length >= exe.size()) throw std::runtime_error("application path");
    exe.resize(length);
    const auto project = fs::path(exe).parent_path().parent_path();
    std::ifstream config(project / L"game-dir.txt");
    std::string directory;
    if (!std::getline(config, directory) || directory.empty()) throw std::runtime_error("game directory");
    return fs::u8path(directory);
}

struct Splash {
    HDC source = nullptr;
    HBITMAP bitmap = nullptr;
    HGDIOBJ previous = nullptr;
    int width = 0;
    int height = 0;

    ~Splash() {
        if (previous) SelectObject(source, previous);
        if (source) DeleteDC(source);
        if (bitmap) DeleteObject(bitmap);
    }
};

fs::path splash_path(const fs::path& game) {
    const auto root = fs::canonical(game);
    ComPtr<IStream> stream;
    ComPtr<IXmlReader> reader;
    if (FAILED(SHCreateStreamOnFileEx((root / L"MicrosoftGame.Config").c_str(),
                STGM_READ | STGM_SHARE_DENY_NONE, FILE_ATTRIBUTE_NORMAL, FALSE, nullptr, &stream)) ||
        FAILED(CreateXmlReader(IID_PPV_ARGS(&reader), nullptr)) || FAILED(reader->SetInput(stream.Get())))
        throw std::runtime_error("manifest");

    XmlNodeType type;
    while (reader->Read(&type) == S_OK) {
        const wchar_t* name = nullptr;
        const wchar_t* value = nullptr;
        if (type != XmlNodeType_Element || FAILED(reader->GetLocalName(&name, nullptr)) ||
            std::wstring_view(name) != L"ShellVisuals" ||
            reader->MoveToAttributeByName(L"SplashScreenImage", nullptr) != S_OK ||
            FAILED(reader->GetValue(&value, nullptr))) continue;
        const fs::path asset(value);
        if (asset.empty() || asset.has_root_path()) break;
        const auto file = fs::canonical(root / asset);
        const auto relative = file.lexically_relative(root);
        if (relative.empty() || *relative.begin() == L".." || !fs::is_regular_file(file)) break;
        return file;
    }
    throw std::runtime_error("splash");
}

bool load_image(const fs::path& path, Splash& splash) {
    Gdiplus::Bitmap image(path.c_str());
    splash.width = static_cast<int>(image.GetWidth());
    splash.height = static_cast<int>(image.GetHeight());
    if (splash.width <= 0 || splash.height <= 0 || splash.width > 8192 || splash.height > 8192 ||
        image.GetHBITMAP(Gdiplus::Color(255, 0, 0, 0), &splash.bitmap) != Gdiplus::Ok) return false;
    splash.source = CreateCompatibleDC(nullptr);
    if (!splash.source) return false;
    splash.previous = SelectObject(splash.source, splash.bitmap);
    return splash.previous != nullptr && splash.previous != HGDI_ERROR;
}

LRESULT CALLBACK window_proc(HWND window, UINT message, WPARAM key, LPARAM data) {
    switch (message) {
    case WM_NCCREATE:
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(
            reinterpret_cast<CREATESTRUCTW*>(data)->lpCreateParams));
        break;
    case WM_PAINT: {
        const auto* splash = reinterpret_cast<const Splash*>(GetWindowLongPtrW(window, GWLP_USERDATA));
        PAINTSTRUCT paint{};
        HDC dc = BeginPaint(window, &paint);
        RECT client{};
        GetClientRect(window, &client);
        if (splash && client.right > 0 && client.bottom > 0) {
            const double scale = std::min(double(client.right) / splash->width, double(client.bottom) / splash->height);
            const int w = std::max(1, static_cast<int>(splash->width * scale + 0.5));
            const int h = std::max(1, static_cast<int>(splash->height * scale + 0.5));
            const int x = (client.right - w) / 2, y = (client.bottom - h) / 2;
            SetStretchBltMode(dc, HALFTONE);
            SetBrushOrgEx(dc, 0, 0, nullptr);
            StretchBlt(dc, x, y, w, h, splash->source, 0, 0, splash->width, splash->height, SRCCOPY);
            ExcludeClipRect(dc, x, y, x + w, y + h);
        }
        FillRect(dc, &client, static_cast<HBRUSH>(GetStockObject(BLACK_BRUSH)));
        EndPaint(window, &paint);
        return 0;
    }
    case WM_ERASEBKGND: return 1;
    case WM_KEYDOWN:
        if (key == VK_ESCAPE) { DestroyWindow(window); return 0; }
        break;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(window, message, key, data);
}

int show(HINSTANCE instance, const fs::path& game) {
    Splash splash;
    if (!load_image(splash_path(game), splash)) throw std::runtime_error("image");
    WNDCLASSW wc{};
    wc.style = CS_HREDRAW | CS_VREDRAW;
    wc.lpfnWndProc = window_proc;
    wc.hInstance = instance;
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.lpszClassName = L"GTA6PackageSplash";
    if (!RegisterClassW(&wc)) throw std::runtime_error("window class");
    RECT work{};
    if (!SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0)) throw std::runtime_error("display");
    const int width = std::min({1280, int((work.right - work.left) * 0.9),
                                int((work.bottom - work.top) * 0.8 * splash.width / splash.height)});
    RECT bounds{0, 0, width, MulDiv(width, splash.height, splash.width)};
    AdjustWindowRect(&bounds, WS_OVERLAPPEDWINDOW, FALSE);
    HWND window = CreateWindowW(wc.lpszClassName, L"GTA VI — заставка пакета Xbox",
        WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, bounds.right - bounds.left, bounds.bottom - bounds.top,
        nullptr, nullptr, instance, &splash);
    if (!window) throw std::runtime_error("window");
    ShowWindow(window, SW_SHOWNORMAL);
    UpdateWindow(window);
    MSG message{};
    BOOL status;
    while ((status = GetMessageW(&message, nullptr, 0, 0)) > 0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    return status < 0 ? 1 : 0;
}
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR, int) {
    SetProcessDPIAware();
    int argc = 0;
    auto args = CommandLineToArgvW(GetCommandLineW(), &argc);
    int result = 1;
    ULONG_PTR token = 0;
    Gdiplus::GdiplusStartupInput startup;
    const HRESULT com = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    if (args && argc <= 2 && SUCCEEDED(com) &&
        Gdiplus::GdiplusStartup(&token, &startup, nullptr) == Gdiplus::Ok) {
        try { result = show(instance, argc == 2 ? fs::path(args[1]) : configured_game()); }
        catch (const std::exception&) {
            MessageBoxW(nullptr, L"Проверьте папку игры, MicrosoftGame.Config и изображение SplashScreenImage.",
                        L"Не удалось открыть заставку", MB_ICONERROR);
        }
        Gdiplus::GdiplusShutdown(token);
    } else {
        MessageBoxW(nullptr, L"Запустите GTA6-PC.cmd splash из папки проекта.",
                    L"GTA VI", MB_ICONERROR);
    }
    if (SUCCEEDED(com)) CoUninitialize();
    if (args) LocalFree(args);
    return result;
}
