##/*************************************************************************************
##                           The MIT License
##
##   BWA-MEM2  (Sequence alignment using Burrows-Wheeler Transform),
##   Copyright (C) 2019  Intel Corporation, Heng Li.
##
##   Permission is hereby granted, free of charge, to any person obtaining
##   a copy of this software and associated documentation files (the
##   "Software"), to deal in the Software without restriction, including
##   without limitation the rights to use, copy, modify, merge, publish,
##   distribute, sublicense, and/or sell copies of the Software, and to
##   permit persons to whom the Software is furnished to do so, subject to
##   the following conditions:
##
##   The above copyright notice and this permission notice shall be
##   included in all copies or substantial portions of the Software.
##
##   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
##   EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
##   MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
##   NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS
##   BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
##   ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
##   CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
##   SOFTWARE.
##
##Contacts: Vasimuddin Md <vasimuddin.md@intel.com>; Sanchit Misra <sanchit.misra@intel.com>;
##                                Heng Li <hli@jimmy.harvard.edu>
##*****************************************************************************************/

UNAME_S := $(shell uname -s)
UNAME_M := $(shell uname -m)

ifneq ($(portable),)
	STATIC_GCC=-static-libgcc -static-libstdc++
endif

EXE ?= kd-bwa-mem2
ifeq ($(CXX), icpc)
	CC=icc
else ifeq ($(CXX), g++)
	CC=gcc
else ifeq ($(CXX), clang++)
	CC=clang
else
	CC ?= cc
endif

MEM_FLAGS=	-DSAIS=1
CPPFLAGS+=	-DENABLE_PREFETCH -DV17=1 -DMATE_SORT=0 $(MEM_FLAGS)

# Detect SIMDe include directory on ARM64 / aarch64
SIMDE_INC ?=
ifeq ($(filter arm64 aarch64,$(UNAME_M)),$(UNAME_M))
  ifeq ($(strip $(SIMDE_INC)),)
    ifneq ($(wildcard /opt/homebrew/opt/simde/include/simde/x86/sse4.1.h),)
      SIMDE_INC := /opt/homebrew/opt/simde/include
    else ifneq ($(wildcard /usr/local/include/simde/x86/sse4.1.h),)
      SIMDE_INC := /usr/local/include
    else ifneq ($(wildcard /usr/include/simde/x86/sse4.1.h),)
      SIMDE_INC := /usr/include
    endif
  endif
endif

INCLUDES=   -Isrc -Iext/safestringlib/include $(if $(strip $(SIMDE_INC)),-I$(SIMDE_INC),)
LIBS=		-lpthread -lm -lz -L. -lbwa -Lext/safestringlib -lsafestring $(STATIC_GCC)
OBJS=		src/fastmap.o src/bwtindex.o src/utils.o src/memcpy_bwamem.o src/kthread.o \
			src/kstring.o src/ksw.o src/bntseq.o src/bwamem.o src/profiling.o src/bandedSWA.o \
			src/FMI_search.o src/read_index_ele.o src/bwamem_pair.o src/kswv.o src/bwa.o \
			src/bwamem_extra.o src/kopen.o
BWA_LIB=    libbwa.a
SAFE_STR_LIB=    ext/safestringlib/libsafestring.a

ifeq ($(filter arm64 aarch64,$(UNAME_M)),$(UNAME_M))
  # Portable ARM64 NEON build via SIMDe SSE4.1 -> NEON (zero x86 flags, zero -mcpu=native)
  ARCH_FLAGS=
  EXTRA_CXX_WARN=-Wno-deprecated-declarations
else
  # Full x86-64 ISA dispatch support preserved identically to upstream
  ARCH_FLAGS=-msse -msse2 -msse3 -mssse3 -msse4.1
  EXTRA_CXX_WARN=-fpermissive
  ifeq ($(arch),sse41)
    ifeq ($(CXX), icpc)
      ARCH_FLAGS=-msse4.1
    else
      ARCH_FLAGS=-msse -msse2 -msse3 -mssse3 -msse4.1
    endif
  else ifeq ($(arch),sse42)
    ifeq ($(CXX), icpc)
      ARCH_FLAGS=-msse4.2
    else
      ARCH_FLAGS=-msse -msse2 -msse3 -mssse3 -msse4.1 -msse4.2
    endif
  else ifeq ($(arch),avx)
    ARCH_FLAGS=-mavx
  else ifeq ($(arch),avx2)
    ifeq ($(CXX), icpc)
      ARCH_FLAGS=-march=core-avx2
    else
      ARCH_FLAGS=-mavx2
    endif
  else ifeq ($(arch),avx512)
    ifeq ($(CXX), icpc)
      ARCH_FLAGS=-xCORE-AVX512
    else
      ARCH_FLAGS=-mavx512bw
    endif
  else ifeq ($(arch),native)
    ARCH_FLAGS=-march=native
  else ifneq ($(arch),)
    ARCH_FLAGS=$(arch)
  else
    myall: multi
  endif
endif

CXXFLAGS+=	-g -O3 $(EXTRA_CXX_WARN) $(ARCH_FLAGS)

.PHONY:all clean depend multi bwa-mem2
.SUFFIXES:.cpp .o

.cpp.o:
	$(CXX) -c $(CXXFLAGS) $(CPPFLAGS) $(INCLUDES) $< -o $@

all:$(EXE)

bwa-mem2:$(EXE)
	cp $(EXE) bwa-mem2

