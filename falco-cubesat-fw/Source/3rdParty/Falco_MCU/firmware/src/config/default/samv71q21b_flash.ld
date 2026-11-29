/**
 * \file
 *
 * \brief GCC linker script (flash) for ATSAMV71Q21B
 *
 * Copyright (c) 2019 Microchip Technology Inc.
 *
 * \license_start
 *
 * \page License
 *
 * SPDX-License-Identifier: Apache-2.0
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *   http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * \license_stop
 *
 */

/*------------------------------------------------------------------------------
 *      Linker script for running in internal FLASH on the ATSAMV71Q21B
 *----------------------------------------------------------------------------*/

OUTPUT_FORMAT("elf32-littlearm", "elf32-littlearm", "elf32-littlearm")
OUTPUT_ARCH(arm)
SEARCH_DIR(.)

ROM_START     = 0x00400000;
ROM_LEN       = 0x00200000;

RAM_NOINIT_LEN = 0x60;
RAM_START      = 0x20400000;
RAM_LEN        = 0x0005C000 - RAM_NOINIT_LEN;

RAM_NOCACHE_START = 0x2045C000;
RAM_NOCACHE_LEN   = 0x4000;

PSRAM_START = 0x61000000;
PSRAM_LEN   = 0x800000;

MRAM_CRC_LEN         = 0x00000004;
MRAM_START           = 0x62000000;
MRAM_STATIC_TEST_LEN = 0x1000 - MRAM_CRC_LEN;
MRAM_CRC_START       = MRAM_START + MRAM_STATIC_TEST_LEN;

MRAM_SPARE_RAM_START = MRAM_START + MRAM_STATIC_TEST_LEN + MRAM_CRC_LEN;
MRAM_SPARE_RAM_LEN   = 0x80000;

MRAM_DYNAMIC_TEST_START = MRAM_SPARE_RAM_START + MRAM_SPARE_RAM_LEN;
MRAM_DYNAMIC_TEST_LEN   = 0x1000;

MRAM_PERSISTENT_START = MRAM_DYNAMIC_TEST_START + MRAM_DYNAMIC_TEST_LEN;
MRAM_PERSISTENT_LEN   = 0x17E000;

/* Memory Spaces Definitions */
MEMORY
{
    rom               (rx)  : ORIGIN = ROM_START,                        LENGTH = ROM_LEN               /* rom               */
    ram               (rwx) : ORIGIN = RAM_START,                        LENGTH = RAM_LEN               /* ram               */
    ram_nocache       (rwx) : ORIGIN = RAM_NOCACHE_START,                LENGTH = RAM_NOCACHE_LEN       /* nocache           */
    psram             (rwx) : ORIGIN = PSRAM_START,                      LENGTH = PSRAM_LEN             /* psram             */
    mram_static_test  (rwx) : ORIGIN = MRAM_START,                       LENGTH = MRAM_STATIC_TEST_LEN  /* mram static test  */
    mram_static_crc   (rwx) : ORIGIN = MRAM_CRC_START,                   LENGTH = MRAM_CRC_LEN          /* mram static crc   */
    mram_spare_ram    (rwx) : ORIGIN = MRAM_SPARE_RAM_START,             LENGTH = MRAM_SPARE_RAM_LEN    /* mram spare ram    */
    mram_dynamic_test (rwx) : ORIGIN = MRAM_DYNAMIC_TEST_START,          LENGTH = MRAM_DYNAMIC_TEST_LEN /* mram dynamic test */
    mram_persistent   (rwx) : ORIGIN = MRAM_PERSISTENT_START,            LENGTH = MRAM_PERSISTENT_LEN   /* mram persistant   */
    noinit            (rwx) : ORIGIN = RAM_START + RAM_LEN,              LENGTH = RAM_NOINIT_LEN        /* noinit            */
}

/* The stack size used by the application. NOTE: you need to adjust according to your application. */
STACK_SIZE = DEFINED(STACK_SIZE) ? STACK_SIZE : DEFINED(__stack_size__) ? __stack_size__ : 0x1000;

/* The heapsize used by the application. NOTE: you need to adjust according to your application. */
/* WARNING. TCP IP stack example with heap_3 required heap size at least 226 960 bytes.
  This project uses heap_4, so FreeRTOS heap isn't located in system heap (system heap size is assigned here). Taking
  this into account system heap size was reduced to 153 600 bytes (initial heap size (226 960) - FreeRTOS heap size + additional
  amount of memory) */
HEAP_SIZE = DEFINED(HEAP_SIZE) ? HEAP_SIZE : DEFINED(__heap_size__) ? __heap_size__ : 0x20000;

/* Nocached SRAM size. */
SRAM_NOCACHE_SIZE = LENGTH(ram_nocache);

