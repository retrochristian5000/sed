#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the real parser routines with a narrow idx_t test fixture."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "sed/compile.c").read_text()

# Exercise the checked-in routines rather than reimplementing them.
scan = source[source.index("static struct buffer *\nmatch_slash ("):
              source.index("static int\nmark_subst_opts (")]
address = source[source.index("static bool\ncompile_address ("):
                 source.index("/* Read a program (or a subprogram")]

fixture = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

typedef int32_t idx_t;
enum { INCHAR_EOF = -256, OPEN_BRACKET = '[', CLOSE_BRACKET = ']' };
enum { POSIXLY_EXTENDED, POSIXLY_BASIC };
static int posixicity, extended_regexp_flags;
enum { REG_EXTENDED = 1, REG_ICASE = 2, REG_NEWLINE = 4 };
static const char *input;
static struct { const char *cur, *prev; } prog;
static int inchar (void) {
  prog.prev = prog.cur = input;
  if (!*input) return INCHAR_EOF;
  ++input;
  prog.cur = input;
  return (unsigned char)*prog.prev;
}
static void savchar (void) { input = prog.cur = prog.prev; }
static int in_nonblank (void) {
  int c;
  do c = inchar (); while (c == ' ' || c == '\t');
  return c;
}
static bool c_isdigit (int c) { return '0' <= c && c <= '9'; }
static intmax_t in_integer (int c) {
  intmax_t n = 0;
  while (c_isdigit (c)) {
    n = n * 10 + c - '0';
    c = inchar ();
  }
  savchar ();
  return n;
}
struct buffer { char data[128]; size_t len; };
static struct buffer *init_buffer (void) {
  return calloc (1, sizeof (struct buffer));
}
static void add1_buffer (struct buffer *b, char c) {
  assert (b->len < sizeof b->data);
  b->data[b->len++] = c;
}
static void add_prev_to_buffer (struct buffer *b) {
  for (const char *p = prog.prev; p < prog.cur; ++p) add1_buffer (b, *p);
}
static void free_buffer (struct buffer *b) { free (b); }
static int snarf_char_class (struct buffer *b) {
  (void)b;
  abort (); /* No bracket class is expected in these fixtures. */
}
#define _(s) (s)
static const char *program_name = "fixture";
#define bad_prog(...) abort ()
static void *compile_regex (struct buffer *b, int flags, int n) {
  (void)b; (void)flags; (void)n;
  abort ();
}
enum {
  ADDR_IS_NULL, ADDR_IS_REGEX, ADDR_IS_NUM, ADDR_IS_NUM_MOD,
  ADDR_IS_STEP, ADDR_IS_STEP_MOD, ADDR_IS_LAST
};
struct addr {
  int addr_type;
  intmax_t addr_step, addr_number;
  void *addr_regex;
};
'''
main = r'''
static void check (const char *script, int delim, const char *expected) {
  input = script;
  struct buffer *b = match_slash (delim, true, true);
  assert (b && b->len == strlen (expected));
  assert (!memcmp (b->data, expected, b->len));
  assert (*input == 'X');
  free_buffer (b);
}
int main (void) {
  check ("a\\ccX", 'c', "ac");
  check ("\\c\\\\/X", '/', "\\c\\\\");
  check ("\\c[/X", '/', "\\c[");
  check ("\\c//X", '/', "\\c/");
  check ("\\cA/X", '/', "\\cA");
  check ("a\\//X", '/', "a/");
  input = "\\c\n/X";
  assert (!match_slash ('/', true, true));
  assert (*input == '\n');
  input = "~4294967297p";
  struct addr a;
  assert (compile_address (&a, '1'));
  assert (a.addr_type == ADDR_IS_NUM_MOD && a.addr_step == INT64_C(4294967297));
  assert (*input == 'p');
  return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    src = Path(temp) / "parser.c"
    exe = Path(temp) / "parser"
    src.write_text(fixture + scan + address + main)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c11", "-Wall", "-Wextra", "-Werror", str(src),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Parser delimiter, control escapes and 32-bit index regression passed")
