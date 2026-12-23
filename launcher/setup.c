/* DeadlockVoiceChatSetup.exe: the one file a Windows user downloads to install the mod.
 *
 * It runs before Python or anything else of the mod is on the PC, so it is a
 * small program of its own. It
 *   1. settles the folder: the one it is in, if that is a copy of the mod,
 *      otherwise one the user chooses, and fetches the mod's code into it;
 *   2. fetches uv, which runs the mod, into tools\uv of that folder and checks
 *      its SHA-256: nothing is installed outside the folder;
 *   3. starts `uv run dlv-install --gui`, the installer's window
 *      (src/deadlock_voice/gui.py), and shows "Getting ready" until it is up.
 * Whatever fails is said in a box, with the log to look at.
 *
 *     DeadlockVoiceChatSetup.exe [--dir FOLDER] [--check]
 *
 * --dir    install into FOLDER without asking
 * --check  do steps 1 and 2 without any window, say what was found, and stop
 *          (the tests on GitHub run this); needs --dir unless it sits in a copy
 *
 * For trying it without the network, two variables name a ZIP on disk to take
 * in place of a download: DLV_SETUP_SOURCE for the code, DLV_SETUP_UV for uv
 * (its checksum is checked all the same).
 *
 * Built by launcher/build.py with the Zig compiler, on any system.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <bcrypt.h>
#include <commctrl.h>
#include <shellapi.h>
#include <shlobj.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <urlmon.h>
#include <wchar.h>
#include <wininet.h>

#include "unzip.h"

#ifndef DLV_VERSION
#define DLV_VERSION "dev" /* build.py gives the release's tag */
#endif
#ifndef DLV_REF
#define DLV_REF "refs/heads/master" /* and the code that belongs to it */
#endif
#define DLV_REPO "the-iron-ryan/deadlock-voice-chat"
#define CODE_URL L"https://github.com/" DLV_REPO "/archive/" DLV_REF ".zip"

/* The uv that is fetched. To move to a newer one, change both lines: the checksum is the
 * .sha256 file next to uv-x86_64-pc-windows-msvc.zip on uv's release page. */
#define UV_VERSION "0.14.0"
#define UV_SHA256 "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
#define UV_URL L"https://github.com/astral-sh/uv/releases/download/" UV_VERSION "/uv-x86_64-pc-windows-msvc.zip"

#define TITLE L"Deadlock Voice Chat Setup"
#define ROOM 1024         /* characters a path may take in here */
#define LONGEST_FOLDER 90 /* of the folder itself: the speech engine's own paths come on top */

#define WM_STAGE (WM_APP + 1) /* lParam: what is being done now */
#define WM_UP (WM_APP + 2)    /* the installer's window is there */
#define WM_ENDED (WM_APP + 3) /* wParam: how it ended; lParam: 1 if g_error says why */

static wchar_t g_dir[ROOM];   /* where the mod is, or goes */
static int g_own;             /* the folder holds the code already and it is not to be replaced */
static wchar_t g_log[ROOM];   /* this program's notes */
static wchar_t g_error[4096]; /* what went wrong, for the box */
static int g_check;
static HWND g_splash, g_stage;
static HFONT g_font, g_bold;
static HBRUSH g_back;
static DWORD g_child; /* uv's process id while the installer is being started */
static int g_code, g_failed;

/* ------------------------------------------------------------------ notes */

static void note(const wchar_t *text) {
    char utf8[3 * 4096 + 4];
    DWORD written;
    HANDLE file, out = GetStdHandle(STD_OUTPUT_HANDLE);
    int len = WideCharToMultiByte(CP_UTF8, 0, text, -1, utf8, sizeof utf8 - 4, NULL, NULL);
    if (len <= 0) return;
    len--; /* the ending zero */
    utf8[len++] = '\r', utf8[len++] = '\n';
    file = CreateFileW(g_log, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file != INVALID_HANDLE_VALUE) {
        WriteFile(file, utf8, (DWORD)len, &written, NULL);
        CloseHandle(file);
    }
    if (g_check && out && out != INVALID_HANDLE_VALUE) WriteFile(out, utf8, (DWORD)len, &written, NULL);
}

static void say(const wchar_t *format, ...) {
    wchar_t text[4096];
    va_list args;
    va_start(args, format);
    _vsnwprintf(text, 4095, format, args);
    va_end(args);
    text[4095] = 0;
    note(text);
}

