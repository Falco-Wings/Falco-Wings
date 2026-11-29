set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR arm)
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)

if(NOT DEFINED ENV{ARM_GCC_12_3_TOOL_PATH})
    message(FATAL_ERROR "ARM_GCC_12_3_TOOL_PATH must point to the Arm GCC bin directory")
endif()

file(TO_CMAKE_PATH "$ENV{ARM_GCC_12_3_TOOL_PATH}" ARM_GCC_BIN)
if(NOT EXISTS "${ARM_GCC_BIN}/arm-none-eabi-gcc.exe")
    message(FATAL_ERROR "arm-none-eabi-gcc.exe not found in ARM_GCC_12_3_TOOL_PATH")
endif()

set(CMAKE_C_COMPILER "${ARM_GCC_BIN}/arm-none-eabi-gcc.exe")
set(CMAKE_CXX_COMPILER "${ARM_GCC_BIN}/arm-none-eabi-g++.exe")
set(CMAKE_OBJCOPY "${ARM_GCC_BIN}/arm-none-eabi-objcopy.exe" CACHE FILEPATH "")

set(ARM_FLAGS "-mcpu=cortex-m7 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16")
set(COMMON_FLAGS "${ARM_FLAGS} -ffreestanding -fno-builtin -ffunction-sections -mlong-calls -D__SAMV71Q21B__ -DHAVE_CONFIG_H -DWOLFSSL_IGNORE_FILE_WARN")

set(CMAKE_C_FLAGS "${COMMON_FLAGS}" CACHE STRING "" FORCE)
set(CMAKE_CXX_FLAGS "${COMMON_FLAGS} -fno-rtti -fno-exceptions" CACHE STRING "" FORCE)
set(CMAKE_C_FLAGS_DEBUG "-Og -g -gdwarf-2 -D__DEBUG" CACHE STRING "" FORCE)
set(CMAKE_CXX_FLAGS_DEBUG "-Og -g -gdwarf-2 -D__DEBUG" CACHE STRING "" FORCE)
set(CMAKE_C_FLAGS_RELEASE "-Os -DNDEBUG" CACHE STRING "" FORCE)
set(CMAKE_CXX_FLAGS_RELEASE "-Os -DNDEBUG" CACHE STRING "" FORCE)

set(CMAKE_EXE_LINKER_FLAGS
        "${ARM_FLAGS} --specs=nosys.specs --specs=nano.specs -lc_nano -Wl,--gc-sections -Wl,--print-memory-usage -Wl,-e,exception_table"
        CACHE STRING "" FORCE)
set(CMAKE_EXE_LINKER_FLAGS_DEBUG "" CACHE STRING "" FORCE)
set(CMAKE_EXE_LINKER_FLAGS_RELEASE "" CACHE STRING "" FORCE)
