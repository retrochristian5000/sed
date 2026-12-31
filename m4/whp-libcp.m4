# SPDX-License-Identifier: GPL-3.0-or-later
# Preserve the historical libcP workaround, but only when the runtime test
# positively identifies the defect.  A failed compile, link, or launch
# is not evidence that fflush needs a different C library.
AC_DEFUN([WHP_SED_LIBCP], [
  AC_REQUIRE([AC_PROG_CC])
  # Do not reuse old cache answers derived from arbitrary test failures.
  AC_CACHE_CHECK([whether -lcP is needed], [sed_cv_libcp_confirmed_needed], [
    AC_RUN_IFELSE(
      [AC_LANG_SOURCE([[
#include <stdio.h>
#include <errno.h>

int
main (void)
{
  FILE *fp = fopen ("conftest.c", "r");
  if (!fp)
    return 1;
  errno = 0;
  int broken = fflush (fp) == EOF && errno == 0;
  fclose (fp);
  return !broken;
}]])],
      [sed_cv_libcp_confirmed_needed=yes],
      [sed_cv_libcp_confirmed_needed=no],
      [sed_cv_libcp_confirmed_needed="assuming no"])
  ])
  AS_IF([test "$sed_cv_libcp_confirmed_needed" = yes], [
    whp_sed_saved_LIBS=$LIBS
    LIBS="-lcP $LIBS"
    AC_MSG_CHECKING([whether the required -lcP can be linked])
    AC_LINK_IFELSE([AC_LANG_PROGRAM([[#include <stdio.h>]],
      [[return fflush (stdout);]])],
      [AC_MSG_RESULT([yes])],
      [LIBS=$whp_sed_saved_LIBS
       AC_MSG_RESULT([no])
       AC_MSG_ERROR([fflush workaround requires -lcP, but the selected compiler cannot link it])])
  ])
])
