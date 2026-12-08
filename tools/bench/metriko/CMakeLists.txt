# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
#
# Builds metriko_run (metriko-baseline probe) against a clone of github.com/komietty/metriko kept outside
# this repo, pinned to 7932da98. Not part of the product build. Clang 19 with libc++ 19 and CMake 3.28+ (GCC 14.2 fails on 7932da98: range formatting, alias CTAD):
#   git clone https://github.com/komietty/metriko.git <clone> && git -C <clone> checkout 7932da98
#   CXX=clang++-19 CC=clang-19 CXXFLAGS=-stdlib=libc++ LDFLAGS=-stdlib=libc++ cmake -S tools/bench/metriko -B <build> -DCMAKE_BUILD_TYPE=Release -DMETRIKO_DIR=<clone>
#   cmake --build <build> --parallel 2
# metriko fetches libigl v2.6.4 by itself (FetchContent).
cmake_minimum_required(VERSION 3.28)
project(metriko_run CXX)
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED True)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()
if(NOT METRIKO_DIR)
    message(FATAL_ERROR "set -DMETRIKO_DIR=<clone of komietty/metriko at 7932da98>")
endif()
add_subdirectory(${METRIKO_DIR} metriko)
add_executable(metriko_run metriko_run.cpp)
target_link_libraries(metriko_run PRIVATE metriko)
add_executable(metriko_probe metriko_probe.cpp)
target_link_libraries(metriko_probe PRIVATE metriko)
