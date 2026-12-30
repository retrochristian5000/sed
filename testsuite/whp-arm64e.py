#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual Mach-O validator, plus Autoconf on SDK-equipped CI."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--configure', action='store_true')
args = parser.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    validator = root / 'build-aux/whp-arm64e-macho.sh'
    for cpu, subtype, kind, valid in [
        (0x100000c, 2, 1, True), (0x100000c, 0x80000002, 2, True),
        (0x100000c, 0x02000002, 2, True),
        (0x100000c, 0, 1, False), (0x100000c, 2, 6, False),
        (0x1000007, 2, 2, False), (0x100000c, 1, 2, False),
    ]:
        path = work / 'probe'
        path.write_bytes(struct.pack('<IIII', 0xfeedfacf, cpu, subtype, kind) + bytes(16))
        role = 'object' if kind == 1 else 'executable'
        assert (subprocess.run(['sh', str(validator), str(path), role]).returncode == 0) == valid
    for data in [b'#!/bin/sh\n', bytes.fromhex('cafebabe')+bytes(28), b'\xcf\xfa\xed\xfe']:
        path.write_bytes(data)
        assert subprocess.run(['sh', str(validator), str(path), 'executable']).returncode != 0
    if args.configure:
        (work/'build-aux').mkdir()
        for name in ['config.guess','config.sub']:
            shutil.copy2(root/'gnulib/build-aux'/name, work/'build-aux'/name)
        shutil.copy2(validator, work/'build-aux'/validator.name)
        shutil.copy2(root/'m4/whp-arm64e.m4', work/'whp-arm64e.m4')
        (work/'configure.ac').write_text(
            'AC_INIT([sed-arm64e-test],[1])\nAC_CONFIG_AUX_DIR([build-aux])\n'
            'm4_include([whp-arm64e.m4])\nAC_CANONICAL_HOST\nAC_PROG_CC\n'
            'WHP_SED_ARM64E\nAC_MSG_NOTICE([selected-host: $host])\nAC_OUTPUT\n')
        subprocess.run(['autoconf'],cwd=work,check=True)
        def configure(name, flags, expected, host=None):
            build=work/name
            build.mkdir()
            command=[str(work/'configure')]
            if host:
                command += ['--build='+host, '--host='+host]
            out=subprocess.run(command,cwd=build,env=dict(os.environ,CC='cc', CFLAGS=flags,
                               LDFLAGS=flags),text=True,capture_output=True)
            assert (out.returncode == 0)==expected, out.stdout+out.stderr
            return out.stdout+out.stderr
        if platform.system()=='Darwin' and platform.machine() in ('arm64','arm64e'):
            host='arm64e-apple-darwin'+platform.release()
            assert 'selected-host: '+host in configure('explicit','-arch arm64e',True,host)
            assert 'selected-host: arm64e-apple-darwin' in configure('inferred','-arch arm64e',True)
            assert 'arm64e host requires' in configure('wrong','-arch arm64',False,host)
        else:
            configure('native','',True)
            host='arm64e-apple-darwin25.0.0'
            assert 'arm64e host requires' in configure('wrong','',False,host)
print('GNU sed arm64e Mach-O and host policy checks passed')