/* Keep why it failed, for the box at the end. Always 0, so that `return fail(...)` reads well. */
static int fail(const wchar_t *format, ...) {
    va_list args;
    va_start(args, format);
    _vsnwprintf(g_error, 4095, format, args);
    va_end(args);
    g_error[4095] = 0;
    note(g_error);
    return 0;
}

/* ------------------------------------------------------------------ files */

static void join(wchar_t *out, const wchar_t *folder, const wchar_t *name) {
    _snwprintf(out, ROOM - 1, L"%ls\\%ls", folder, name);
    out[ROOM - 1] = 0;
}

static int exists(const wchar_t *path) { return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES; }

static int exists_in(const wchar_t *folder, const wchar_t *name) {
    wchar_t path[ROOM];
    join(path, folder, name);
    return exists(path);
}

static int is_copy(const wchar_t *folder) {
    return exists_in(folder, L"pyproject.toml") && exists_in(folder, L"src\\deadlock_voice\\install.py");
}

static int is_empty(const wchar_t *folder) {
    wchar_t pattern[ROOM];
    WIN32_FIND_DATAW found;
    HANDLE search;
    int empty = 1;
    join(pattern, folder, L"*");
    search = FindFirstFileW(pattern, &found);
    if (search == INVALID_HANDLE_VALUE) return 1;
    do {
        if (wcscmp(found.cFileName, L".") && wcscmp(found.cFileName, L"..")) empty = 0;
    } while (empty && FindNextFileW(search, &found));
    FindClose(search);
    return empty;
}

static int make_folder(const wchar_t *path) {
    int made = SHCreateDirectoryExW(NULL, path, NULL);
    return made == ERROR_SUCCESS || made == ERROR_ALREADY_EXISTS || made == ERROR_FILE_EXISTS;
}

static uint8_t *read_file(const wchar_t *path, size_t *len) {
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    LARGE_INTEGER size;
    uint8_t *data = NULL;
    size_t at = 0;
    if (file == INVALID_HANDLE_VALUE) return NULL;
    if (GetFileSizeEx(file, &size) && size.QuadPart < 0x7FFFFFFF && (data = malloc((size_t)size.QuadPart + 1))) {
        while (at < (size_t)size.QuadPart) {
            DWORD got = 0;
            if (!ReadFile(file, data + at, (DWORD)((size_t)size.QuadPart - at), &got, NULL) || got == 0) break;
            at += got;
        }
        if (at != (size_t)size.QuadPart) {
            free(data);
            data = NULL;
        }
    }
    CloseHandle(file);
    *len = at;
    return data;
}

static int write_file(const wchar_t *path, const uint8_t *data, size_t len) {
    HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    DWORD written = 0;
    int ok;
    if (file == INVALID_HANDLE_VALUE) return 0;
    ok = WriteFile(file, data, (DWORD)len, &written, NULL) && written == len;
    CloseHandle(file);
    return ok;
}

static int sha256(const uint8_t *data, size_t len, char hex[65]) {
    BCRYPT_ALG_HANDLE algorithm;
    BCRYPT_HASH_HANDLE hash;
    uint8_t sum[32];
    int i, ok = 0;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, NULL, 0)) return 0;
    if (!BCryptCreateHash(algorithm, &hash, NULL, 0, NULL, 0, 0)) {
        ok = !BCryptHashData(hash, (PUCHAR)data, (ULONG)len, 0) && !BCryptFinishHash(hash, sum, 32, 0);
        BCryptDestroyHash(hash);
    }
    BCryptCloseAlgorithmProvider(algorithm, 0);
    for (i = 0; ok && i < 32; i++) sprintf(hex + 2 * i, "%02x", sum[i]);
    return ok;
}

