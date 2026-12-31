#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the generated-file recipes without a full configure build."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def rule(path, target):
    text = (root / path).read_text()
    return re.search(r"^" + re.escape(target) + r":[^\n]*\n"
                     r"(?:\t[^\n]*\n)+", text, re.M).group()


with tempfile.TemporaryDirectory(prefix="sed build ") as tmp:
    work = Path(tmp)
    (work / "sed").mkdir()
    (work / "doc").mkdir()
    (work / "sed/sed").touch()
    (work / "doc/sed.x").touch()
    # Inject a deterministic failure of the final publication step, not
    # the file contents.  The original file must survive.
    bin_dir = work / "bin"
    bin_dir.mkdir()
    mv = bin_dir / "mv"
    mv.write_text("#!/bin/sh\nexit 7\n")
    mv.chmod(0o755)
    helper = work / "help2man"
    helper.write_text("""#!/bin/sh
for arg do
  case $arg in
    --output=*) printf 'manual\\n' > "${arg#--output=}" ;;
  esac
done
""")
    helper.chmod(0o755)
    makefile = work / "Makefile"
    makefile.write_text("VERSION = 9.1\nPACKAGE_VERSION = 9.1\n"
                        "MKDIR_P = mkdir -p\nSEDBIN = sed/sed\n"
                        "run_help2man = ./help2man\nsrcdir = .\n"
                        + rule("Makefile.am", ".version")
                        + rule("sed/local.mk", "sed/version.c")
                        + rule("sed/local.mk", "sed/version.h")
                        + rule("doc/local.mk", "doc/sed.1"))
    for target, suffix, expected in [
        (".version", "-t", b"9.1\n"),
        ("sed/version.c", "t", b'#include <config.h>\n#include "version.h"\n'
                              b'char const *Version = "9.1";\n'),
        ("sed/version.h", "t", b"extern char const *Version;\n"),
        ("doc/sed.1", "-t", b"manual\n"),
    ]:
        path = work / target
        temp = work / (target + suffix)
        path.write_bytes(b"last complete version\n")
        temp.write_bytes(b"interrupted generation\n")
        temp.chmod(0o444)
        # The Makefile is newer, without relying on filesystem timer
        # resolution. Other prerequisites are already in place.
        os.utime(path, (1, 1))
        result = subprocess.run(["make", "-f", "Makefile", target],
                                cwd=work, env=dict(os.environ,
                                    PATH=str(bin_dir) + os.pathsep + os.environ["PATH"]),
                                capture_output=True)
        assert result.returncode != 0, target
        assert path.read_bytes() == b"last complete version\n", target
        assert not temp.exists(), target
        subprocess.run(["make", "-f", "Makefile", target],
                       cwd=work, check=True, capture_output=True)
        assert path.read_bytes() == expected, target
        assert not temp.exists(), target
    # An ordinary version change should refresh both generated version files.
    makefile.write_text(makefile.read_text().replace("9.1", "9.2"))
    now = makefile.stat().st_mtime_ns
    for target in (".version", "sed/version.c"):
        os.utime(work / target, ns=(now - 2_000_000_000, now - 2_000_000_000))
    subprocess.run(["make", "-f", "Makefile", ".version", "sed/version.c"],
                   cwd=work, check=True, capture_output=True)
    assert (work / ".version").read_bytes() == b"9.2\n"
    assert b'"9.2"' in (work / "sed/version.c").read_bytes()
    # A stale executable in the source tree cannot precede the build.
    (work / "source/sed").mkdir(parents=True)
    for base, marker in [(work, "fresh"), (work / "source", "stale")]:
        program = base / "sed/sed"
        program.write_text(f"#!/bin/sh\necho {marker}\n")
        program.chmod(0o755)
    config = (root / "cfg.mk").read_text()
    selection = config[config.index("_is-check-target ?="):config.index("# Used in maint.mk")]
    (work / "Checkfile").write_text(
        "srcdir = source\nabs_top_builddir = " + str(work) + "\n"
        + selection + "\ncheck:\n\t@sed\n")
    result = subprocess.check_output(["make", "-f", "Checkfile", "check"], cwd=work, text=True)
    assert result.strip() == "fresh", result
print("Generated files recover from failed publication, stale temporaries and source binaries")
