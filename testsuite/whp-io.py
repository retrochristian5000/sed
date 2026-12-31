#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile real sed I/O wrappers with deterministic injected stdio errors."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "sed/utils.c").read_text()
read_write = source[source.index("/* Panic on failing fwrite */"):
                    source.index("ssize_t\nck_getdelim")]
flush_close = source[source.index("/* Panic on failing fflush */"):
                     source.index("/* Follow symlink FNAME")]
stat_source = (root / "sed/execute.c").read_text()
stat_check = stat_source[stat_source.index("      input_fd = fileno (input->fp);"):
                         stat_source.index("      if (is_selinux_enabled ()",stat_source.index("      input_fd = fileno (input->fp);"))]
fixture = r'''
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
typedef ptrdiff_t idx_t;
#define HAVE_POPEN 1
#define _(s) (s)
#define ngettext(a,b,n) ((n)==1?(a):(b))
struct open_file { FILE *fp; char *name; struct open_file *link; };
static struct open_file *open_files;
static void do_ck_fclose (FILE *, char const *);
static int error_flag, read_calls, write_calls, clear_calls;
static int read_error, write_error, flush_error, close_error, wait_result;
static size_t count;
static const char *utils_fp_name (FILE *fp) {
  for (struct open_file *p = open_files; p; p = p->link)
    if (p->fp == fp) return p->name;
  return "unknown";
}
static const char *quotef (const char *name) { return name; }
static _Noreturn void panic (const char *fmt, ...) {
  va_list ap;
  va_start (ap, fmt);
  vfprintf (stderr, fmt, ap);
  va_end (ap);
  fputc ('\n', stderr);
  exit (4);
}
static int mock_ferror (FILE *fp) { (void)fp; return error_flag; }
static void mock_clearerr (FILE *fp) { (void)fp; ++clear_calls; error_flag = 0; }
static size_t mock_fread (void *p, size_t s, size_t n, FILE *fp) {
  (void)p; (void)s; (void)n; (void)fp;
  ++read_calls;
  if (read_error) { error_flag = 1; errno = EIO; }
  return count;
}
static size_t mock_fwrite (const void *p, size_t s, size_t n, FILE *fp) {
  (void)p; (void)s; (void)fp;
  ++write_calls;
  if (write_error) { error_flag = 1; errno = EIO; }
  return n;
}
static int fwriting (FILE *fp) { (void)fp; return 1; }
static int mock_fflush (FILE *fp) {
  (void)fp;
  if (flush_error) { errno = EBADF; return EOF; }
  return 0;
}
static int mock_fclose (FILE *fp) {
  (void)fp;
  if (close_error) { errno = EIO; return EOF; }
  return 0;
}
static int mock_pclose (FILE *fp) {
  (void)fp;
  if (wait_result < 0) errno = ECHILD;
  return wait_result;
}
static int mock_fileno (FILE *fp) { (void)fp; return 3; }
static int mock_fstat (int fd, struct stat *st) {
  (void)fd; (void)st; errno = EIO; return -1;
}
#define ferror mock_ferror
#define clearerr mock_clearerr
#define fread mock_fread
#define fwrite mock_fwrite
#define fflush mock_fflush
#define fclose mock_fclose
#define pclose mock_pclose
#define fileno mock_fileno
#define fstat mock_fstat
'''
main = r'''
int main (int argc, char **argv) {
  assert (argc == 2);
  struct open_file entry = { stdin, "named-file", NULL };
  open_files = &entry;
  char buf[8] = {0};
  const char *mode = argv[1];
  if (!strcmp (mode, "partial")) {
    count = 3; read_error = 1; ck_fread (buf, 1, 8, stdin);
  } else if (!strcmp (mode, "stale")) {
    error_flag = 1; errno = ERANGE; ck_fread (buf, 1, 8, stdin);
  } else if (!strcmp (mode, "pipe")) {
    count = 0; read_error = 1; ck_read_pipe (buf, 8, stdin);
  } else if (!strcmp (mode, "flush")) {
    flush_error = 1; ck_fclose (stdin);
  } else if (!strcmp (mode, "write")) {
    write_error = 1; ck_fwrite (buf, 1, 8, stdin);
  } else if (!strcmp (mode, "wait")) {
    wait_result = -1; ck_pclose (stdin);
  } else if (!strcmp (mode, "stat")) {
    check_stat ();
  } else {
    count = 3;
    assert (ck_fread (buf, 1, 8, stdin) == 3);
    assert (ck_read_pipe (buf, 8, stdin) == 3);
    count = 0;
    assert (ck_fread (buf, 1, 8, stdin) == 0);
    wait_result = 7 << 8; ck_pclose (stdin);
    assert (!clear_calls);
    return 0;
  }
  return 0;
}
'''
stat_function = r'''
static void check_stat (void) {
  struct info { FILE *fp; const char *in_file_name; struct stat st; } data = { stdin, "source-file", {0} };
  struct info *input = &data;
  int input_fd;
''' + stat_check + "\n}\n"
with tempfile.TemporaryDirectory() as tmp:
    src, exe = Path(tmp) / "io.c", Path(tmp) / "io"
    src.write_text(fixture + read_write + flush_close + stat_function + main)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c11", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)],
                   check=True)
    for mode, expected in [("partial", "read error on named-file:"),
                           ("stale", "read error on named-file\n"),
                           ("pipe", "read error on subprocess:"),
                           ("flush", "couldn't flush named-file:"),
                           ("write", "couldn't write 8 items to named-file:"),
                           ("wait", "couldn't close subprocess:"),
                           ("stat", "couldn't stat source-file:")]:
        out = subprocess.run([str(exe), mode], text=True, capture_output=True, timeout=5)
        assert out.returncode == 4 and expected in out.stderr, (mode, out)
    subprocess.run([str(exe), "normal"], check=True)
assert stat_source.count("ck_read_pipe (") == 2
assert stat_source.count("ck_pclose (") == 2
assert "while (!feof (pipe_fp))" not in stat_source
print("Checked I/O rejects partial reads, stale errors, failed flush/stat and pipe waits")
