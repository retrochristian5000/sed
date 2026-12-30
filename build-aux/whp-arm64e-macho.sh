#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Inspect the thin Mach-O header directly: subtype capability bits are not
# the CPU subtype, and a universal binary does not satisfy this ABI contract.
case ${2-} in
  object) kind=01000000 ;;
  executable) kind=02000000 ;;
  *) exit 1 ;;
esac
header=$(LC_ALL=C od -An -tx1 -N16 "$1") || exit 1
header=$(printf '%s' "$header" | tr -d '[:space:]')
case "$header" in
  cffaedfe0c000001020000??"$kind") exit 0 ;;
  *) exit 1 ;;
esac
