# SPDX-FileCopyrightText: 2026 kocer
# SPDX-License-Identifier: GPL-3.0-only
#
# xqsdr host software: core library (tuning plan, USB transport), the
# plan_dump test tool and the SoapySDR device module.
#
#   cmake -S software/soapy-xqsdr -B build && cmake --build build
#
# libusb-1.0: found with pkg-config. If pkg-config does not find it, set
# LIBUSB_INCLUDE_DIR (directory that contains libusb.h) and LIBUSB_LIBRARY.
# SoapySDR: optional. Without it, only xqsdr_core and plan_dump are built.
cmake_minimum_required(VERSION 3.13)
project(soapy-xqsdr CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    add_compile_options(-Wall -Wextra)
endif()

set(XQSDR_INCLUDE ${CMAKE_CURRENT_SOURCE_DIR}/../include)
find_package(Threads REQUIRED)

# ------------------------------------------------------------------ libusb
set(LIBUSB_INCLUDE_DIR "" CACHE PATH "Directory that contains libusb.h (fallback)")
set(LIBUSB_LIBRARY "" CACHE FILEPATH "libusb-1.0 library (fallback)")
find_package(PkgConfig QUIET)
if(PKG_CONFIG_FOUND)
    pkg_check_modules(LIBUSB QUIET IMPORTED_TARGET libusb-1.0)
endif()
if(LIBUSB_FOUND)
    set(XQSDR_LIBUSB PkgConfig::LIBUSB)
    message(STATUS "libusb-1.0: pkg-config ${LIBUSB_VERSION}")
elseif(LIBUSB_INCLUDE_DIR AND LIBUSB_LIBRARY)
    add_library(xqsdr_libusb INTERFACE)
    target_include_directories(xqsdr_libusb INTERFACE ${LIBUSB_INCLUDE_DIR})
    target_link_libraries(xqsdr_libusb INTERFACE ${LIBUSB_LIBRARY})
    set(XQSDR_LIBUSB xqsdr_libusb)
    message(STATUS "libusb-1.0: ${LIBUSB_INCLUDE_DIR}, ${LIBUSB_LIBRARY}")
else()
    message(STATUS "libusb-1.0 not found: build the tuning library and plan_dump only")
endif()

# ------------------------------------------------------------- core library
# Tuning plan: no dependencies. USB transport: libusb-1.0.
add_library(xqsdr_tuning STATIC src/TuningPlan.cpp)
target_include_directories(xqsdr_tuning PUBLIC src ${XQSDR_INCLUDE})
set_target_properties(xqsdr_tuning PROPERTIES POSITION_INDEPENDENT_CODE ON)

add_executable(plan_dump tests/plan_dump.cpp)
target_link_libraries(plan_dump PRIVATE xqsdr_tuning)

if(XQSDR_LIBUSB)
    add_library(xqsdr_core STATIC src/XqsdrUsb.cpp)
    target_include_directories(xqsdr_core PUBLIC src ${XQSDR_INCLUDE})
    target_link_libraries(xqsdr_core PUBLIC xqsdr_tuning ${XQSDR_LIBUSB} Threads::Threads)
    set_target_properties(xqsdr_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
endif()

# ------------------------------------------------------------ SoapySDR module
find_package(SoapySDR CONFIG QUIET)
if(SoapySDR_FOUND AND XQSDR_LIBUSB)
    message(STATUS "SoapySDR ${SoapySDR_VERSION}: build the xqsdr module")
    SOAPY_SDR_MODULE_UTIL(
        TARGET xqsdrSupport
        SOURCES
            src/Registration.cpp
            src/XqsdrDevice.cpp
            src/XqsdrStreaming.cpp
        LIBRARIES
            xqsdr_core
    )
elseif(NOT SoapySDR_FOUND)
    message(STATUS "SoapySDR not found: the xqsdr module is not built")
else()
    message(STATUS "libusb-1.0 not found: the xqsdr module is not built")
endif()
