#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that the real locale helper receives sed's linker dependencies."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
cc = shlex.split(os.environ.get("CC", "cc"))
with tempfile.TemporaryDirectory(prefix="sed-helper-") as tmp:
    work = Path(tmp)
    (work / "lib").mkdir()
    search = work / "selected libraries"
    search.mkdir()
    (work / "config.h").write_text('#include <locale.h>\n#define setlocale rpl_setlocale\n'
                                  'char *rpl_setlocale (int, const char *);\n')
    (work / "progname.h").write_text("void set_program_name (const char *);\n")
    (work / "gnulib.c").write_text(
        '#include <locale.h>\nvoid set_program_name(const char *p) {(void)p;}\n'
        'extern char *whp_locale_dependency(void);\n'
        'char *rpl_setlocale(int c,const char *s) {(void)c;(void)s;'
        'return whp_locale_dependency();}\n')
    (work / "dependency.c").write_text(
        'char *whp_locale_dependency(void) {static char result[]="C";return result;}\n')
    for name, archive in (("gnulib", work / "lib/libsed.a"),
                          ("dependency", search / "libwhp_locale.a")):
        subprocess.run(cc + ["-c", name + ".c", "-o", name + ".o"], cwd=work, check=True)
        subprocess.run(["ar", "cr", str(archive), name + ".o"], cwd=work, check=True)
        subprocess.run(["ranlib", str(archive)], cwd=work, check=True)
    subprocess.run(cc + ["-I.", "-c", str(root / "testsuite/get-mb-cur-max.c"),
                         "-o", "helper.o"], cwd=work, check=True)
    fragment = (root / "testsuite/local.mk").read_text()
    ldadd = re.search(r"^testsuite_get_mb_cur_max_LDADD\s*=.*$", fragment, re.M).group()
    (work / "Makefile").write_text(
        "CC = " + shlex.join(cc) + "\n"
        "LDFLAGS = -L" + shlex.quote(str(search)) + "\n"
        "SED_DEPENDENCY_LIBS = -lwhp_locale\nINTLLIBS =\n"
        + ldadd + "\n"
        "helper: helper.o\n"
        "\t$(CC) $(LDFLAGS) -o $@ $< $(testsuite_get_mb_cur_max_LDADD) $(LIBS)\n")
    subprocess.run(["make", "helper"], cwd=work, check=True)
    assert subprocess.run([str(work / "helper"), "C"], cwd=work,
                          capture_output=True, check=True).stdout.strip().isdigit()
print("Locale helper links and runs with the selected library path and dependency")