/* Unpack an archive that is in memory into a folder. How many files, or -1 with the reason kept. */
static int unpack(const uint8_t *zip, size_t len, const wchar_t *folder, int strip, const wchar_t *what) {
    ZipWalk walk;
    ZipEntry entry;
    char name[512];
    wchar_t wide[512], path[ROOM], parent[ROOM], made[ROOM] = L"";
    int found, files = 0;
    if (zip_open(&walk, zip, len)) return fail(L"%ls is not a ZIP archive that can be read.", what) - 1;
    while ((found = zip_next(&walk, &entry)) == 1) {
        int named = zip_path(&entry, strip, name, sizeof name);
        wchar_t *slash;
        uint8_t *data;
        if (named < 0) return fail(L"%ls holds a file with a name that is not allowed.", what) - 1;
        if (named == 0) continue;
        if (!MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, 512)) continue;
        for (slash = wide; *slash; slash++)
            if (*slash == L'/') *slash = L'\\';
        join(path, folder, wide);
        wcscpy(parent, path);
        *wcsrchr(parent, L'\\') = 0;
        if (wcscmp(parent, made)) {
            if (!make_folder(parent)) return fail(L"The folder\n%ls\ncould not be made.", parent) - 1;
            wcscpy(made, parent);
        }
        data = malloc(entry.size ? entry.size : 1);
        if (!data || zip_read(zip, len, &entry, data)) {
            free(data);
            return fail(L"%ls is damaged: \"%ls\" in it cannot be read. Run this again to fetch it anew.", what,
                        wide) - 1;
        }
        if (!write_file(path, data, entry.size)) {
            free(data);
            return fail(L"The file\n%ls\ncould not be written. If the mod is running, close Deadlock and try "
                        L"again; otherwise check that the disk is not full.", path) - 1;
        }
        free(data);
        files++;
    }
    if (found < 0) return fail(L"%ls is damaged. Run this again to fetch it anew.", what) - 1;
    return files;
}

/* ------------------------------------------------------------ processes */

/* Start a program without a console window, its output going to `out`. Its handle, or NULL. */
static HANDLE start(const wchar_t *command, const wchar_t *folder, HANDLE out, DWORD *id) {
    STARTUPINFOW how = {0};
    PROCESS_INFORMATION made;
    wchar_t line[2 * ROOM];
    how.cb = sizeof how;
    how.dwFlags = STARTF_USESTDHANDLES;
    how.hStdOutput = how.hStdError = out;
    wcsncpy(line, command, 2 * ROOM - 1); /* CreateProcessW writes into it */
    line[2 * ROOM - 1] = 0;
    if (!CreateProcessW(NULL, line, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, folder, &how, &made)) return NULL;
    CloseHandle(made.hThread);
    if (id) *id = made.dwProcessId;
    return made.hProcess;
}

/* A file that a started program can write its output to. */
static HANDLE output_file(const wchar_t *path) {
    SECURITY_ATTRIBUTES inherited = {sizeof inherited, NULL, TRUE};
    return CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &inherited, CREATE_ALWAYS,
                       FILE_ATTRIBUTE_NORMAL, NULL);
}

/* The end of a text file, as wide text, for showing why something failed. */
static void tail_of(const wchar_t *path, wchar_t *out, int room) {
    size_t len = 0, from;
    uint8_t *data = read_file(path, &len);
    out[0] = 0;
    if (!data) return;
    from = len > 700 ? len - 700 : 0;
    while (from && from < len && data[from - 1] != '\n') from++; /* from the start of a line */
    if (from >= len) from = len > 700 ? len - 700 : 0;
    data[len] = 0;
    MultiByteToWideChar(CP_UTF8, 0, (char *)data + from, -1, out, room);
    out[room - 1] = 0;
    free(data);
}

/* -------------------------------------------------------------- the steps */

static int from_variable(const wchar_t *variable, wchar_t *path) {
    DWORD len = GetEnvironmentVariableW(variable, path, ROOM);
    return len > 0 && len < ROOM;
}

static int fetch(const wchar_t *url, const wchar_t *variable, const wchar_t *file, const wchar_t *what,
                 uint8_t **data, size_t *len) {
    wchar_t path[ROOM], temp[ROOM];
    HRESULT result;
    if (from_variable(variable, path)) {
        say(L"%ls: taken from %ls", what, path);
    } else {
        if (!GetTempPathW(ROOM - 64, temp)) return fail(L"There is no folder for temporary files.");
        _snwprintf(path, ROOM - 1, L"%ls%ls", temp, file);
        path[ROOM - 1] = 0;
        DeleteUrlCacheEntryW(url); /* or a copy from an earlier day may be handed over */
        result = URLDownloadToFileW(NULL, url, path, 0, NULL);
        if (FAILED(result))
            return fail(L"%ls could not be downloaded from\n%ls\n(error 0x%08lX).\n\nCheck the internet "
                        L"connection and run this again.", what, url, (unsigned long)result);
        say(L"%ls: downloaded from %ls", what, url);
    }
    *data = read_file(path, len);
    if (!*data) return fail(L"%ls could not be read from\n%ls", what, path);
    return 1;
}

