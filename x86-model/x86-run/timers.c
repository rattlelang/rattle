// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Keeps the guest's timers as timers of the runner.
#define _GNU_SOURCE
#include "timers.h"
#include "confine.h"
#include <errno.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

// The guest's live timers, found by number. Linux counts the numbers up, so a table indexed by
// number would grow with every timer ever made.
static struct timer {
  int id, signal, thread, overrun;
} *timers;
static unsigned count, room;
static int withdrawn = -1;

static struct timer *timer(int id) {
  for (unsigned k = 0; k < count; k++)
    if (timers[k].id == id) return &timers[k];
  return NULL;
}

// Every timer sends the runner a signal that is harmless to it.
static long create(int clock, const struct sigevent *given, int *answer) {
  struct timer asked = {0, SIGALRM, 0, 0};
  struct sigevent event = given ? *given : (struct sigevent){0};
  unsigned id;
  if (answer == NULL) return -EFAULT;
  if (clock == CLOCK_REALTIME_ALARM || clock == CLOCK_BOOTTIME_ALARM) return -EPERM;
  if (event.sigev_signo > 0 && event.sigev_signo <= 64) {
    asked.signal = event.sigev_signo;
    if (event.sigev_notify == SIGEV_THREAD_ID) asked.thread = event._sigev_un._tid;
    if (asked.thread > 0) event.sigev_notify = SIGEV_SIGNAL;
    event.sigev_signo = SIGSTKFLT;
  }
  if (clock < 0) clock |= ~7;  // it names a process or thread, taken to be the caller
  if (syscall(SYS_timer_create, clock, given ? &event : NULL, &id) != 0) return -errno;
  if (count == room) timers = realloc(timers, (room = room ? 2 * room : 4) * sizeof *timers);
  must(timers != NULL, "realloc");
  asked.id = *answer = id;
  timers[count++] = asked;
  return 0;
}

int keep_time(long number, const long *a, long *result) {
  struct timer *found;
  switch (number) {
  case BECOME:
    for (unsigned k = 0; k < count; k++) syscall(SYS_timer_delete, timers[k].id);
    count = 0;
    return 0;
  case SYS_timer_create:
    *result = create(a[0], (struct sigevent *)a[1], (int *)a[2]);
    return 1;
  case SYS_timer_getoverrun:
    found = timer(a[0]);
    *result = perform(number, a) < 0 || found == NULL ? -EINVAL : found->overrun;
    return 1;
  case SYS_timer_settime:
  case SYS_timer_delete:
    if ((*result = perform(number, a)) != 0 || (found = timer(withdrawn = a[0])) == NULL) return 1;
    found->overrun = 0;
    if (number == SYS_timer_delete) *found = timers[--count];
    return 1;
  case SYS_timer_gettime:
  case SYS_alarm:
  case SYS_getitimer:
  case SYS_setitimer:
    *result = perform(number, a);
    return 1;
  default: return 0;
  }
}

int describe_timer(siginfo_t *found) {
  struct timer *it = timer(found->si_timerid);
  if (it == NULL) return 0;  // deleted, or not of this program
  found->si_signo = it->signal;
  ((long *)found)[15] = it->thread;
  return 1;
}

int withdrawn_timer(siginfo_t *found) {
  if (withdrawn < 0) return 0;
  *found = (siginfo_t){.si_code = SI_TIMER};
  found->si_timerid = withdrawn;
  withdrawn = -1;
  return 1;
}

void note_overrun(unsigned id, int overrun) {
  struct timer *it = timer(id);
  if (it != NULL) it->overrun = overrun;
}

void forget_timers(void) {
  free(timers);
  timers = NULL;
  count = room = 0;
  withdrawn = -1;
}
