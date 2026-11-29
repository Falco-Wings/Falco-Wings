cmake_minimum_required(VERSION 3.26)

project(Falco.MainMCU.CassiniHackathon LANGUAGES C CXX VERSION 1.0.0)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

set(FIRMWARE_TARGET ${PROJECT_NAME})
set(HAL_ROOT ${CMAKE_CURRENT_SOURCE_DIR}/Source/3rdParty/Falco_MCU/firmware/src)

file(GLOB_RECURSE HAL_SOURCES CONFIGURE_DEPENDS "${HAL_ROOT}/*.c")
add_library(ThirdParty.HAL STATIC ${HAL_SOURCES})

target_include_directories(ThirdParty.HAL SYSTEM PUBLIC
        ${HAL_ROOT}
        ${HAL_ROOT}/config/default
        ${HAL_ROOT}/config/default/library
        ${HAL_ROOT}/config/default/library/tcpip
        ${HAL_ROOT}/config/default/library/tcpip/src/common
        ${HAL_ROOT}/config/default/system/fs/fat_fs/file_system
        ${HAL_ROOT}/config/default/system/fs/fat_fs/hardware_access
        ${HAL_ROOT}/packs/ATSAMV71Q21B_DFP
        ${HAL_ROOT}/packs/ATSAMV71Q21B_DFP/component
        ${HAL_ROOT}/packs/ATSAMV71Q21B_DFP/instance
        ${HAL_ROOT}/packs/ATSAMV71Q21B_DFP/pio
        ${HAL_ROOT}/packs/CMSIS/CMSIS/Core/Include
        ${HAL_ROOT}/third_party
        ${HAL_ROOT}/third_party/rtos/FreeRTOS/Source/include
        ${HAL_ROOT}/third_party/rtos/FreeRTOS/Source/portable/GCC/SAM/CM7)

target_compile_options(ThirdParty.HAL PRIVATE
        $<$<COMPILE_LANGUAGE:C>:-Wno-implicit-function-declaration>
        $<$<COMPILE_LANGUAGE:C>:-Wno-old-style-declaration>)
target_link_options(ThirdParty.HAL PUBLIC
        "-T${HAL_ROOT}/config/default/samv71q21b_flash.ld")

add_executable(${FIRMWARE_TARGET}
        Source/main.cpp
        Source/syscalls_stub.c
        Source/CCSDSCommunication/CCSDSCommunication.cpp)

target_include_directories(${FIRMWARE_TARGET} PRIVATE Source/CCSDSCommunication)
target_link_libraries(${FIRMWARE_TARGET} PRIVATE ThirdParty.HAL)
target_compile_options(${FIRMWARE_TARGET} PRIVATE
        -Wextra
        $<$<CONFIG:Release>:-Werror>
        $<$<CONFIG:Release>:-Wunused>)

set_target_properties(${FIRMWARE_TARGET} PROPERTIES SUFFIX ".elf")
target_link_options(${FIRMWARE_TARGET} PRIVATE
        "-Wl,-Map=$<TARGET_FILE_DIR:${FIRMWARE_TARGET}>/${FIRMWARE_TARGET}.map")

add_custom_command(TARGET ${FIRMWARE_TARGET} POST_BUILD
        COMMAND ${CMAKE_OBJCOPY} -O binary
                $<TARGET_FILE:${FIRMWARE_TARGET}>
                $<TARGET_FILE_DIR:${FIRMWARE_TARGET}>/${FIRMWARE_TARGET}.bin
        COMMAND ${CMAKE_OBJCOPY} -O ihex
                $<TARGET_FILE:${FIRMWARE_TARGET}>
                $<TARGET_FILE_DIR:${FIRMWARE_TARGET}>/${FIRMWARE_TARGET}.hex)
