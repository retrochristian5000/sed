#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that only an observed fflush defect can request libcP."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--configure", action="store_true")
args = parser.parse_args()
macro = root / "m4/whp-libcp.m4"
code = macro.read_text().split("AC_LANG_SOURCE([[", 1)[1].split("]])", 1)[0]
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    src = work / "conftest.c"
    exe = work / "probe"
    cc = shlex.split(os.environ.get("CC", "cc"))
    src.write_text(code)
    subprocess.run(cc + ["-std=c99", "-Wall", "-Wextra", "-Werror",
                         str(src), "-o", str(exe)], check=True)
    assert subprocess.run([str(exe)], cwd=work).returncode == 1
    # Use the same probe against a controlled fflush implementation.
    header = work / "broken.h"
    header.write_text("#include <stdio.h>\n"
                      "static int broken_fflush(FILE *fp) { (void)fp; return EOF; }\n"
                      "#define fflush broken_fflush\n")
    subprocess.run(cc + ["-std=c99", "-Wall", "-Wextra", "-Werror",
                         "-include", str(header), str(src), "-o", str(exe)], check=True)
    assert subprocess.run([str(exe)], cwd=work).returncode == 0
    src.unlink()
    assert subprocess.run([str(exe)], cwd=work).returncode == 1
    if args.configure:
        (work / "configure.ac").write_text(
            "AC_INIT([sed-libcp-test],[1])\n"
            f"m4_include([{macro}])\nAC_PROG_CC\nWHP_SED_LIBCP\n"
            "AC_MSG_NOTICE([selected-libs: $LIBS])\nAC_OUTPUT\n")
        subprocess.run(["autoconf"], cwd=work, check=True)
        wrapper = work / "cc-wrapper"
        wrapper.write_text("""#!/bin/sh
for arg do
  case "$arg" in
    -lcP) exit 1 ;;
    *.c)
      if grep -q 'int broken = fflush' "$arg"; then
        case "$WHP_TEST_PROBE" in
          fail-compile) exit 1 ;;
          broken) exec cc -include "$WHP_TEST_HEADER" "$@" ;;
        esac
      fi ;;
  esac
done
exec cc "$@"
""")
        wrapper.chmod(0o755)
        for mode, expected in [("normal", True), ("fail-compile", True), ("broken", False)]:
            build = work / mode
            build.mkdir()
            result = subprocess.run([str(work / "configure")], cwd=build,
                                    env=dict(os.environ, CC=str(wrapper),
                                             WHP_TEST_PROBE=mode,
                                             WHP_TEST_HEADER=str(header)),
                                    text=True, capture_output=True)
            log = result.stdout + result.stderr
            assert (result.returncode == 0) == expected, log
            if expected:
                assert "whether -lcP is needed... no" in log, log
                assert "selected-libs:" in log and "selected-libs: -lcP" not in log, log
            else:
                assert "whether -lcP is needed... yes" in log, log
                assert "selected compiler cannot link it" in log, log
print("libcP probe distinguishes confirmed defect from an unavailable test")