static int get_code(void) {
    uint8_t *zip;
    size_t len;
    int files;
    if (g_own) {
        say(L"code: this folder is a copy of the mod and is used as it is");
        return 1;
    }
    if (!fetch(CODE_URL, L"DLV_SETUP_SOURCE", L"dlv-setup-code.zip", L"The mod's code", &zip, &len)) return 0;
    files = unpack(zip, len, g_dir, 1, L"The mod's code"); /* GitHub puts it all in one folder */
    free(zip);
    if (files < 0) return 0;
    say(L"code: %d files unpacked", files);
    if (!is_copy(g_dir)) return fail(L"What was downloaded is not the mod's code: nothing to install from.");
    return 1;
}

static int get_uv(void) {
    wchar_t folder[ROOM];
    uint8_t *zip;
    size_t len;
    char sum[65];
    int files;
    if (exists_in(g_dir, L"tools\\uv\\uv.exe")) {
        say(L"uv: already there");
        return 1;
    }
    if (!fetch(UV_URL, L"DLV_SETUP_UV", L"dlv-setup-uv.zip", L"uv", &zip, &len)) return 0;
    if (!sha256(zip, len, sum) || strcmp(sum, UV_SHA256)) {
        free(zip);
        return fail(L"The download of uv is not the file it should be (its checksum is wrong), so it was "
                    L"not used.\n\nRun this again; if it happens again, the download is being changed on the way.");
    }
    join(folder, g_dir, L"tools\\uv");
    files = unpack(zip, len, folder, 0, L"uv");
    free(zip);
    if (files < 0) return 0;
    if (!exists_in(g_dir, L"tools\\uv\\uv.exe")) return fail(L"The download of uv has no uv.exe in it.");
    say(L"uv: %hs unpacked, checksum right", UV_VERSION);
    return 1;
}

/* For --check: have the uv that was fetched say its version. */
static int ask_uv(void) {
    wchar_t command[2 * ROOM];
    SECURITY_ATTRIBUTES inherited = {sizeof inherited, NULL, TRUE};
    HANDLE read_end, write_end, uv;
    char said[256] = "";
    DWORD got = 0, code = 1;
    if (!CreatePipe(&read_end, &write_end, &inherited, 0)) return fail(L"No pipe could be made.");
    SetHandleInformation(read_end, HANDLE_FLAG_INHERIT, 0);
    _snwprintf(command, 2 * ROOM - 1, L"\"%ls\\tools\\uv\\uv.exe\" --version", g_dir);
    uv = start(command, g_dir, write_end, NULL);
    CloseHandle(write_end);
    if (!uv) {
        CloseHandle(read_end);
        return fail(L"The uv that was fetched does not start (error %lu).", GetLastError());
    }
    ReadFile(read_end, said, sizeof said - 1, &got, NULL);
    said[got] = 0;
    WaitForSingleObject(uv, 30000);
    GetExitCodeProcess(uv, &code);
    CloseHandle(uv);
    CloseHandle(read_end);
    while (got && (said[got - 1] == '\n' || said[got - 1] == '\r')) said[--got] = 0;
    say(L"uv says: %hs", said);
    return code == 0 ? 1 : fail(L"The uv that was fetched ended with code %lu.", code);
}

static void stage(const wchar_t *text) {
    say(L"%ls", text);
    PostMessageW(g_splash, WM_STAGE, 0, (LPARAM)text);
}

