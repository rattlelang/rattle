// Copyright 2026 Rattle contributors
// SPDX-License-Identifier: Apache-2.0

// Runs single ARM64 instructions on this Mac's processor, each from a state that the case gives.
//
//   harness IN OUT
//
// IN has cases of 11 numbers of 64 bits, OUT gets 18 for each. The first number has the word in its low half, then
// the flags (bits 32 to 35), whether the data is read-only (40), which page has the code (41 and 42), which has the
// data (43 and 44), whether the case uses that page's start or its end (45), and where the word is in its page (48 to 59). A trap before the word loads the case's state
// through the signal's context. The trap or the fault after it gives the state that the word left. The program
// writes only to pages that it maps itself, at fixed addresses, and to OUT.

#include <libkern/OSCacheControl.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/ucontext.h>
#include <unistd.h>

typedef uint64_t u64;
enum { PAGE = 16384, IN = 11, OUT = 18, BRK = 0xD4200000 };

// Pages of data with nothing on either side, each with a read-only one 1 MB above. Pages of code in the middle of 1 GB
// that nothing else uses. The second of each ends at a multiple of 4 GB. compare.py and Compare.antt have the same places.
enum { PLACES = 4, CODES = 3 };
static const u64 DATA[PLACES] = {0x9000000000, 0x12FFFFFC000, 0x5A5A5A5A4000, 0x2AAAAAAA8000},
                 CODE[CODES] = {0x10020000000, 0x13FFFFFC000, 0x5B5A5A5A8000}, MB = 0x100000, HALF = 0x20000000;
static u64 pc;

static u64 in[IN], out[OUT];
static volatile int stage;
static struct __darwin_mcontext64 saved, given;

static void fail(const char *why) {
    write(2, why, strlen(why));
    write(2, "\n", 1);
    _exit(3);
}

static u64 filler(u64 n) { return in[1] * (2 * n + 1) + n * 0x9E3779B97F4A7C15ull; }

static u64 general(u64 n) {
    uint32_t w = (uint32_t)in[0];
    return n == (w >> 5 & 31) ? in[4] : n == (w >> 16 & 31) ? in[6] : n == (w >> 10 & 31) ? in[5] : n == (w & 31) ? in[3] : filler(n);
}

static __uint128_t vector(u64 n) {
    uint32_t w = (uint32_t)in[0];
    u64 low = n == (w >> 5 & 31) ? in[4] : n == (w & 31) ? in[3] : filler(n + 32);
    u64 high = n == (w >> 5 & 31) ? in[6] : n == (w & 31) ? in[5] : filler(n + 64);
    return (__uint128_t)high << 64 | low;
}

static u64 *place(struct __darwin_mcontext64 *m, int n) {
    return n < 29 ? &m->__ss.__x[n] : n == 29 ? &m->__ss.__fp : &m->__ss.__lr;
}

static void on_signal(int signal, siginfo_t *info, void *context) {
    struct __darwin_mcontext64 *m = ((ucontext_t *)context)->uc_mcontext;
    if (stage == 1) {
        saved = *m;
        for (int n = 0; n < 31; n++) *place(m, n) = general(n);
        for (int n = 0; n < 32; n++) m->__ns.__v[n] = vector(n);
        m->__ss.__sp = in[2];
        m->__ss.__pc = pc;
        m->__ss.__cpsr = (m->__ss.__cpsr & 0x0FFFFFFF) | (uint32_t)(in[0] >> 32 & 15) << 28;
        given = *m;
        stage = 2;
        return;
    }
    if (stage != 2) fail("a fault outside a case");
    stage = 3;
    out[0] = pc;
    out[2] = m->__ss.__pc;
    out[1] = out[2] == out[0];
    out[3] = m->__ss.__cpsr >> 28;
    out[4] = m->__ss.__sp;
    int found = 0;
    out[5] = out[7] = out[9] = 31;
    for (int n = 0; n < 31; n++) {
        u64 now = *place(m, n);
        if (n == 18 || now == *place(&given, n)) continue;  // macOS keeps x18 for itself
        if (found == 3) fail("more than three registers changed");
        out[5 + 2 * found] = n;
        out[6 + 2 * found++] = now;
    }
    out[11] = 32;
    for (int n = 0; n < 32; n++) {
        __uint128_t now = m->__ns.__v[n];
        if (now == given.__ns.__v[n]) continue;
        if (out[11] != 32) fail("more than one vector register changed");
        out[11] = n;
        out[12] = (u64)now;
        out[13] = (u64)(now >> 64);
    }
    if (signal == SIGILL) fail("an instruction that this processor doesn't have");
    *m = saved;
    m->__ss.__pc += 4;
}

