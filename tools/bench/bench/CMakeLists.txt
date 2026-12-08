# SPDX-License-Identifier: GPL-3.0-or-later
# Qt-free benchmark build of the AutoRemesher core. Not an upstream build file:
# it compiles the same core sources the qmake app links (src/AutoRemesher plus
# thirdparty isotropicremesher and meshoptimizer) with the same release flags
# (autoremesher.pro, unix:!macx block) so timings match the shipped binary.
#
#   cmake -S tools/bench/bench -B build -DAR_SOURCE_DIR=.   (from the repo root)
cmake_minimum_required(VERSION 3.16)
project(ar_bench CXX)

set(AR_SOURCE_DIR "" CACHE PATH "AutoRemesher source tree (this repo, or an upstream checkout)")
if(NOT EXISTS "${AR_SOURCE_DIR}/src/AutoRemesher/autoremesher.cpp")
    message(FATAL_ERROR "Set AR_SOURCE_DIR to an AutoRemesher checkout")
endif()
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(TBB REQUIRED)
find_package(Threads REQUIRED)

file(GLOB AR_CORE_SOURCES "${AR_SOURCE_DIR}/src/AutoRemesher/*.cpp")
set(AR_THIRDPARTY "${AR_SOURCE_DIR}/thirdparty")
set(AR_SOURCES
    ${AR_CORE_SOURCES}
    "${AR_THIRDPARTY}/isotropicremesher/isotropicremesher.cpp"
    "${AR_THIRDPARTY}/isotropicremesher/isotropichalfedgemesh.cpp"
    "${AR_THIRDPARTY}/isotropicremesher/axisalignedboundingboxtree.cpp"
    "${AR_THIRDPARTY}/meshoptimizer/src/simplifier.cpp"
    "${AR_THIRDPARTY}/meshoptimizer/src/indexgenerator.cpp")

set(BENCH_TARGET ar_bench)
add_executable(${BENCH_TARGET} ar_bench.cpp ${AR_SOURCES})
target_include_directories(${BENCH_TARGET} PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}"
    "${AR_SOURCE_DIR}/include"
    "${AR_SOURCE_DIR}/src"
    "${AR_THIRDPARTY}/eigen"
    "${AR_THIRDPARTY}/isotropicremesher"
    "${AR_THIRDPARTY}/meshoptimizer/src")
target_compile_definitions(${BENCH_TARGET} PRIVATE NDEBUG _USE_MATH_DEFINES NOMINMAX)
target_compile_options(${BENCH_TARGET} PRIVATE -O3 -funroll-loops -march=x86-64-v2 -w)
set_property(TARGET ${BENCH_TARGET} PROPERTY INTERPROCEDURAL_OPTIMIZATION ON)
target_link_libraries(${BENCH_TARGET} PRIVATE TBB::tbb Threads::Threads)
# Checkouts with the vendored libQEx front end (TODO 6.1b) need it and the
# OpenMesh core; older checkouts don't have them.
if(EXISTS "${AR_THIRDPARTY}/libQEx/interfaces/c/qex.cc")
    enable_language(C)
    file(GLOB_RECURSE AR_OPENMESH_SOURCES "${AR_THIRDPARTY}/OpenMesh/src/OpenMesh/Core/*.cc")
    add_library(ar_qex STATIC ${AR_OPENMESH_SOURCES}
        "${AR_THIRDPARTY}/libQEx/interfaces/c/qex.cc"
        "${AR_THIRDPARTY}/libQEx/src/MeshExtractor.cc"
        "${AR_THIRDPARTY}/libQEx/src/predicates.c")
    target_include_directories(ar_qex PUBLIC "${AR_THIRDPARTY}/OpenMesh/src" "${AR_THIRDPARTY}/libQEx/interfaces/c")
    target_compile_definitions(ar_qex PUBLIC _USE_MATH_DEFINES OM_STATIC_BUILD DLLEXPORT= NDEBUG)
    target_compile_options(ar_qex PRIVATE -O3 -w -msse2 -mfpmath=sse $<$<COMPILE_LANGUAGE:C>:-std=gnu99>)
    target_link_libraries(${BENCH_TARGET} PRIVATE ar_qex)
endif()
# Checkouts with samemath (TODO 2.9b) compile the math functions in and build
# everything without contraction and with scalar Eigen, as CMakeLists.txt does.
if(EXISTS "${AR_THIRDPARTY}/samemath/include/samemath.h")
    enable_language(C)
    file(GLOB AR_SAMEMATH_SOURCES "${AR_THIRDPARTY}/samemath/src/*.c")
    add_library(ar_samemath STATIC ${AR_SAMEMATH_SOURCES})
    target_include_directories(ar_samemath PUBLIC "${AR_THIRDPARTY}/samemath/include")
    target_compile_options(ar_samemath PRIVATE -O3 -w)
    target_link_libraries(${BENCH_TARGET} PRIVATE ar_samemath)
    if(TARGET ar_qex)
        target_link_libraries(ar_qex PUBLIC ar_samemath)
        target_compile_options(ar_qex PRIVATE -ffp-contract=off)
    endif()
    target_compile_options(ar_samemath PRIVATE -ffp-contract=off)
    target_compile_options(${BENCH_TARGET} PRIVATE -ffp-contract=off)
    target_compile_definitions(${BENCH_TARGET} PRIVATE EIGEN_DONT_VECTORIZE EIGEN_SCALAR_MADD_USE_FMA=0)
endif()
