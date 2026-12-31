# SPDX-License-Identifier: GPL-3.0-or-later
# Run after Gnulib, gettext and warning selection. The early compiler and
# arm64e probes cannot see the complete final library list or the archive
# tools selected during configure.
AC_DEFUN([WHP_SED_FINAL_LINK], [
  AC_REQUIRE([AC_PROG_CC])
  AC_SUBST([SED_DEPENDENCY_LIBS],
    ["$LIB_ACL $QCOPY_ACL_LIB $CLOCK_TIME_LIB $GETRANDOM_LIB $HARD_LOCALE_LIB $MBRTOWC_LIB $LIB_SELINUX $SETLOCALE_NULL_LIB $LIBINTL $LIBTHREAD"])

  AC_MSG_CHECKING([whether the selected archive tools and final linker work together])
  whp_sed_link_stage='archive member compilation'
  whp_sed_final_link=no
  rm -f conftest-sed-member.$ac_objext conftest-sed.a
  AC_COMPILE_IFELSE([AC_LANG_SOURCE([[
int whp_sed_archive_probe (void);
int whp_sed_archive_probe (void) { return 0; }
]])], [
    whp_sed_link_stage='archive creation'
    if mv conftest.$ac_objext conftest-sed-member.$ac_objext &&
       (eval "$AR $ARFLAGS conftest-sed.a conftest-sed-member.$ac_objext") >&AS_MESSAGE_LOG_FD 2>&1 &&
       test -s conftest-sed.a; then
      whp_sed_link_stage='archive indexing'
      if (eval "$RANLIB conftest-sed.a") >&AS_MESSAGE_LOG_FD 2>&1; then
        whp_sed_link_stage='program compilation'
      fi
    fi
  ])

  AS_IF([test "$whp_sed_link_stage" = 'program compilation'], [
    AC_COMPILE_IFELSE([AC_LANG_PROGRAM([[
#if defined ENABLE_NLS && ENABLE_NLS
# include <libintl.h>
#endif
int whp_sed_archive_probe (void);
]], [[
  int status = whp_sed_archive_probe ();
#if defined ENABLE_NLS && ENABLE_NLS
  status += (*gettext ("sed configure link probe") == '\0');
#endif
  return status;
]])], [
      whp_sed_link_stage='object-only program link'
      # Match Automake: CPPFLAGS are used to compile, not to link.
      rm -f conftest$ac_exeext
      if (eval "$CC $WARN_CFLAGS $WERROR_CFLAGS $CFLAGS $LDFLAGS -o conftest$ac_exeext conftest.$ac_objext conftest-sed.a $SED_DEPENDENCY_LIBS $LIBS") >&AS_MESSAGE_LOG_FD 2>&1 &&
         test -s conftest$ac_exeext; then
        whp_sed_final_link=yes
        if test "${whp_sed_arm64e-no}" = yes; then
          whp_sed_link_stage='final arm64e executable validation'
          if ! "${CONFIG_SHELL:-${SHELL:-sh}}" "$srcdir/build-aux/whp-arm64e-macho.sh" conftest$ac_exeext executable; then
            whp_sed_final_link=no
          fi
        fi
      fi
      rm -f conftest$ac_exeext
    ])
  ])
  rm -f conftest-sed-member.$ac_objext conftest-sed.a
  AC_MSG_RESULT([$whp_sed_final_link])
  AS_IF([test "$whp_sed_final_link" != yes], [
    AC_MSG_FAILURE([sed cannot complete $whp_sed_link_stage; check CC, CFLAGS, LDFLAGS, AR, ARFLAGS, RANLIB and the selected libraries in config.log])
  ])
])
