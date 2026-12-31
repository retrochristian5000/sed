# SPDX-License-Identifier: GPL-3.0-or-later
# The arm64e ABI is not synonymous with Darwin's arm64 CPU architecture.
AC_DEFUN([WHP_SED_ARM64E], [
  AC_REQUIRE([AC_CANONICAL_HOST])
  AC_REQUIRE([AC_PROG_CC])
  case "$host_cpu-$host_vendor-$host_os" in
    arm64e-apple-darwin* | arm64e-apple-macos* | \
    aarch64-apple-darwin* | aarch64-apple-macos* | \
    arm64-apple-darwin* | arm64-apple-macos*)
      whp_sed_arm64e=no
      whp_sed_arm64e_link=no
      AC_MSG_CHECKING([whether the C compiler emits macOS arm64e Mach-O objects])
      AC_COMPILE_IFELSE([AC_LANG_PROGRAM([[
#include <TargetConditionals.h>
#if !defined __APPLE__ || !defined __MACH__ || !defined __arm64e__ || !TARGET_OS_OSX
# error the compiler does not target macOS arm64e
#endif
      ]], [[]])], [
        # The compiler identified itself as arm64e. A mismatching object
        # cannot be treated as an ordinary ARM64 compiler merely because
        # config.guess reported the hardware rather than the selected ABI.
        if "${CONFIG_SHELL:-${SHELL:-sh}}" "$srcdir/build-aux/whp-arm64e-macho.sh" conftest.$ac_objext object; then
          whp_sed_arm64e=yes
          # Automake's final CCLD command links prebuilt objects with
          # CFLAGS/LDFLAGS/LIBS, not CPPFLAGS.  AC_LINK_IFELSE would
          # compile another source with CPPFLAGS and can therefore hide
          # an architecture switch that never reaches the real link.
          if (eval "$CC $CFLAGS $LDFLAGS -o conftest$ac_exeext conftest.$ac_objext $LIBS") >&AS_MESSAGE_LOG_FD 2>&1 &&
             "${CONFIG_SHELL:-${SHELL:-sh}}" "$srcdir/build-aux/whp-arm64e-macho.sh" conftest$ac_exeext executable; then
            whp_sed_arm64e_link=yes
          fi
          rm -f conftest$ac_exeext
        else
          AC_MSG_FAILURE([compiler claims macOS arm64e but emitted an incompatible object])
        fi
      ])
      AC_MSG_RESULT([$whp_sed_arm64e])
      AS_IF([test "$host_cpu" = arm64e && test "$whp_sed_arm64e" != yes],
        [AC_MSG_ERROR([arm64e host requires a macOS arm64e compiler and object; check CC and CFLAGS])])
      AS_IF([test "$whp_sed_arm64e" = yes], [
        AC_MSG_CHECKING([whether the object-only link preserves the arm64e ABI])
        AC_MSG_RESULT([$whp_sed_arm64e_link])
        AS_IF([test "$whp_sed_arm64e_link" != yes],
          [AC_MSG_ERROR([arm64e link did not produce a thin arm64e executable; put target selection in CC, CFLAGS or LDFLAGS rather than CPPFLAGS alone])])
        # config.guess identifies Apple hardware as aarch64 even when CC
        # chooses arm64e. Do not change an explicitly supplied host.
        AS_IF([test -z "$host_alias" && test "$host_cpu" != arm64e], [
          host_cpu=arm64e
          host=arm64e-$host_vendor-$host_os
        ])
      ])
      ;;
  esac
])