/* Open the installer's window and wait until it is closed. How it ended. */
static int run_installer(void) {
    wchar_t command[2 * ROOM], logs[ROOM], log[ROOM], name[64], last[1024];
    HANDLE up, out, uv, both[2];
    DWORD waited, code = 1;
    join(logs, g_dir, L"data\\logs");
    make_folder(logs);
    join(log, logs, L"setup.log");
    out = output_file(log);
    _snwprintf(name, 63, L"DlvSetupWindowUp-%lu", GetCurrentProcessId());
    up = CreateEventW(NULL, TRUE, FALSE, name);
    SetEnvironmentVariableW(L"DLV_SPLASH_EVENT", name); /* gui.py sets it once its window is shown */
    SetEnvironmentVariableW(L"UV_PYTHON_PREFERENCE", L"only-managed"); /* uv's own Python: it has the window toolkit */
    _snwprintf(command, 2 * ROOM - 1, L"\"%ls\\tools\\uv\\uv.exe\" run dlv-install --gui", g_dir);
    uv = start(command, g_dir, out, &g_child);
    if (out != INVALID_HANDLE_VALUE) CloseHandle(out);
    if (!uv) {
        fail(L"uv could not be started (error %lu).", GetLastError());
        return 1;
    }
    both[0] = up, both[1] = uv;
    waited = WaitForMultipleObjects(2, both, FALSE, INFINITE);
    g_child = 0;
    if (waited == WAIT_OBJECT_0) {
        PostMessageW(g_splash, WM_UP, 0, 0);
        WaitForSingleObject(uv, INFINITE);
    }
    GetExitCodeProcess(uv, &code);
    CloseHandle(uv);
    if (waited != WAIT_OBJECT_0 && code != 0) { /* it ended before there was a window to say why */
        tail_of(log, last, 1024);
        fail(L"The installer could not be opened (code %lu). The last it said:\n\n%ls\n\nAll of it is in\n%ls\n\n"
             L"Running this again carries on from where it stopped.", code, last, log);
    }
    say(L"the installer ended with code %lu", code);
    return (int)code;
}

static DWORD WINAPI work(void *unused) {
    int code = 1;
    (void)unused;
    stage(L"Downloading Deadlock Voice Chat ...");
    if (get_code()) {
        stage(L"Downloading uv, the program that runs it ...");
        if (get_uv()) {
            stage(L"Getting Python and the mod's own packages.\nThe first time, this takes a few minutes ...");
            code = run_installer();
        }
    }
    PostMessageW(g_splash, WM_ENDED, (WPARAM)code, g_error[0] != 0);
    return 0;
}

/* -------------------------------------------------------------- the folder */

static void remember_folder(void) {
    HKEY key;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\DeadlockVoiceChat", 0, NULL, 0, KEY_SET_VALUE, NULL, &key,
                        NULL)) return;
    RegSetValueExW(key, L"InstallDir", 0, REG_SZ, (const BYTE *)g_dir, (DWORD)((wcslen(g_dir) + 1) * sizeof(wchar_t)));
    RegCloseKey(key);
}

static int remembered_folder(wchar_t *folder) {
    DWORD bytes = (ROOM - 1) * sizeof(wchar_t);
    folder[0] = 0;
    return !RegGetValueW(HKEY_CURRENT_USER, L"Software\\DeadlockVoiceChat", L"InstallDir", RRF_RT_REG_SZ, NULL,
                         folder, &bytes) && folder[0];
}

static int plain_letters(const wchar_t *text) {
    for (; *text; text++)
        if (*text > 126) return 0;
    return 1;
}

/* The folder to offer first: in the user's own folder, or on the system's drive where the user's
 * name has letters outside plain ASCII: the speech engine's many parts have not been tried with those. */
static void usual_folder(wchar_t *folder) {
    wchar_t home[ROOM], drive[16];
    if (GetEnvironmentVariableW(L"USERPROFILE", home, ROOM - 32) && plain_letters(home)) {
        join(folder, home, L"DeadlockVoiceChat");
    } else {
        if (!GetEnvironmentVariableW(L"SystemDrive", drive, 16)) wcscpy(drive, L"C:");
        join(folder, drive, L"DeadlockVoiceChat");
    }
}

static int browse(wchar_t *folder) {
    BROWSEINFOW ask = {0};
    LPITEMIDLIST picked;
    int ok;
    ask.lpszTitle = L"Choose where Deadlock Voice Chat goes. A folder named DeadlockVoiceChat is made there, "
                    L"unless the one you pick is empty.";
    ask.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE;
    picked = SHBrowseForFolderW(&ask);
    if (!picked) return 0;
    ok = SHGetPathFromIDListW(picked, folder);
    CoTaskMemFree(picked);
    return ok;
}

