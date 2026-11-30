/* The MIT License

   kd-bwa-mem2 (DobermanMap) SIMD and platform compatibility layer for ARM64 NEON
   (via MIT SIMDe SSE4.1 -> NEON) and x86-64 SSE4.1/AVX2/AVX512.
*/

#ifndef KD_SIMD_COMPAT_H
#define KD_SIMD_COMPAT_H

#include <stdint.h>
#include <stdlib.h>

#if defined(__aarch64__) || defined(__arm64__)
#define KD_BWAMEM2_ARM64_SIMDE 1
#define SIMDE_ENABLE_NATIVE_ALIASES
#include <simde/x86/sse4.1.h>

#ifndef _MM_HINT_T0
#define _MM_HINT_T0 3
#endif
#ifndef _MM_HINT_T1
#define _MM_HINT_T1 2
#endif
#ifndef _MM_HINT_T2
#define _MM_HINT_T2 1
#endif
#ifndef _MM_HINT_NTA
#define _MM_HINT_NTA 0
#endif

#undef _mm_prefetch
#define _mm_prefetch(p, hint) __builtin_prefetch((const void *)(p), 0, ((hint) == _MM_HINT_NTA ? 0 : 3))

static inline void *_mm_malloc(size_t size, size_t align) {
    if (align < sizeof(void *)) align = sizeof(void *);
    void *ptr = NULL;
    if (posix_memalign(&ptr, align, size ? size : 1) != 0) return NULL;
    return ptr;
}

static inline void _mm_free(void *ptr) {
    free(ptr);
}

static inline unsigned long long __rdtsc(void) {
    uint64_t val;
    __asm__ volatile("mrs %0, cntvct_el0" : "=r"(val));
    return (unsigned long long)val;
}

static inline uint64_t kd_arm64_cntfrq(void) {
    uint64_t frq;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(frq));
    return frq ? frq : 1000000000ULL;
}

#else

#if defined(__AVX512BW__) || defined(__AVX2__) || defined(__AVX__)
#include <immintrin.h>
#elif defined(__SSE4_1__)
#include <smmintrin.h>
#include <immintrin.h>
#else
#include <emmintrin.h>
#include <x86intrin.h>
#endif

#endif  /* __aarch64__ || __arm64__ */

#endif  /* KD_SIMD_COMPAT_H */
