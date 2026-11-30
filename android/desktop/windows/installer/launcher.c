/*
 * Streaminc.exe: starts Streaminc with the Java that comes with it (runtime\bin\javaw.exe), without a console
 * window. Layout of the install folder:  Streaminc.exe, app\Streaminc.jar, runtime\ (Java).
 * Build (Linux):  x86_64-w64-mingw32-gcc -municode -mwindows -O2 -o Streaminc.exe launcher.c launcher.res.o
 */
#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR args, int show) {
    (void)inst; (void)prev; (void)show;
    wchar_t dir[MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, dir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 1;
    wchar_t *slash = wcsrchr(dir, L'\\');
    if (slash) *slash = 0;

    wchar_t java[MAX_PATH + 64], jar[MAX_PATH + 64];
    _snwprintf(java, MAX_PATH + 64, L"%ls\\runtime\\bin\\javaw.exe", dir);
    _snwprintf(jar, MAX_PATH + 64, L"%ls\\app\\Streaminc.jar", dir);
    if (GetFileAttributesW(java) == INVALID_FILE_ATTRIBUTES || GetFileAttributesW(jar) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"Streaminc is incomplete. Please run Streaminc-Setup.exe again.", L"Streaminc", MB_ICONERROR);
        return 1;
    }
    wchar_t cmd[4 * MAX_PATH + 1024];
    _snwprintf(cmd, sizeof cmd / sizeof cmd[0],
               L"\"%ls\" -Xmx1g -Dstreaminc.installed=true -Dsun.java2d.d3d=false -jar \"%ls\" %ls",
               java, jar, args ? args : L"");
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof si);
    si.cb = sizeof si;
    ZeroMemory(&pi, sizeof pi);
    if (!CreateProcessW(java, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"Couldn't start Streaminc (Java).", L"Streaminc", MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
