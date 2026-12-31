#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the final object/archive link and its generated Autoconf form."""
import argparse
import os
import platform
import shutil
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--configure", action="store_true")
args = parser.parse_args()
macro = root / "m4/whp-final-link.m4"
code = macro.read_text()
member = code.split("AC_LANG_SOURCE([[", 1)[1].split("]])", 1)[0]
archive_action = code[code.index("    whp_sed_link_stage='archive creation'"):
                      code.index("\n  ])")]
archive_action = archive_action.replace("AS_MESSAGE_LOG_FD", "2")
prologue = code.split("AC_LANG_PROGRAM([[", 1)[1].split("]], [[", 1)[0]
body = code.split("]], [[", 1)[1].split("]])", 1)[0]
program = prologue + "\nint main (void) {\n" + body + "\n}\n"
link_action = code[code.index("      whp_sed_link_stage='object-only program link'"):
                   code.index("\n    ])\n  ])")]
link_action = link_action.replace("AS_MESSAGE_LOG_FD", "2")
cc = shlex.split(os.environ.get("CC", "cc"))
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "member.c").write_text(member)
    (work / "main.c").write_text(program)
    # Make gettext reference a real symbol in a separate library so that
    # simply mentioning the library without resolving the symbol cannot pass.
    (work / "libintl.h").write_text("const char *whp_gettext (const char *);\n"
                                     "#define gettext whp_gettext\n")
    (work / "intl.c").write_text("const char *whp_gettext (const char *s) { return s; }\n")
    (work / "wrong.c").write_text("int unrelated (void) { return 0; }\n")
    for name in ("intl", "wrong"):
        subprocess.run(cc + ["-c", name + ".c", "-o", name + ".o"], cwd=work, check=True)
        subprocess.run(["ar", "cr", "lib" + name + ".a", name + ".o"], cwd=work, check=True)
        subprocess.run(["ranlib", "lib" + name + ".a"], cwd=work, check=True)
    base = dict(os.environ, CC=shlex.join(cc), AR="ar", ARFLAGS="cr",
                RANLIB="ranlib", CFLAGS="", LDFLAGS="", WARN_CFLAGS="",
                WERROR_CFLAGS="", CPPFLAGS="-DENABLE_NLS=1 -I.",
                SED_DEPENDENCY_LIBS="./libintl.a", LIBS="",
                srcdir=str(root), ac_objext="o", ac_exeext="")
    # The final driver must honor an explicit library search directory in
    # LDFLAGS; a dependency named in LIBS/LDADD cannot be found otherwise.
    search = work / "selected linker libraries"
    search.mkdir()
    shutil.move(work / "libintl.a", search / "libwhp_sed_link.a")
    shutil.copy2(search / "libwhp_sed_link.a", work / "libintl.a")
    search_flag = "-L" + shlex.quote(str(search))
    cases = [
        ({"LDFLAGS": search_flag, "SED_DEPENDENCY_LIBS": "-lwhp_sed_link"},
         "yes|object-only program link"),
        ({"SED_DEPENDENCY_LIBS": "-lwhp_sed_link"},
         "no|object-only program link"),
        ({}, "yes|object-only program link"),
        ({"AR": "true"}, "no|archive creation"),
        ({"ARFLAGS": "t"}, "no|archive creation"),
        ({"RANLIB": "false"}, "no|archive indexing"),
        ({"SED_DEPENDENCY_LIBS": "./libwrong.a"}, "no|object-only program link"),
        ({"LDFLAGS": "-Wl,--whp-invalid-link-flag"}, "no|object-only program link"),
        ({"whp_sed_arm64e": "yes"}, "no|final arm64e executable validation"),
    ]
    for changes, expected in cases:
        subprocess.run(cc + ["-c", "member.c", "-o", "conftest.o"], cwd=work, check=True)
        archive = subprocess.run(
            ["sh", "-c", "rm -f conftest-sed.a conftest-sed-member.o;\n"
             + archive_action + '\nprintf "%s" "$whp_sed_link_stage"'],
            cwd=work, env=dict(base, **changes), capture_output=True, text=True, check=True)
        stage = archive.stdout
        if stage == "program compilation":
            subprocess.run(cc + ["-DENABLE_NLS=1", "-I.", "-c", "main.c", "-o", "conftest.o"],
                           cwd=work, check=True)
            link = subprocess.run(["sh", "-c", "whp_sed_final_link=no;\n" + link_action
                                   + '\nprintf "%s|%s" "$whp_sed_final_link" "$whp_sed_link_stage"'],
                                  cwd=work, env=dict(base, **changes),
                                  capture_output=True, text=True, check=True)
            assert link.stdout == expected, (changes, link.stdout, link.stderr)
        else:
            assert "no|" + stage == expected, (changes, stage, archive.stderr)
    if args.configure:
        (work / "configure.ac").write_text(
            "AC_INIT([sed-link-test],[1])\n"
            f"m4_include([{macro}])\nAC_PROG_CC\n"
            "AC_DEFINE([ENABLE_NLS],[1])\nWHP_SED_FINAL_LINK\n"
            "AC_MSG_NOTICE([sed dependency libs: $SED_DEPENDENCY_LIBS])\nAC_OUTPUT\n")
        subprocess.run(["autoconf"], cwd=work, check=True)
        for name, changes, expected in [
            ("valid", {}, True),
            ("search-path", {"LDFLAGS": search_flag,
                             "LIBINTL": "-lwhp_sed_link"}, True),
            ("missing-search", {"LIBINTL": "-lwhp_sed_link"}, False),
            ("wrong-library", {"LIBINTL": str(work / "libwrong.a")}, False),
            ("no-archive", {"AR": "true"}, False),
            ("no-index", {"RANLIB": "false"}, False),
        ]:
            build = work / name
            build.mkdir()
            env = dict(base, LIBINTL=str(work / "libintl.a"),
                       CPPFLAGS="-I" + str(work))
            env.update(changes)
            out = subprocess.run([str(work / "configure")], cwd=build, env=env,
                                 capture_output=True, text=True)
            assert (out.returncode == 0) == expected, (name, out.stdout, out.stderr)
            assert ("final linker work together... yes" in out.stdout) == expected
            assert not list(build.glob("conftest-sed*")), name
            if expected:
                assert env["LIBINTL"] in out.stdout
        # Use the production declaration, not a copy: changing LD must
        # invalidate a configure cache just as changing LDFLAGS does.
        config = (root / "configure.ac").read_text()
        ld_var = next(line for line in config.splitlines()
                      if line.startswith("AC_ARG_VAR([LD],"))
        assert config.index(ld_var) < config.index("gl_EARLY")
        (work / "configure.ac").write_text(
            "AC_INIT([sed-ld-cache-test],[1])\nAC_PROG_CC\n"
            + ld_var + "\nAC_OUTPUT\n")
        subprocess.run(["autoconf"], cwd=work, check=True)
        for name, changed in (("LD", {"LD": "different-linker"}),
                              ("LDFLAGS", {"LDFLAGS": "-L."})):
            build = work / ("cache-" + name)
            build.mkdir()
            env = dict(os.environ, CC=shlex.join(cc), LD="original-linker",
                       LDFLAGS="")
            command = [str(work / "configure"), "-C"]
            subprocess.run(command, cwd=build, env=env, check=True,
                           capture_output=True, text=True)
            out = subprocess.run(command, cwd=build, env=dict(env, **changed),
                                 capture_output=True, text=True)
            assert out.returncode != 0 and name in out.stderr, (name, out.stderr)
        # Restore the actual linker fixture before exercising arm64e.
        (work / "configure.ac").write_text(
            "AC_INIT([sed-link-test],[1])\n"
            f"m4_include([{macro}])\nAC_PROG_CC\n"
            "AC_DEFINE([ENABLE_NLS],[1])\nWHP_SED_FINAL_LINK\nAC_OUTPUT\n")
        subprocess.run(["autoconf"], cwd=work, check=True)
        if platform.system() == "Darwin" and platform.machine() in ("arm64", "arm64e") and int(platform.release().split(".")[0]) >= 25:
            # macOS 26 can run the actual arm64e executable; use a matching
            # archive rather than accepting a successful plain ARM64 link.
            (work / "build-aux").mkdir()
            shutil.copy2(root / "build-aux/whp-arm64e-macho.sh", work / "build-aux")
            subprocess.run(cc + ["-arch", "arm64e", "-c", "intl.c", "-o", "intl-e.o"], cwd=work, check=True)
            subprocess.run(["ar", "cr", "libintl-e.a", "intl-e.o"], cwd=work, check=True)
            subprocess.run(["ranlib", "libintl-e.a"], cwd=work, check=True)
            build = work / "actual-arm64e"
            build.mkdir()
            out = subprocess.run([str(work / "configure")], cwd=build,
                env=dict(base, CFLAGS="-arch arm64e", LDFLAGS="-arch arm64e",
                         CPPFLAGS="-I" + str(work), LIBINTL=str(work / "libintl-e.a"),
                         whp_sed_arm64e="yes"), capture_output=True, text=True)
            assert out.returncode == 0, (out.stdout, out.stderr)
            assert "final linker work together... yes" in out.stdout
print("Final linker probes reject missing archive, failed index and unresolved dependency")
