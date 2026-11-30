/*************************************************************************************
                           The MIT License

   BWA-MEM2  (Sequence alignment using Burrows-Wheeler Transform),
   Copyright (C) 2019 Intel Corporation, Heng Li.

   Permission is hereby granted, free of charge, to any person obtaining
   a copy of this software and associated documentation files (the
   "Software"), to deal in the Software without restriction, including
   without limitation the rights to use, copy, modify, merge, publish,
   distribute, sublicense, and/or sell copies of the Software, and to
   permit persons to whom the Software is furnished to do so, subject to
   the following conditions:

   The above copyright notice and this permission notice shall be
   included in all copies or substantial portions of the Software.

   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
   EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
   MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
   NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS
   BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
   ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
   CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
   SOFTWARE.

Contacts: Vasimuddin Md <vasimuddin.md@intel.com>; Sanchit Misra <sanchit.misra@intel.com>;
                                Heng Li <hli@jimmy.harvard.edu>
*****************************************************************************************/

#include "main.h"
#include <unistd.h>

#ifndef PACKAGE_VERSION
#define PACKAGE_VERSION "2.3"
#endif

#ifndef KD_BWAMEM2_VERSION
#define KD_BWAMEM2_VERSION "0.1.0rc1"
#endif

uint64_t proc_freq, tprof[LIM_R][LIM_C], prof[LIM_R];

static const char *kd_simd_label(void)
{
#if defined(KD_BWAMEM2_ARM64_SIMDE)
    return "ARM64 NEON (SIMDe SSE4.1 -> NEON)";
#elif defined(__AVX512BW__)
    return "x86-64 AVX512BW";
#elif defined(__AVX2__)
    return "x86-64 AVX2";
#elif defined(__AVX__)
    return "x86-64 AVX";
#elif defined(__SSE4_2__)
    return "x86-64 SSE4.2";
#elif defined(__SSE4_1__)
    return "x86-64 SSE4.1";
#elif defined(__SSE2__)
    return "x86-64 SSE2";
#else
    return "Portable Scalar";
#endif
}

static void calibrate_proc_freq(void)
{
#if defined(KD_BWAMEM2_ARM64_SIMDE)
    proc_freq = kd_arm64_cntfrq();
#else
    uint64_t tim = __rdtsc();
    usleep(10000);
    uint64_t delta = __rdtsc() - tim;
    proc_freq = (delta > 0) ? (delta * 100ULL) : 1000000000ULL;
#endif
}

static int print_doctor(void)
{
    printf("kd-bwa-mem2 %s (bwa-mem2 %s)\n", KD_BWAMEM2_VERSION, PACKAGE_VERSION);
#if defined(__aarch64__) || defined(__arm64__)
    printf("arch: arm64\n");
#elif defined(__x86_64__) || defined(_M_X64)
    printf("arch: x86_64\n");
#else
    printf("arch: unknown\n");
#endif
    printf("simd_backend: %s\n", kd_simd_label());
    printf("simd_width8: %d\n", SIMD_WIDTH8);
    printf("simd_width16: %d\n", SIMD_WIDTH16);
    printf("sa_compression: %d\n", SA_COMPRESSION);
    printf("memory_budget_mode: advisory\n");
    long ncpu = sysconf(_SC_NPROCESSORS_ONLN);
    printf("cpu_threads: %ld\n", ncpu > 0 ? ncpu : 1L);
    return 0;
}

int usage()
{
    fprintf(stderr, "Usage: kd-bwa-mem2 <command> <arguments>\n");
    fprintf(stderr, "Commands:\n");
    fprintf(stderr, "  index         create index\n");
    fprintf(stderr, "  mem           alignment (supports advisory --memory-budget <SIZE>)\n");
    fprintf(stderr, "  version       print version number\n");
    fprintf(stderr, "  --doctor      print architecture, SIMD, and memory budget diagnostics\n");
    return 1;
}