ifeq ($(filter arm64 aarch64,$(UNAME_M)),$(UNAME_M))
multi: $(EXE)
else
multi:
	rm -f src/*.o $(BWA_LIB); $(MAKE) -C ext/safestringlib clean
	$(MAKE) arch=sse41    EXE=$(EXE).sse41    CXX=$(CXX) CC=$(CC) all
	rm -f src/*.o $(BWA_LIB); $(MAKE) -C ext/safestringlib clean
	$(MAKE) arch=sse42    EXE=$(EXE).sse42    CXX=$(CXX) CC=$(CC) all
	rm -f src/*.o $(BWA_LIB); $(MAKE) -C ext/safestringlib clean
	$(MAKE) arch=avx      EXE=$(EXE).avx      CXX=$(CXX) CC=$(CC) all
	rm -f src/*.o $(BWA_LIB); $(MAKE) -C ext/safestringlib clean
	$(MAKE) arch=avx2     EXE=$(EXE).avx2     CXX=$(CXX) CC=$(CC) all
	rm -f src/*.o $(BWA_LIB); $(MAKE) -C ext/safestringlib clean
	$(MAKE) arch=avx512   EXE=$(EXE).avx512bw CXX=$(CXX) CC=$(CC) all
	$(CXX) -Wall -O3 src/runsimd.cpp -Iext/safestringlib/include -Lext/safestringlib/ -lsafestring $(STATIC_GCC) -o $(EXE)
endif

$(EXE):$(BWA_LIB) $(SAFE_STR_LIB) src/main.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) src/main.o $(BWA_LIB) $(LIBS) -o $@

$(BWA_LIB):$(OBJS)
	ar rcs $(BWA_LIB) $(OBJS)

$(SAFE_STR_LIB):
	$(MAKE) -C ext/safestringlib clean
	$(MAKE) -C ext/safestringlib CC=$(CC) directories libsafestring.a

clean:
	rm -fr src/*.o $(BWA_LIB) $(EXE) bwa-mem2 \
	  $(EXE).sse41 $(EXE).sse42 $(EXE).avx $(EXE).avx2 $(EXE).avx512bw \
	  bwa-mem2.sse41 bwa-mem2.sse42 bwa-mem2.avx bwa-mem2.avx2 bwa-mem2.avx512bw
	$(MAKE) -C ext/safestringlib clean

depend:
	(LC_ALL=C; export LC_ALL; makedepend -Y -- $(CXXFLAGS) $(CPPFLAGS) -I. -- src/*.cpp)

# DO NOT DELETE
src/FMI_search.o: src/FMI_search.h src/bntseq.h src/read_index_ele.h src/utils.h src/macro.h src/bwa.h src/bwt.h src/sais.h src/kd_simd_compat.h
src/bandedSWA.o: src/bandedSWA.h src/macro.h src/kd_simd_compat.h
src/bntseq.o: src/bntseq.h src/utils.h src/macro.h src/kseq.h src/khash.h
src/bwa.o: src/bntseq.h src/bwa.h src/bwt.h src/macro.h src/ksw.h src/utils.h src/kstring.h src/kvec.h src/kseq.h
src/bwamem.o: src/bwamem.h src/bwt.h src/bntseq.h src/bwa.h src/macro.h src/kthread.h src/bandedSWA.h src/kstring.h src/ksw.h src/kvec.h src/ksort.h src/utils.h src/profiling.h src/FMI_search.h src/read_index_ele.h src/kbtree.h
src/bwamem_extra.o: src/bwa.h src/bntseq.h src/bwt.h src/macro.h src/bwamem.h src/kthread.h src/bandedSWA.h src/kstring.h src/ksw.h src/kvec.h src/ksort.h src/utils.h src/profiling.h src/FMI_search.h src/read_index_ele.h
src/bwamem_pair.o: src/kstring.h src/bwamem.h src/bwt.h src/bntseq.h src/bwa.h src/macro.h src/kthread.h src/bandedSWA.h src/ksw.h src/kvec.h src/ksort.h src/utils.h src/profiling.h src/FMI_search.h src/read_index_ele.h src/kswv.h
src/bwtindex.o: src/bntseq.h src/bwa.h src/bwt.h src/macro.h src/utils.h src/FMI_search.h src/read_index_ele.h
src/fastmap.o: src/fastmap.h src/bwa.h src/bntseq.h src/bwt.h src/macro.h src/bwamem.h src/kthread.h src/bandedSWA.h src/kstring.h src/ksw.h src/kvec.h src/ksort.h src/utils.h src/profiling.h src/FMI_search.h src/read_index_ele.h src/kseq.h
src/kstring.o: src/kstring.h
src/ksw.o: src/ksw.h src/macro.h src/kd_simd_compat.h
src/kswv.o: src/kswv.h src/macro.h src/ksw.h src/bandedSWA.h src/kd_simd_compat.h
src/kthread.o: src/kthread.h src/macro.h src/bwamem.h src/bwt.h src/bntseq.h src/bwa.h src/bandedSWA.h src/kstring.h src/ksw.h src/kvec.h src/ksort.h src/utils.h src/profiling.h src/FMI_search.h src/read_index_ele.h
src/main.o: src/main.h src/kstring.h src/utils.h src/macro.h src/bandedSWA.h src/profiling.h
src/profiling.o: src/macro.h
src/read_index_ele.o: src/read_index_ele.h src/utils.h src/bntseq.h src/macro.h
src/utils.o: src/utils.h src/ksort.h src/kseq.h
src/memcpy_bwamem.o: src/memcpy_bwamem.h
