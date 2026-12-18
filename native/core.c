#include <Python.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void check(PyStatus status) {
  if (PyStatus_Exception(status))
    Py_ExitStatusException(status);
}
int main(int argc, char **argv) {
  umask(0077);
  char path[PATH_MAX], location[PATH_MAX], part[PATH_MAX];
  uint32_t len = sizeof(path);
  if (_NSGetExecutablePath(path, &len) || !realpath(path, location))
    return 1;
  for (int i = 0; i < 2; ++i) {
    char *end = strrchr(location, '/');
    if (!end)
      return 1;
    *end = 0;
  }
  PyPreConfig pre;
  PyPreConfig_InitIsolatedConfig(&pre);
  pre.utf8_mode = 1;
  check(Py_PreInitialize(&pre));
  PyConfig c;
  PyConfig_InitIsolatedConfig(&c);
  c.parse_argv = 0;
  c.site_import = 0;
  c.write_bytecode = 0;
  c.module_search_paths_set = 1;
  c.optimization_level = 2;
  check(PyConfig_SetBytesArgv(&c, argc, argv));
  check(PyConfig_SetBytesString(&c, &c.home, location));
  check(PyConfig_SetBytesString(&c, &c.program_name, path));
  const char *dirs[] = {"Frameworks", "Resources/runtime.zip",
                        "Resources/monitor.zip"};
  for (int i = 0; i < 3; i++) {
    if (snprintf(part, sizeof(part), "%s/%s", location, dirs[i]) >=
        sizeof(part))
      return 1;
    wchar_t *ws = Py_DecodeLocale(part, NULL);
    if (!ws)
      return 1;
    check(PyWideStringList_Append(&c.module_search_paths, ws));
    PyMem_RawFree(ws);
  }
  check(PyConfig_SetString(&c, &c.run_module, L"agents_watch.portable"));
  check(Py_InitializeFromConfig(&c));
  PyConfig_Clear(&c);
  return Py_RunMain();
}