int main(int argc, char* argv[])
{
    int ret = -1;
    if (argc < 2) return usage();

    if (strcmp(argv[1], "version") == 0 || strcmp(argv[1], "--version") == 0 || strcmp(argv[1], "-v") == 0)
    {
        printf("kd-bwa-mem2 %s (bwa-mem2 %s)\n", KD_BWAMEM2_VERSION, PACKAGE_VERSION);
        return 0;
    }
    if (strcmp(argv[1], "--doctor") == 0 || strcmp(argv[1], "doctor") == 0)
    {
        return print_doctor();
    }
    if (strcmp(argv[1], "--help") == 0 || strcmp(argv[1], "-h") == 0)
    {
        usage();
        return 0;
    }

    calibrate_proc_freq();

    if (strcmp(argv[1], "index") == 0)
    {
        uint64_t tim = __rdtsc();
        ret = bwa_index(argc-1, argv+1);
        fprintf(stderr, "Total time taken: %0.4lf\n", (__rdtsc() - tim)*1.0/proc_freq);
        return ret;
    }
    else if (strcmp(argv[1], "mem") == 0)
    {
        tprof[MEM][0] = __rdtsc();
        kstring_t pg = {0,0,0};
        extern char *bwa_pg;

        fprintf(stderr, "-----------------------------\n");
#if defined(KD_BWAMEM2_ARM64_SIMDE)
        fprintf(stderr, "Executing in ARM64 NEON (SIMDe SSE4.1) mode!!\n");
#elif defined(__AVX512BW__)
        fprintf(stderr, "Executing in AVX512 mode!!\n");
#elif defined(__AVX2__)
        fprintf(stderr, "Executing in AVX2 mode!!\n");
#elif defined(__AVX__)
        fprintf(stderr, "Executing in AVX mode!!\n");
#elif defined(__SSE4_2__)
        fprintf(stderr, "Executing in SSE4.2 mode!!\n");
#elif defined(__SSE4_1__)
        fprintf(stderr, "Executing in SSE4.1 mode!!\n");
#endif
        fprintf(stderr, "-----------------------------\n");

        #if SA_COMPRESSION
        fprintf(stderr, "* SA compression enabled with xfactor: %d\n", 0x1 << SA_COMPX);
        #endif

        ksprintf(&pg, "@PG\tID:kd-bwa-mem2\tPN:kd-bwa-mem2\tVN:%s\tCL:%s", KD_BWAMEM2_VERSION, argv[0]);

        for (int i = 1; i < argc; ++i) ksprintf(&pg, " %s", argv[i]);
        ksprintf(&pg, "\n");
        bwa_pg = pg.s;
        ret = main_mem(argc-1, argv+1);
        free(bwa_pg);
    }
    else
    {
        fprintf(stderr, "ERROR: unknown command '%s'\n", argv[1]);
        return 1;
    }

    if (ret == 0) {
        fprintf(stderr, "\nImportant parameter settings: \n");
        fprintf(stderr, "\tBATCH_SIZE: %d\n", BATCH_SIZE);
        fprintf(stderr, "\tMAX_SEQ_LEN_REF: %d\n", MAX_SEQ_LEN_REF);
        fprintf(stderr, "\tMAX_SEQ_LEN_QER: %d\n", MAX_SEQ_LEN_QER);
        fprintf(stderr, "\tMAX_SEQ_LEN8: %d\n", MAX_SEQ_LEN8);
        fprintf(stderr, "\tSEEDS_PER_READ: %d\n", SEEDS_PER_READ);
        fprintf(stderr, "\tSIMD_WIDTH8 X: %d\n", SIMD_WIDTH8);
        fprintf(stderr, "\tSIMD_WIDTH16 X: %d\n", SIMD_WIDTH16);
        fprintf(stderr, "\tAVG_SEEDS_PER_READ: %d\n", AVG_SEEDS_PER_READ);
    }

    return ret;
}