/* Settle g_dir. 1, or 0 if the user gave up or it cannot be used (then g_error may say why). */
static int choose_folder(const wchar_t *asked) {
    wchar_t offered[ROOM], text[2 * ROOM], picked[MAX_PATH + 1], *name;
    int answer;
    if (asked) {
        if (!GetFullPathNameW(asked, ROOM, g_dir, NULL)) return fail(L"\"%ls\" is no folder's path.", asked);
    } else {
        GetModuleFileNameW(NULL, g_dir, ROOM);
        if ((name = wcsrchr(g_dir, L'\\'))) *name = 0;
        if (is_copy(g_dir)) {
            g_own = 1; /* it was put into a copy of the mod: that copy is what gets installed */
        } else if (g_check) {
            return fail(L"--check needs --dir FOLDER, unless this program is in a copy of the mod.");
        } else {
            if (!remembered_folder(offered) || !is_copy(offered)) usual_folder(offered);
            for (;;) {
                _snwprintf(text, 2 * ROOM - 1,
                           is_copy(offered)
                               ? L"Deadlock Voice Chat is installed in\n\n    %ls\n\nUpdate it there and open its "
                                 L"installer?\n\nYes: this folder\nNo: choose another folder"
                               : L"Deadlock Voice Chat will be put into\n\n    %ls\n\nThe voices are downloaded "
                                 L"into this folder too: with every hero, it grows to about 40 GB.\n\n"
                                 L"Yes: this folder\nNo: choose another folder",
                           offered);
                text[2 * ROOM - 1] = 0;
                answer = MessageBoxW(NULL, text, TITLE, MB_YESNOCANCEL | MB_ICONQUESTION);
                if (answer == IDCANCEL) return 0;
                if (answer == IDNO) {
                    if (browse(picked)) {
                        if (is_copy(picked) || is_empty(picked)) wcscpy(offered, picked);
                        else join(offered, picked, L"DeadlockVoiceChat");
                    }
                    continue;
                }
                if (wcslen(offered) > LONGEST_FOLDER) {
                    MessageBoxW(NULL, L"That folder's path is too long for some of the files that go into it. "
                                      L"Choose one nearer the top of a drive.", TITLE, MB_ICONWARNING);
                    continue;
                }
                wcscpy(g_dir, offered);
                break;
            }
        }
    }
    if (exists_in(g_dir, L".git")) g_own = 1; /* a developer's checkout is never written over */
    if (!make_folder(g_dir)) return fail(L"The folder\n%ls\ncould not be made. Choose another.", g_dir);
    if (!g_check) remember_folder();
    say(L"folder: %ls%ls", g_dir, g_own ? L" (a copy of the mod)" : L"");
    return 1;
}

/* ------------------------------------------------------- "Getting ready" */

static void stop_child(void) {
    wchar_t command[128];
    HANDLE killer;
    if (!g_child) return;
    _snwprintf(command, 127, L"taskkill.exe /T /F /PID %lu", g_child); /* uv and the Python it started */
    killer = start(command, NULL, NULL, NULL);
    if (killer) {
        WaitForSingleObject(killer, 10000);
        CloseHandle(killer);
    }
}

static LRESULT CALLBACK splash_proc(HWND window, UINT message, WPARAM wide, LPARAM value) {
    switch (message) {
    case WM_STAGE:
        SetWindowTextW(g_stage, (const wchar_t *)value);
        return 0;
    case WM_UP:
        ShowWindow(window, SW_HIDE);
        return 0;
    case WM_ENDED:
        g_code = (int)wide, g_failed = (int)value;
        DestroyWindow(window);
        return 0;
    case WM_CTLCOLORSTATIC:
        SetTextColor((HDC)wide, RGB(0xF0, 0xDE, 0xBF)); /* the logo's cream on its dark card */
        SetBkColor((HDC)wide, RGB(0x33, 0x33, 0x33));
        return (LRESULT)g_back;
    case WM_CLOSE:
        if (MessageBoxW(window, L"Stop setting up Deadlock Voice Chat?\n\nWhat is downloaded stays, and running "
                                L"this again carries on from there.", TITLE, MB_YESNO | MB_ICONQUESTION) == IDYES) {
            say(L"stopped by the user");
            stop_child();
            ExitProcess(1);
        }
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window, message, wide, value);
}

