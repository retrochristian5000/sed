#!/bin/sh
# test \c escaping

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
. "${srcdir=.}/testsuite/init.sh"; path_prepend_ ./sed
print_ver_ sed

unset POSIXLY_CORRECT
export LC_ALL=C

# input file, any 6 lines would do, each a different test case
printf "%s\n" a a a a a a >in1 || framework_failure_

# input program
cat << \EOF > prog1 || framework_failure_
1s/./\cA/
2s/./\cB/
3s/./\c[/
4s/./\c]/

# '\c' at end-of-buffer is an unrecognized escape, so acts like 'c'.
5s/./\c/

# This would return incorrect results before 4.3,
# producing both \034 and another backslash.
6s/./\c\\/
EOF

# expected output:
printf '\001\n\002\n\033\n\035\nc\n\034\n' > exp1 || framework_failure_

#
# Run simple test cases
#
sed -f prog1 in1 > out1 || fail=1
compare_ exp1 out1 || fail=1

# for easier troubleshooting, if users ever report errors
if test "$fail" -eq 1 ; then
    od -tx1c prog1
    od -tx1c exp1
    od -tx1c out1
fi

#
# Test invalid usage
#
cat << \EOF > exp-err || framework_failure_
sed: -e expression #1, char 10: recursive escaping after \c not allowed
EOF

# Before sed-4.3, this resulted in '\034d'. Now, it is rejected.
returns_ 1 sed '1s/./\c\d/' in1 2>err || fail=1
compare_ exp-err err || fail=1

# The escaped delimiter 'c' is literal, not the start of a control escape.
printf 'ac\n' > in-delim || framework_failure_
echo b > exp-delim || framework_failure_
sed 'sca\ccbc' in-delim > out-delim || fail=1
compare_ exp-delim out-delim || fail=1
sed -n '\ca\ccp' in-delim > out-delim || fail=1
compare_ in-delim out-delim || fail=1

# A regex control-backslash escape consumes the complete pair, not the
# following delimiter.  Control-[ must not open a bracket expression.
printf '\034\n\033\n\157\n' > in-control || framework_failure_
printf 'X\nY\nZ\n' > exp-control || framework_failure_
sed '1s/\c\\/X/;2s/\c[/Y/;3s/\c//Z/' in-control > out-control || fail=1
compare_ exp-control out-control || fail=1

Exit $fail
