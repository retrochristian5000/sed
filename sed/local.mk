# Copyright (C) 2016-2026 Free Software Foundation, Inc.

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

bin_PROGRAMS += sed/sed

localedir = $(datadir)/locale

sed_sed_SOURCES =	\
  sed/compile.c		\
  sed/debug.c		\
  sed/execute.c		\
  sed/regexp.c		\
  sed/sed.c		\
  sed/utils.c

noinst_HEADERS +=	\
  sed/sed.h		\
  sed/utils.h

sed_sed_CPPFLAGS = $(AM_CPPFLAGS) -DLOCALEDIR=\"$(localedir)\"
sed_sed_CFLAGS = $(AM_CFLAGS) $(WARN_CFLAGS) $(WERROR_CFLAGS)
sed_sed_LDADD = sed/libver.a lib/libsed.a \
  $(LIB_ACL) $(QCOPY_ACL_LIB) $(CLOCK_TIME_LIB) $(GETRANDOM_LIB) \
  $(HARD_LOCALE_LIB) $(MBRTOWC_LIB) $(LIB_SELINUX) $(SETLOCALE_NULL_LIB) \
  $(LIBINTL) $(LIBTHREAD)
sed_sed_DEPENDENCIES = lib/libsed.a sed/libver.a

$(sed_sed_OBJECTS): $(BUILT_SOURCES)

BUILT_SOURCES += sed/version.c sed/version.h
DISTCLEANFILES += sed/version.c sed/version.h
MOSTLYCLEANFILES += sed/version.ct sed/version.ht

# Keep the last complete generated file until its replacement is ready.
# A previous interrupted build may have left a read-only temporary file.
sed/version.c: Makefile
	$(AM_V_GEN)set -e; rm -f "$@t"; \
	  trap 'rm -f "$@t"' 0; trap 'exit 1' 1 2 3 15; \
	  printf '#include <config.h>\n#include "version.h"\n' > "$@t"; \
	  printf 'char const *Version = "%s";\n' "$(PACKAGE_VERSION)" >> "$@t"; \
	  chmod a-w "$@t"; \
	  test ! -d "$@"; mv -f "$@t" "$@"

sed/version.h: Makefile
	$(AM_V_GEN)set -e; rm -f "$@t"; \
	  trap 'rm -f "$@t"' 0; trap 'exit 1' 1 2 3 15; \
	  printf 'extern char const *Version;\n' > "$@t"; \
	  chmod a-w "$@t"; \
	  test ! -d "$@"; mv -f "$@t" "$@"

noinst_LIBRARIES += sed/libver.a
nodist_sed_libver_a_SOURCES = sed/version.c sed/version.h
