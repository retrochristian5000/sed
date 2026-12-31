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
    action=(root/'m4/whp-arm64e.m4').read_text()
    action=action[action.index('          if (eval "$CC $CFLAGS'):action.index('          rm -f conftest$ac_exeext')]
    action=action.replace('AS_MESSAGE_LOG_FD', '2')
    fake=work/'fake-cc'
    fake.write_text("""#!/usr/bin/env python3
import sys, struct
from pathlib import Path
a=sys.argv[1:]
assert 'conftest.o' in a
assert not any(t.endswith('.c') for t in a)
subtype=2 if 'arm64e' in a else 0
Path(a[a.index('-o')+1]).write_bytes(struct.pack('<IIII',0xfeedfacf,0x100000c,subtype,2)+bytes(16))
""")
    fake.chmod(0o755)
    for cflags,cppflags,ldflags,expected in (
        ('','-arch arm64e','','no'),
        ('-arch arm64e','','','yes'),
        ('','-arch arm64e','-arch arm64e','yes'),
        ('-arch arm64e','','-Wl,-dead_strip','yes'),
    ):
        result=subprocess.run(['sh','-c','whp_sed_arm64e_link=no;\n'+action+
                              '\nprintf "%s" "$whp_sed_arm64e_link"'],
                              cwd=work,env=dict(os.environ,CC=str(fake),CFLAGS=cflags,
                              CPPFLAGS=cppflags,LDFLAGS=ldflags,LIBS='',srcdir=str(root),
                              ac_exeext='',ac_objext='o'),text=True,capture_output=True,check=True)
        assert result.stdout==expected,(result.stdout,result.stderr)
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
        def configure(name, flags, expected, host=None, build_triplet=None,
                      cppflags="", ldflags=None, compiler="cc"):
            build=work/name
            build.mkdir()
            command=[str(work/'configure')]
            if host:
                command += ['--build='+(build_triplet or host), '--host='+host]
            out=subprocess.run(command,cwd=build,env=dict(os.environ,CC=compiler,
                               CPPFLAGS=cppflags,CFLAGS=flags,
                               LDFLAGS=flags if ldflags is None else ldflags),
                               text=True,capture_output=True)
            log=build/'config.log'
            if (out.returncode == 0)!=expected:
                raise AssertionError(out.stdout+out.stderr+(log.read_text() if log.exists() else ""))
            return out.stdout+out.stderr
        # The pinned config.sub preserves macosx as a distinct host OS.
        # Simulate a compiler that reports arm64e while emitting either the
        # expected object or a plain ARM64 object (works on Linux too).
        mock=work/'abi-compiler'
        mock.write_text("""#!/usr/bin/env python3
import os, pathlib, struct, sys
a=sys.argv[1:]
src=next((pathlib.Path(t) for t in a if t.endswith('.c') and pathlib.Path(t).is_file()),None)
if '-c' in a and src and 'TargetConditionals.h' in src.read_text():
    subtype=int(os.environ.get('WHP_TEST_SUBTYPE','2'))
    pathlib.Path('conftest.o').write_bytes(struct.pack('<IIII',0xfeedfacf,0x100000c,subtype,1)+bytes(16))
elif 'conftest.o' in a and '-o' in a:
    pathlib.Path(a[a.index('-o')+1]).write_bytes(struct.pack('<IIII',0xfeedfacf,0x100000c,2,2)+bytes(16))
else:
    os.execvp('cc',['cc']+a)
""")
        mock.chmod(0o755)
        macos_host='aarch64-apple-macosx27.0'
        result=configure('macosx-alias','',True,macos_host,compiler=str(mock))
        assert 'whether the object-only link preserves the arm64e ABI... yes' in result
        os.environ['WHP_TEST_SUBTYPE']='0'
        try:
            result=configure('bad-object','',False,macos_host,compiler=str(mock))
            assert 'compiler claims macOS arm64e but emitted an incompatible object' in result
        finally:
            del os.environ['WHP_TEST_SUBTYPE']
        # iOS must not acquire the macOS-specific probe.
        result=configure('ios-isolation','',True,'arm64e-apple-ios27.0',compiler=str(mock))
        assert 'whether the C compiler emits macOS arm64e' not in result
        if platform.system()=='Darwin' and platform.machine() in ('arm64','arm64e'):
            host='arm64e-apple-darwin'+platform.release()
            build_triplet=subprocess.check_output(['sh',str(work/'build-aux/config.guess')],
                                                 text=True).strip()
            # Apple's toolchain can emit arm64e on a runner that refuses to
            # execute it. The compile/link contract remains testable as a
            # cross build, without lying about native execution support.
            assert 'selected-host: '+host in configure('explicit','-arch arm64e',True,host,build_triplet)
            assert 'arm64e host requires' in configure('wrong','-arch arm64',False,host,build_triplet)
            # Force the actual object-only compiler invocation to use the
            # opposite architecture if the target flag was only in CPPFLAGS.
            wrapper=work/'cc-wrapper'
            wrapper.write_text("""#!/bin/sh
for arg do
  case "$arg" in
    *.o) exec cc -arch arm64 "$@" ;;
  esac
done
exec cc "$@"
""")
            wrapper.chmod(0o755)
            assert 'arm64e link did not produce' in configure(
                'cppflags-only','',False,host,build_triplet,
                cppflags='-arch arm64e',ldflags='',compiler=str(wrapper))
            c=work/'native.c'
            c.write_text('int main(void) { return 0; }')
            native=work/'native'
            subprocess.run(['cc','-arch','arm64e',str(c),'-o',str(native)],check=True)
            try:
                runnable=subprocess.run([str(native)],capture_output=True).returncode==0
            except OSError:
                runnable=False
            if runnable:
                assert 'selected-host: arm64e-apple-darwin' in configure('inferred','-arch arm64e',True)
            else:
                print('Native arm64e execution unavailable; cross compile/link contract verified')
        else:
            configure('native','',True)
            host='arm64e-apple-darwin25.0.0'
            assert 'arm64e host requires' in configure('wrong','',False,host)
print('GNU sed arm64e Mach-O and host policy checks passed')