/* Section Definitions */
SECTIONS
{
    .text :
    {
        . = ALIGN(4);
        _sfixed = .;
        KEEP(*(.vectors .vectors.*))
        *(.text .text.* .gnu.linkonce.t.*)
        *(.glue_7t) *(.glue_7)
        *(.rodata .rodata* .gnu.linkonce.r.*)
        *(.ARM.extab* .gnu.linkonce.armextab.*)

        /* Support C constructors, and C destructors in both user code
           and the C library. This also provides support for C++ code. */
        . = ALIGN(4);
        KEEP(*(.init))
        . = ALIGN(4);
        __preinit_array_start = .;
        KEEP (*(.preinit_array))
        __preinit_array_end = .;

        . = ALIGN(4);
        __init_array_start = .;
        KEEP (*(SORT(.init_array.*)))
        KEEP (*(.init_array))
        __init_array_end = .;

        . = ALIGN(4);
        KEEP (*crtbegin.o(.ctors))
        KEEP (*(EXCLUDE_FILE (*crtend.o) .ctors))
        KEEP (*(SORT(.ctors.*)))
        KEEP (*crtend.o(.ctors))

        . = ALIGN(4);
        KEEP(*(.fini))

        . = ALIGN(4);
        __fini_array_start = .;
        KEEP (*(.fini_array))
        KEEP (*(SORT(.fini_array.*)))
        __fini_array_end = .;

        KEEP (*crtbegin.o(.dtors))
        KEEP (*(EXCLUDE_FILE (*crtend.o) .dtors))
        KEEP (*(SORT(.dtors.*)))
        KEEP (*crtend.o(.dtors))

        . = ALIGN(4);
        _efixed = .;            /* End of text section */
    } > rom

    /* .ARM.exidx is sorted, so has to go in its own output section.  */
    PROVIDE_HIDDEN (__exidx_start = .);
    .ARM.exidx :
    {
      *(.ARM.exidx* .gnu.linkonce.armexidx.*)
    } > rom
    PROVIDE_HIDDEN (__exidx_end = .);

    . = ALIGN(4);
    _etext = .;

    .relocate : AT (_etext)
    {
        . = ALIGN(4);
        _srelocate = .;
        *(.ramfunc .ramfunc.*);
        *(.data .data.*);
        . = ALIGN(4);
        _erelocate = .;
    } > ram

    /* .bss section which is used for uninitialized data */
    .bss (NOLOAD) :
    {
        . = ALIGN(4);
        _sbss = . ;
        _szero = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = . ;
        _ezero = .;
    } > mram_spare_ram

    .memory_test (NOLOAD):
    {
        . = ALIGN(4);
        _sram_test_start = .;
        . += 0x1000;
        _sram_test_end = .;
    } > ram

    /* heap section */
    .heap (NOLOAD):
    {
        . = ALIGN(8);
         _sheap = .;
        . = . + HEAP_SIZE;
        . = ALIGN(8);
        _eheap = .;
    } > ram

    /* stack section */
    .stack (NOLOAD):
    {
        . = ALIGN(8);
        _sstack = .;
        . = . + STACK_SIZE;
        . = ALIGN(8);
        _stack = .;
    } > ram

    .ram_nocache (NOLOAD):
    {
        . = ALIGN(4);
        _s_ram_nocache = .;
        *(.ram_nocache)
        . = ALIGN(4);
        _e_ram_nocache = .;
    } > ram_nocache

    /* noinit section */
    .noinit (NOLOAD):
    {
        . = ALIGN(4);
        KEEP(*(*.noinit*))
    } > noinit

    _ram_end_ = ORIGIN(ram) + LENGTH(ram) + LENGTH(ram_nocache)  - 1 ;

    .psram_test (NOLOAD):
    {
        . = ALIGN(4);
        _psram_test_start = .;
        . += 0x1000;
        _psram_test_end = .;
    } > psram

    .mram_static_test (NOLOAD) :
    {
        _mram_static_test_start = .;
        KEEP(*(.mram_static_test))
        KEEP(*(.mram_static_test.*))
        _mram_static_test_used_end = .;
    } > mram_static_test

    .mram_static_crc_test (NOLOAD) :
    {
        _mram_static_crc_start = .;
        KEEP(*(.mram_static_crc))
        KEEP(*(.mram_static_crc.*))
        _mram_static_crc_used_end = .;
    } > mram_static_crc

    .mram_dynamic_test (NOLOAD) :
    {
        _mram_dynamic_test_start = .;
        KEEP(*(.mram_dynamic_test))
        KEEP(*(.mram_dynamic_test.*))
        _mram_dynamic_test_used_end = .;
    } > mram_dynamic_test

    .mram_persistent (NOLOAD) :
    {
        _mram_persistent_start = .;
        _mram_boot_state_start = .;
        _mram_boot_state_offset = ABSOLUTE(_mram_boot_state_start - MRAM_START);
        . += 0x100;
        _mram_boot_state_end = .;
        KEEP(*(.mram_persistent))
        KEEP(*(.mram_persistent.*))
        _mram_persistent_used_end = .;
    } > mram_persistent

    _mram_static_test_end  = ORIGIN(mram_static_test)  + LENGTH(mram_static_test);
    _mram_static_crc_end   = ORIGIN(mram_static_crc)   + LENGTH(mram_static_crc);
    _mram_spare_ram_start  = ORIGIN(mram_spare_ram);
    _mram_spare_ram_end    = ORIGIN(mram_spare_ram)    + LENGTH(mram_spare_ram);
    _mram_dynamic_test_end = ORIGIN(mram_dynamic_test) + LENGTH(mram_dynamic_test);
    _mram_persistent_end   = ORIGIN(mram_persistent)   + LENGTH(mram_persistent);

    _mram_static_test_size  = LENGTH(mram_static_test);
    _mram_spare_ram_size    = LENGTH(mram_spare_ram);
    _mram_dynamic_test_size = LENGTH(mram_dynamic_test);
    _mram_persistent_size   = LENGTH(mram_persistent);

    ASSERT(
        _mram_static_test_used_end <= _mram_static_test_end,
        "MRAM static-test section overflow"
    )

    ASSERT(
        _mram_static_crc_used_end <= _mram_static_crc_end,
        "MRAM static crc section overflow"
    )

    ASSERT(
        _mram_dynamic_test_used_end <= _mram_dynamic_test_end,
        "MRAM dynamic-test section overflow"
    )

    ASSERT(
        _mram_persistent_used_end <= _mram_persistent_end,
        "MRAM persistent section overflow"
    )

    . = ALIGN(4);
    _end = .;
}
