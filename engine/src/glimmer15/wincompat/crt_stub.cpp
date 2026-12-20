// Debug-CRT report stubs for release static-CRT links on Windows.
// Some MSVC STL/PPL headers reference _CrtDbgReport* even in release builds;
// the static release CRT (libcmt) does not provide them.
extern "C" {

int _CrtDbgReport(int reportType, const char* /*fileName*/, int /*lineNumber*/,
                  const char* /*moduleName*/, const char* /*format*/, ...) {
    (void)reportType;
    return 1;
}

int _CrtDbgReportW(int reportType, const wchar_t* /*fileName*/, int /*lineNumber*/,
                   const wchar_t* /*moduleName*/, const wchar_t* /*format*/, ...) {
    (void)reportType;
    return 1;
}

int _CrtDbgReportA(int reportType, const char* /*fileName*/, int /*lineNumber*/,
                   const char* /*moduleName*/, const char* /*format*/, ...) {
    (void)reportType;
    return 1;
}

}