static void must(int holds, const char *why) {
    if (!holds) fail(why);
}

int main(int count, char **names) {
    must(count == 3, "harness IN OUT");
    FILE *from = fopen(names[1], "rb"), *to = fopen(names[2], "wb");
    must(from && to, "can't open the files");

    int own = MAP_PRIVATE | MAP_ANON;
    // A hint, and never MAP_FIXED, so that nothing already mapped is replaced.
    for (int k = 0; k < PLACES; k++) {
        void *space = (void *)(DATA[k] - MB);
        must(mmap(space, 3 * MB, PROT_NONE, own, -1, 0) == space, "the data's addresses are taken");
        must(!mprotect((void *)DATA[k], PAGE, PROT_READ | PROT_WRITE), "no data");
        must(!mprotect((void *)(DATA[k] + MB), PAGE, PROT_READ | PROT_WRITE), "no data");
    }
    for (int k = 0; k < CODES; k++) {
        void *space = (void *)(CODE[k] - HALF), *page = (void *)CODE[k];
        must(mmap(space, 2 * HALF, PROT_NONE, own, -1, 0) == space, "the code's addresses are taken");
        must(!munmap(page, PAGE), "no space for code");
        must(mmap(page, PAGE, PROT_READ | PROT_WRITE | PROT_EXEC, own | MAP_JIT, -1, 0) == page, "no code");
        pthread_jit_write_protect_np(0);
        for (int n = 0; n < PAGE / 4; n++) ((uint32_t *)page)[n] = BRK;
        pthread_jit_write_protect_np(1);
        sys_icache_invalidate(page, PAGE);
    }

    static char stack[1 << 17];
    stack_t alternate = {.ss_sp = stack, .ss_size = sizeof stack};
    struct sigaction action = {.sa_sigaction = on_signal, .sa_flags = SA_SIGINFO | SA_ONSTACK};
    sigaltstack(&alternate, 0);
    int all[] = {SIGTRAP, SIGSEGV, SIGBUS, SIGILL};
    for (int k = 0; k < 4; k++) sigaction(all[k], &action, 0);

    u64 cases = 0;
    while (fread(in, 8, IN, from) == IN) {
        int read_only = in[0] >> 40 & 1, at_start = in[0] >> 45 & 1;
        must((in[0] >> 41 & 3) < CODES, "no such page of code");
        pc = CODE[in[0] >> 41 & 3] + 4 * (in[0] >> 48 & 4095);
        uint32_t *code = (uint32_t *)pc;
        uint8_t *page = (uint8_t *)(DATA[in[0] >> 43 & 3] + (read_only ? MB : 0));
        uint8_t *window = at_start ? page : page + PAGE - 32, *near = at_start ? page + 32 : window - 224;
        for (int k = 0; k < 224; k++) near[k] = (u64)(near + k) % 251;
        memcpy(window, in + 7, 32);
        if (read_only) mprotect(page, PAGE, PROT_READ);
        pthread_jit_write_protect_np(0);
        *code = (uint32_t)in[0];
        pthread_jit_write_protect_np(1);
        sys_icache_invalidate(code, 4);
        memset(out, 0, sizeof out);
        stage = 1;
        __asm__ volatile("brk #0" ::: "memory");
        must(stage == 3, "the case didn't end");
        memcpy(out + 14, window, 32);
        for (int k = 0; k < 224; k++) must(near[k] == (u64)(near + k) % 251, "a write outside the case's bytes");
        pthread_jit_write_protect_np(0);
        *code = BRK;
        pthread_jit_write_protect_np(1);
        sys_icache_invalidate(code, 4);
        if (read_only) mprotect(page, PAGE, PROT_READ | PROT_WRITE);
        must(fwrite(out, 8, OUT, to) == OUT, "can't write");
        cases++;
    }
    must(!fclose(to), "can't write");
    printf("%llu cases\n", cases);
}