static void show_splash(HINSTANCE instance) {
    WNDCLASSW kind = {0};
    NONCLIENTMETRICSW metrics = {0};
    INITCOMMONCONTROLSEX controls = {sizeof controls, ICC_PROGRESS_CLASS};
    HDC screen = GetDC(NULL);
    int dpi = GetDeviceCaps(screen, LOGPIXELSX), width, height;
    HWND head, bar;
    RECT frame;
    ReleaseDC(NULL, screen);
#define PX(n) MulDiv(n, dpi, 96)
    InitCommonControlsEx(&controls);
    g_back = CreateSolidBrush(RGB(0x33, 0x33, 0x33));
    metrics.cbSize = sizeof metrics;
    SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof metrics, &metrics, 0);
    g_font = CreateFontIndirectW(&metrics.lfMessageFont);
    metrics.lfMessageFont.lfWeight = FW_BOLD;
    metrics.lfMessageFont.lfHeight = metrics.lfMessageFont.lfHeight * 3 / 2;
    g_bold = CreateFontIndirectW(&metrics.lfMessageFont);

    kind.lpfnWndProc = splash_proc;
    kind.hInstance = instance;
    kind.hIcon = LoadIconW(instance, MAKEINTRESOURCEW(1));
    kind.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    kind.hbrBackground = g_back;
    kind.lpszClassName = L"DlvSetup";
    RegisterClassW(&kind);

    frame.left = frame.top = 0, frame.right = PX(460), frame.bottom = PX(170);
    AdjustWindowRect(&frame, WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX, FALSE);
    width = frame.right - frame.left, height = frame.bottom - frame.top;
    g_splash = CreateWindowExW(0, L"DlvSetup", TITLE, WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
                               (GetSystemMetrics(SM_CXSCREEN) - width) / 2, (GetSystemMetrics(SM_CYSCREEN) - height) / 3,
                               width, height, NULL, NULL, instance, NULL);
    head = CreateWindowExW(0, L"STATIC", L"Deadlock Voice Chat", WS_CHILD | WS_VISIBLE, PX(24), PX(20), PX(412), PX(34),
                           g_splash, NULL, instance, NULL);
    g_stage = CreateWindowExW(0, L"STATIC", L"Getting ready ...", WS_CHILD | WS_VISIBLE, PX(24), PX(62), PX(412), PX(48),
                              g_splash, NULL, instance, NULL);
    bar = CreateWindowExW(0, PROGRESS_CLASSW, NULL, WS_CHILD | WS_VISIBLE | PBS_MARQUEE, PX(24), PX(126), PX(412),
                          PX(14), g_splash, NULL, instance, NULL);
    SendMessageW(head, WM_SETFONT, (WPARAM)g_bold, TRUE);
    SendMessageW(g_stage, WM_SETFONT, (WPARAM)g_font, TRUE);
    SendMessageW(bar, PBM_SETMARQUEE, TRUE, 30);
    ShowWindow(g_splash, SW_SHOW);
    UpdateWindow(g_splash);
#undef PX
}

/* ------------------------------------------------------------------ main */

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR line, int show) {
    int count = 0, i;
    wchar_t **words = CommandLineToArgvW(GetCommandLineW(), &count), temp[ROOM];
    const wchar_t *asked = NULL;
    MSG message;
    HANDLE worker;
    (void)previous, (void)line, (void)show;

    for (i = 1; words && i < count; i++) {
        if (!wcscmp(words[i], L"--check")) g_check = 1;
        else if (!wcscmp(words[i], L"--dir") && i + 1 < count) asked = words[++i];
    }
    if (!GetTempPathW(ROOM - 64, temp)) wcscpy(temp, L".\\");
    _snwprintf(g_log, ROOM - 1, L"%lsDeadlockVoiceChatSetup.log", temp);
    DeleteFileW(g_log);
    say(L"Deadlock Voice Chat Setup %hs", DLV_VERSION);
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);

    if (g_check) {
        int ok = choose_folder(asked) && get_code() && get_uv() && ask_uv();
        say(ok ? L"ok" : L"FAILED");
        return ok ? 0 : 1;
    }
    if (!choose_folder(asked)) {
        if (g_error[0]) MessageBoxW(NULL, g_error, TITLE, MB_ICONERROR);
        return 1;
    }
    show_splash(instance);
    worker = CreateThread(NULL, 0, work, NULL, 0, NULL);
    while (GetMessageW(&message, NULL, 0, 0) > 0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    if (worker) CloseHandle(worker);
    if (g_failed) {
        wchar_t text[4096 + ROOM];
        _snwprintf(text, 4096 + ROOM - 1, L"%ls\n\nThis program's own notes are in\n%ls", g_error, g_log);
        text[4096 + ROOM - 1] = 0;
        MessageBoxW(NULL, text, TITLE, MB_ICONERROR);
    }
    return g_code;
}
