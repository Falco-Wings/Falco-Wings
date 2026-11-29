/*******************************************************************************
  PIO PLIB

  Company:
    Microchip Technology Inc.

  File Name:
    plib_pio.h

  Summary:
    PIO PLIB Header File

  Description:
    This library provides an interface to control and interact with Parallel
    Input/Output controller (PIO) module.

*******************************************************************************/

/*******************************************************************************
* Copyright (C) 2018 Microchip Technology Inc. and its subsidiaries.
*
* Subject to your compliance with these terms, you may use Microchip software
* and any derivatives exclusively with Microchip products. It is your
* responsibility to comply with third party license terms applicable to your
* use of third party software (including open source software) that may
* accompany Microchip software.
*
* THIS SOFTWARE IS SUPPLIED BY MICROCHIP "AS IS". NO WARRANTIES, WHETHER
* EXPRESS, IMPLIED OR STATUTORY, APPLY TO THIS SOFTWARE, INCLUDING ANY IMPLIED
* WARRANTIES OF NON-INFRINGEMENT, MERCHANTABILITY, AND FITNESS FOR A
* PARTICULAR PURPOSE.
*
* IN NO EVENT WILL MICROCHIP BE LIABLE FOR ANY INDIRECT, SPECIAL, PUNITIVE,
* INCIDENTAL OR CONSEQUENTIAL LOSS, DAMAGE, COST OR EXPENSE OF ANY KIND
* WHATSOEVER RELATED TO THE SOFTWARE, HOWEVER CAUSED, EVEN IF MICROCHIP HAS
* BEEN ADVISED OF THE POSSIBILITY OR THE DAMAGES ARE FORESEEABLE. TO THE
* FULLEST EXTENT ALLOWED BY LAW, MICROCHIP'S TOTAL LIABILITY ON ALL CLAIMS IN
* ANY WAY RELATED TO THIS SOFTWARE WILL NOT EXCEED THE AMOUNT OF FEES, IF ANY,
* THAT YOU HAVE PAID DIRECTLY TO MICROCHIP FOR THIS SOFTWARE.
*******************************************************************************/

#ifndef PLIB_PIO_H
#define PLIB_PIO_H

#include "device.h"
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

// DOM-IGNORE-BEGIN
#ifdef __cplusplus  // Provide C++ Compatibility

    extern "C" {

#endif
// DOM-IGNORE-END

// *****************************************************************************
// *****************************************************************************
// Section: Data types and constants
// *****************************************************************************
// *****************************************************************************


/*** Macros for QSPI_IO3 pin ***/
#define QSPI_IO3_Get()               ((PIOD_REGS->PIO_PDSR >> 31U) & 0x1U)
#define QSPI_IO3_PIN                  PIO_PIN_PD31

/*** Macros for SMC_D8 pin ***/
#define SMC_D8_Get()               ((PIOE_REGS->PIO_PDSR >> 0U) & 0x1U)
#define SMC_D8_PIN                  PIO_PIN_PE0

/*** Macros for SMC_D9 pin ***/
#define SMC_D9_Get()               ((PIOE_REGS->PIO_PDSR >> 1U) & 0x1U)
#define SMC_D9_PIN                  PIO_PIN_PE1

/*** Macros for SMC_D10 pin ***/
#define SMC_D10_Get()               ((PIOE_REGS->PIO_PDSR >> 2U) & 0x1U)
#define SMC_D10_PIN                  PIO_PIN_PE2

/*** Macros for SMC_D11 pin ***/
#define SMC_D11_Get()               ((PIOE_REGS->PIO_PDSR >> 3U) & 0x1U)
#define SMC_D11_PIN                  PIO_PIN_PE3

/*** Macros for SMC_D0 pin ***/
#define SMC_D0_Get()               ((PIOC_REGS->PIO_PDSR >> 0U) & 0x1U)
#define SMC_D0_PIN                  PIO_PIN_PC0

/*** Macros for SMC_A8 pin ***/
#define SMC_A8_Get()               ((PIOC_REGS->PIO_PDSR >> 27U) & 0x1U)
#define SMC_A8_PIN                  PIO_PIN_PC27

/*** Macros for SMC_A7 pin ***/
#define SMC_A7_Get()               ((PIOC_REGS->PIO_PDSR >> 26U) & 0x1U)
#define SMC_A7_PIN                  PIO_PIN_PC26

/*** Macros for SMC_A12 pin ***/
#define SMC_A12_Get()               ((PIOC_REGS->PIO_PDSR >> 31U) & 0x1U)
#define SMC_A12_PIN                  PIO_PIN_PC31

/*** Macros for SMC_A11 pin ***/
#define SMC_A11_Get()               ((PIOC_REGS->PIO_PDSR >> 30U) & 0x1U)
#define SMC_A11_PIN                  PIO_PIN_PC30

/*** Macros for SMC_A10 pin ***/
#define SMC_A10_Get()               ((PIOC_REGS->PIO_PDSR >> 29U) & 0x1U)
#define SMC_A10_PIN                  PIO_PIN_PC29

/*** Macros for MCAN1_CANRX1 pin ***/
#define MCAN1_CANRX1_Get()               ((PIOC_REGS->PIO_PDSR >> 12U) & 0x1U)
#define MCAN1_CANRX1_PIN                  PIO_PIN_PC12

/*** Macros for SMC_CS1 pin ***/
#define SMC_CS1_Get()               ((PIOC_REGS->PIO_PDSR >> 15U) & 0x1U)
#define SMC_CS1_PIN                  PIO_PIN_PC15

/*** Macros for MCU_GPIO1 pin ***/
#define MCU_GPIO1_Set()               (PIOC_REGS->PIO_SODR = ((uint32_t)1U<<13U))
#define MCU_GPIO1_Clear()             (PIOC_REGS->PIO_CODR = ((uint32_t)1U<<13U))
#define MCU_GPIO1_Toggle()            (PIOC_REGS->PIO_ODSR ^= ((uint32_t)1U<<13U))
#define MCU_GPIO1_OutputEnable()      (PIOC_REGS->PIO_OER = ((uint32_t)1U<<13U))
#define MCU_GPIO1_InputEnable()       (PIOC_REGS->PIO_ODR = ((uint32_t)1U<<13U))
#define MCU_GPIO1_Get()               ((PIOC_REGS->PIO_PDSR >> 13U) & 0x1U)
#define MCU_GPIO1_PIN                  PIO_PIN_PC13
#define MCU_GPIO1_InterruptEnable()   (PIOC_REGS->PIO_IER = (1<<13))
#define MCU_GPIO1_InterruptDisable()  (PIOC_REGS->PIO_IDR = (1<<13))

/*** Macros for CAN1_EN pin ***/
#define CAN1_EN_Set()               (PIOB_REGS->PIO_SODR = ((uint32_t)1U<<1U))
#define CAN1_EN_Clear()             (PIOB_REGS->PIO_CODR = ((uint32_t)1U<<1U))
#define CAN1_EN_Toggle()            (PIOB_REGS->PIO_ODSR ^= ((uint32_t)1U<<1U))
#define CAN1_EN_OutputEnable()      (PIOB_REGS->PIO_OER = ((uint32_t)1U<<1U))
#define CAN1_EN_InputEnable()       (PIOB_REGS->PIO_ODR = ((uint32_t)1U<<1U))
#define CAN1_EN_Get()               ((PIOB_REGS->PIO_PDSR >> 1U) & 0x1U)
#define CAN1_EN_PIN                  PIO_PIN_PB1

/*** Macros for SMC_A15 pin ***/
#define SMC_A15_Get()               ((PIOA_REGS->PIO_PDSR >> 20U) & 0x1U)
#define SMC_A15_PIN                  PIO_PIN_PA20

/*** Macros for SMC_A14 pin ***/
#define SMC_A14_Get()               ((PIOA_REGS->PIO_PDSR >> 19U) & 0x1U)
#define SMC_A14_PIN                  PIO_PIN_PA19

/*** Macros for SMC_A13 pin ***/
#define SMC_A13_Get()               ((PIOA_REGS->PIO_PDSR >> 18U) & 0x1U)
#define SMC_A13_PIN                  PIO_PIN_PA18

/*** Macros for QSPI_IO2 pin ***/
#define QSPI_IO2_Get()               ((PIOA_REGS->PIO_PDSR >> 17U) & 0x1U)
#define QSPI_IO2_PIN                  PIO_PIN_PA17

/*** Macros for MCAN0_CANTX0 pin ***/
#define MCAN0_CANTX0_Get()               ((PIOB_REGS->PIO_PDSR >> 2U) & 0x1U)
#define MCAN0_CANTX0_PIN                  PIO_PIN_PB2

/*** Macros for SMC_D12 pin ***/
#define SMC_D12_Get()               ((PIOE_REGS->PIO_PDSR >> 4U) & 0x1U)
#define SMC_D12_PIN                  PIO_PIN_PE4

/*** Macros for SMC_D13 pin ***/
#define SMC_D13_Get()               ((PIOE_REGS->PIO_PDSR >> 5U) & 0x1U)
#define SMC_D13_PIN                  PIO_PIN_PE5

/*** Macros for MCAN0_CANRX0 pin ***/
#define MCAN0_CANRX0_Get()               ((PIOB_REGS->PIO_PDSR >> 3U) & 0x1U)
#define MCAN0_CANRX0_PIN                  PIO_PIN_PB3

/*** Macros for Error_MMCU pin ***/
#define Error_MMCU_Set()               (PIOA_REGS->PIO_SODR = ((uint32_t)1U<<21U))
#define Error_MMCU_Clear()             (PIOA_REGS->PIO_CODR = ((uint32_t)1U<<21U))
#define Error_MMCU_Toggle()            (PIOA_REGS->PIO_ODSR ^= ((uint32_t)1U<<21U))
#define Error_MMCU_OutputEnable()      (PIOA_REGS->PIO_OER = ((uint32_t)1U<<21U))
#define Error_MMCU_InputEnable()       (PIOA_REGS->PIO_ODR = ((uint32_t)1U<<21U))
#define Error_MMCU_Get()               ((PIOA_REGS->PIO_PDSR >> 21U) & 0x1U)
#define Error_MMCU_PIN                  PIO_PIN_PA21

/*** Macros for AFEC0_AD0 pin ***/
#define AFEC0_AD0_Get()               ((PIOD_REGS->PIO_PDSR >> 30U) & 0x1U)
#define AFEC0_AD0_PIN                  PIO_PIN_PD30

/*** Macros for SMC_CS2 pin ***/
#define SMC_CS2_Get()               ((PIOA_REGS->PIO_PDSR >> 22U) & 0x1U)
#define SMC_CS2_PIN                  PIO_PIN_PA22

/*** Macros for SMC_D1 pin ***/
#define SMC_D1_Get()               ((PIOC_REGS->PIO_PDSR >> 1U) & 0x1U)
#define SMC_D1_PIN                  PIO_PIN_PC1

/*** Macros for SMC_D2 pin ***/
#define SMC_D2_Get()               ((PIOC_REGS->PIO_PDSR >> 2U) & 0x1U)
#define SMC_D2_PIN                  PIO_PIN_PC2

/*** Macros for SMC_D3 pin ***/
#define SMC_D3_Get()               ((PIOC_REGS->PIO_PDSR >> 3U) & 0x1U)
#define SMC_D3_PIN                  PIO_PIN_PC3

/*** Macros for SMC_D4 pin ***/
#define SMC_D4_Get()               ((PIOC_REGS->PIO_PDSR >> 4U) & 0x1U)
#define SMC_D4_PIN                  PIO_PIN_PC4

/*** Macros for QSPI_IO0 pin ***/
#define QSPI_IO0_Get()               ((PIOA_REGS->PIO_PDSR >> 13U) & 0x1U)
#define QSPI_IO0_PIN                  PIO_PIN_PA13

/*** Macros for SMC_D15 pin ***/
#define SMC_D15_Get()               ((PIOA_REGS->PIO_PDSR >> 16U) & 0x1U)
#define SMC_D15_PIN                  PIO_PIN_PA16

/*** Macros for SMC_A18 pin ***/
#define SMC_A18_Get()               ((PIOA_REGS->PIO_PDSR >> 23U) & 0x1U)
#define SMC_A18_PIN                  PIO_PIN_PA23

/*** Macros for I2C2_SDA pin ***/
#define I2C2_SDA_Get()               ((PIOD_REGS->PIO_PDSR >> 27U) & 0x1U)
#define I2C2_SDA_PIN                  PIO_PIN_PD27

/*** Macros for SMC_D7 pin ***/
#define SMC_D7_Get()               ((PIOC_REGS->PIO_PDSR >> 7U) & 0x1U)
#define SMC_D7_PIN                  PIO_PIN_PC7

/*** Macros for SMC_D14 pin ***/
#define SMC_D14_Get()               ((PIOA_REGS->PIO_PDSR >> 15U) & 0x1U)
#define SMC_D14_PIN                  PIO_PIN_PA15

/*** Macros for QSPI_CLK pin ***/
#define QSPI_CLK_Get()               ((PIOA_REGS->PIO_PDSR >> 14U) & 0x1U)
#define QSPI_CLK_PIN                  PIO_PIN_PA14

/*** Macros for URXD2 pin ***/
#define URXD2_Get()               ((PIOD_REGS->PIO_PDSR >> 25U) & 0x1U)
#define URXD2_PIN                  PIO_PIN_PD25

/*** Macros for UTXD2 pin ***/
#define UTXD2_Get()               ((PIOD_REGS->PIO_PDSR >> 26U) & 0x1U)
#define UTXD2_PIN                  PIO_PIN_PD26

/*** Macros for SMC_D6 pin ***/
#define SMC_D6_Get()               ((PIOC_REGS->PIO_PDSR >> 6U) & 0x1U)
#define SMC_D6_PIN                  PIO_PIN_PC6

/*** Macros for ALERT_EXP1 pin ***/
#define ALERT_EXP1_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<24U))
#define ALERT_EXP1_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<24U))
#define ALERT_EXP1_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<24U))
#define ALERT_EXP1_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<24U))
#define ALERT_EXP1_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<24U))
#define ALERT_EXP1_Get()               ((PIOD_REGS->PIO_PDSR >> 24U) & 0x1U)
#define ALERT_EXP1_PIN                  PIO_PIN_PD24
#define ALERT_EXP1_InterruptEnable()   (PIOD_REGS->PIO_IER = (1<<24))
#define ALERT_EXP1_InterruptDisable()  (PIOD_REGS->PIO_IDR = (1<<24))

/*** Macros for SMC_A19 pin ***/
#define SMC_A19_Get()               ((PIOA_REGS->PIO_PDSR >> 24U) & 0x1U)
#define SMC_A19_PIN                  PIO_PIN_PA24

/*** Macros for Status_MMCU pin ***/
#define Status_MMCU_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<23U))
#define Status_MMCU_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<23U))
#define Status_MMCU_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<23U))
#define Status_MMCU_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<23U))
#define Status_MMCU_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<23U))
#define Status_MMCU_Get()               ((PIOD_REGS->PIO_PDSR >> 23U) & 0x1U)
#define Status_MMCU_PIN                  PIO_PIN_PD23

/*** Macros for SMC_D5 pin ***/
#define SMC_D5_Get()               ((PIOC_REGS->PIO_PDSR >> 5U) & 0x1U)
#define SMC_D5_PIN                  PIO_PIN_PC5

/*** Macros for SPI0_CLK pin ***/
#define SPI0_CLK_Get()               ((PIOD_REGS->PIO_PDSR >> 22U) & 0x1U)
#define SPI0_CLK_PIN                  PIO_PIN_PD22

/*** Macros for SPI0_MOSI pin ***/
#define SPI0_MOSI_Get()               ((PIOD_REGS->PIO_PDSR >> 21U) & 0x1U)
#define SPI0_MOSI_PIN                  PIO_PIN_PD21

/*** Macros for QSPI_CS pin ***/
#define QSPI_CS_Get()               ((PIOA_REGS->PIO_PDSR >> 11U) & 0x1U)
#define QSPI_CS_PIN                  PIO_PIN_PA11

/*** Macros for SPI0_MISO pin ***/
#define SPI0_MISO_Get()               ((PIOD_REGS->PIO_PDSR >> 20U) & 0x1U)
#define SPI0_MISO_PIN                  PIO_PIN_PD20

/*** Macros for UTXD0 pin ***/
#define UTXD0_Get()               ((PIOA_REGS->PIO_PDSR >> 10U) & 0x1U)
#define UTXD0_PIN                  PIO_PIN_PA10

/*** Macros for UTXD4 pin ***/
#define UTXD4_Get()               ((PIOD_REGS->PIO_PDSR >> 19U) & 0x1U)
#define UTXD4_PIN                  PIO_PIN_PD19

/*** Macros for QSPI_IO1 pin ***/
#define QSPI_IO1_Get()               ((PIOA_REGS->PIO_PDSR >> 12U) & 0x1U)
#define QSPI_IO1_PIN                  PIO_PIN_PA12

/*** Macros for URXD4 pin ***/
#define URXD4_Get()               ((PIOD_REGS->PIO_PDSR >> 18U) & 0x1U)
#define URXD4_PIN                  PIO_PIN_PD18

/*** Macros for I2C2_SCK pin ***/
#define I2C2_SCK_Get()               ((PIOD_REGS->PIO_PDSR >> 28U) & 0x1U)
#define I2C2_SCK_PIN                  PIO_PIN_PD28

/*** Macros for UART_EXT_RXD pin ***/
#define UART_EXT_RXD_Get()               ((PIOA_REGS->PIO_PDSR >> 5U) & 0x1U)
#define UART_EXT_RXD_PIN                  PIO_PIN_PA5

/*** Macros for I2C1_SELECT pin ***/
#define I2C1_SELECT_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<17U))
#define I2C1_SELECT_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<17U))
#define I2C1_SELECT_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<17U))
#define I2C1_SELECT_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<17U))
#define I2C1_SELECT_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<17U))
#define I2C1_SELECT_Get()               ((PIOD_REGS->PIO_PDSR >> 17U) & 0x1U)
#define I2C1_SELECT_PIN                  PIO_PIN_PD17

/*** Macros for URXD0 pin ***/
#define URXD0_Get()               ((PIOA_REGS->PIO_PDSR >> 9U) & 0x1U)
#define URXD0_PIN                  PIO_PIN_PA9

/*** Macros for SMC_A9 pin ***/
#define SMC_A9_Get()               ((PIOC_REGS->PIO_PDSR >> 28U) & 0x1U)
#define SMC_A9_PIN                  PIO_PIN_PC28

/*** Macros for I2C0_SCK pin ***/
#define I2C0_SCK_Get()               ((PIOA_REGS->PIO_PDSR >> 4U) & 0x1U)
#define I2C0_SCK_PIN                  PIO_PIN_PA4

/*** Macros for ALERT_EXP2 pin ***/
#define ALERT_EXP2_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<16U))
#define ALERT_EXP2_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<16U))
#define ALERT_EXP2_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<16U))
#define ALERT_EXP2_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<16U))
#define ALERT_EXP2_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<16U))
#define ALERT_EXP2_Get()               ((PIOD_REGS->PIO_PDSR >> 16U) & 0x1U)
#define ALERT_EXP2_PIN                  PIO_PIN_PD16
#define ALERT_EXP2_InterruptEnable()   (PIOD_REGS->PIO_IER = (1<<16))
#define ALERT_EXP2_InterruptDisable()  (PIOD_REGS->PIO_IDR = (1<<16))

/*** Macros for SMC_WE pin ***/
#define SMC_WE_Get()               ((PIOC_REGS->PIO_PDSR >> 8U) & 0x1U)
#define SMC_WE_PIN                  PIO_PIN_PC8

/*** Macros for SMC_ZZ pin ***/
#define SMC_ZZ_Get()               ((PIOC_REGS->PIO_PDSR >> 9U) & 0x1U)
#define SMC_ZZ_PIN                  PIO_PIN_PC9

/*** Macros for CAN0_EN pin ***/
#define CAN0_EN_Set()               (PIOB_REGS->PIO_SODR = ((uint32_t)1U<<12U))
#define CAN0_EN_Clear()             (PIOB_REGS->PIO_CODR = ((uint32_t)1U<<12U))
#define CAN0_EN_Toggle()            (PIOB_REGS->PIO_ODSR ^= ((uint32_t)1U<<12U))
#define CAN0_EN_OutputEnable()      (PIOB_REGS->PIO_OER = ((uint32_t)1U<<12U))
#define CAN0_EN_InputEnable()       (PIOB_REGS->PIO_ODR = ((uint32_t)1U<<12U))
#define CAN0_EN_Get()               ((PIOB_REGS->PIO_PDSR >> 12U) & 0x1U)
#define CAN0_EN_PIN                  PIO_PIN_PB12

/*** Macros for I2C0_SDA pin ***/
#define I2C0_SDA_Get()               ((PIOA_REGS->PIO_PDSR >> 3U) & 0x1U)
#define I2C0_SDA_PIN                  PIO_PIN_PA3

/*** Macros for GPIO_PD12 pin ***/
#define GPIO_PD12_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<12U))
#define GPIO_PD12_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<12U))
#define GPIO_PD12_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<12U))
#define GPIO_PD12_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<12U))
#define GPIO_PD12_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<12U))
#define GPIO_PD12_Get()               ((PIOD_REGS->PIO_PDSR >> 12U) & 0x1U)
#define GPIO_PD12_PIN                  PIO_PIN_PD12

/*** Macros for SMC_OE pin ***/
#define SMC_OE_Get()               ((PIOC_REGS->PIO_PDSR >> 11U) & 0x1U)
#define SMC_OE_PIN                  PIO_PIN_PC11

/*** Macros for MCAN1_CANTX1 pin ***/
#define MCAN1_CANTX1_Get()               ((PIOC_REGS->PIO_PDSR >> 14U) & 0x1U)
#define MCAN1_CANTX1_PIN                  PIO_PIN_PC14

/*** Macros for SMC_A17 pin ***/
#define SMC_A17_Get()               ((PIOA_REGS->PIO_PDSR >> 1U) & 0x1U)
#define SMC_A17_PIN                  PIO_PIN_PA1

/*** Macros for SMC_A20 pin ***/
#define SMC_A20_Get()               ((PIOC_REGS->PIO_PDSR >> 16U) & 0x1U)
#define SMC_A20_PIN                  PIO_PIN_PC16

/*** Macros for IMU2_INT pin ***/
#define IMU2_INT_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<10U))
#define IMU2_INT_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<10U))
#define IMU2_INT_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<10U))
#define IMU2_INT_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<10U))
#define IMU2_INT_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<10U))
#define IMU2_INT_Get()               ((PIOD_REGS->PIO_PDSR >> 10U) & 0x1U)
#define IMU2_INT_PIN                  PIO_PIN_PD10
#define IMU2_INT_InterruptEnable()   (PIOD_REGS->PIO_IER = (1<<10))
#define IMU2_INT_InterruptDisable()  (PIOD_REGS->PIO_IDR = (1<<10))

/*** Macros for SMC_A16 pin ***/
#define SMC_A16_Get()               ((PIOA_REGS->PIO_PDSR >> 0U) & 0x1U)
#define SMC_A16_PIN                  PIO_PIN_PA0

/*** Macros for SMC_A21 pin ***/
#define SMC_A21_Get()               ((PIOC_REGS->PIO_PDSR >> 17U) & 0x1U)
#define SMC_A21_PIN                  PIO_PIN_PC17

/*** Macros for I2C1_SDA pin ***/
#define I2C1_SDA_Get()               ((PIOB_REGS->PIO_PDSR >> 4U) & 0x1U)
#define I2C1_SDA_PIN                  PIO_PIN_PB4

/*** Macros for SMC_UB pin ***/
#define SMC_UB_Get()               ((PIOD_REGS->PIO_PDSR >> 15U) & 0x1U)
#define SMC_UB_PIN                  PIO_PIN_PD15

/*** Macros for MCU_GPIO2 pin ***/
#define MCU_GPIO2_Set()               (PIOD_REGS->PIO_SODR = ((uint32_t)1U<<29U))
#define MCU_GPIO2_Clear()             (PIOD_REGS->PIO_CODR = ((uint32_t)1U<<29U))
#define MCU_GPIO2_Toggle()            (PIOD_REGS->PIO_ODSR ^= ((uint32_t)1U<<29U))
#define MCU_GPIO2_OutputEnable()      (PIOD_REGS->PIO_OER = ((uint32_t)1U<<29U))
#define MCU_GPIO2_InputEnable()       (PIOD_REGS->PIO_ODR = ((uint32_t)1U<<29U))
#define MCU_GPIO2_Get()               ((PIOD_REGS->PIO_PDSR >> 29U) & 0x1U)
#define MCU_GPIO2_PIN                  PIO_PIN_PD29
#define MCU_GPIO2_InterruptEnable()   (PIOD_REGS->PIO_IER = (1<<29))
#define MCU_GPIO2_InterruptDisable()  (PIOD_REGS->PIO_IDR = (1<<29))

/*** Macros for I2C1_SCK pin ***/
#define I2C1_SCK_Get()               ((PIOB_REGS->PIO_PDSR >> 5U) & 0x1U)
#define I2C1_SCK_PIN                  PIO_PIN_PB5

/*** Macros for SMC_LB pin ***/
#define SMC_LB_Get()               ((PIOC_REGS->PIO_PDSR >> 18U) & 0x1U)
#define SMC_LB_PIN                  PIO_PIN_PC18

/*** Macros for UART_EXT_TXD pin ***/
#define UART_EXT_TXD_Get()               ((PIOA_REGS->PIO_PDSR >> 6U) & 0x1U)
#define UART_EXT_TXD_PIN                  PIO_PIN_PA6

/*** Macros for SMC_A0 pin ***/
#define SMC_A0_Get()               ((PIOC_REGS->PIO_PDSR >> 19U) & 0x1U)
#define SMC_A0_PIN                  PIO_PIN_PC19

/*** Macros for SMC_A1 pin ***/
#define SMC_A1_Get()               ((PIOC_REGS->PIO_PDSR >> 20U) & 0x1U)
#define SMC_A1_PIN                  PIO_PIN_PC20

/*** Macros for SMC_A2 pin ***/
#define SMC_A2_Get()               ((PIOC_REGS->PIO_PDSR >> 21U) & 0x1U)
#define SMC_A2_PIN                  PIO_PIN_PC21

/*** Macros for SMC_A3 pin ***/
#define SMC_A3_Get()               ((PIOC_REGS->PIO_PDSR >> 22U) & 0x1U)
#define SMC_A3_PIN                  PIO_PIN_PC22

/*** Macros for SMC_A4 pin ***/
#define SMC_A4_Get()               ((PIOC_REGS->PIO_PDSR >> 23U) & 0x1U)
#define SMC_A4_PIN                  PIO_PIN_PC23

/*** Macros for SMC_A5 pin ***/
#define SMC_A5_Get()               ((PIOC_REGS->PIO_PDSR >> 24U) & 0x1U)
#define SMC_A5_PIN                  PIO_PIN_PC24

/*** Macros for SMC_A6 pin ***/
#define SMC_A6_Get()               ((PIOC_REGS->PIO_PDSR >> 25U) & 0x1U)
#define SMC_A6_PIN                  PIO_PIN_PC25

/*** Macros for IMU1_INT pin ***/
#define IMU1_INT_Set()               (PIOB_REGS->PIO_SODR = ((uint32_t)1U<<13U))
#define IMU1_INT_Clear()             (PIOB_REGS->PIO_CODR = ((uint32_t)1U<<13U))
#define IMU1_INT_Toggle()            (PIOB_REGS->PIO_ODSR ^= ((uint32_t)1U<<13U))
#define IMU1_INT_OutputEnable()      (PIOB_REGS->PIO_OER = ((uint32_t)1U<<13U))
#define IMU1_INT_InputEnable()       (PIOB_REGS->PIO_ODR = ((uint32_t)1U<<13U))
#define IMU1_INT_Get()               ((PIOB_REGS->PIO_PDSR >> 13U) & 0x1U)
#define IMU1_INT_PIN                  PIO_PIN_PB13
#define IMU1_INT_InterruptEnable()   (PIOB_REGS->PIO_IER = (1<<13))
#define IMU1_INT_InterruptDisable()  (PIOB_REGS->PIO_IDR = (1<<13))


// *****************************************************************************
/* PIO Port

  Summary:
    Identifies the available PIO Ports.

  Description:
    This enumeration identifies the available PIO Ports.

  Remarks:
    The caller should not rely on the specific numbers assigned to any of
    these values as they may change from one processor to the next.

    Not all ports are available on all devices.  Refer to the specific
    device data sheet to determine which ports are supported.
*/


#define    PIO_PORT_A       (PIOA_BASE_ADDRESS)
#define    PIO_PORT_B       (PIOB_BASE_ADDRESS)
#define     PIO_PORT_C      (PIOC_BASE_ADDRESS)
#define     PIO_PORT_D      (PIOD_BASE_ADDRESS)
#define     PIO_PORT_E      (PIOE_BASE_ADDRESS)
typedef uint32_t PIO_PORT;

// *****************************************************************************
/* PIO Port Pins

  Summary:
    Identifies the available PIO port pins.

  Description:
    This enumeration identifies the available PIO port pins.

  Remarks:
    The caller should not rely on the specific numbers assigned to any of
    these values as they may change from one processor to the next.

    Not all pins are available on all devices.  Refer to the specific
    device data sheet to determine which pins are supported.
*/

#define    PIO_PIN_PA0     (0U)
#define    PIO_PIN_PA1     (1U)
#define    PIO_PIN_PA2     (2U)
#define    PIO_PIN_PA3     (3U)
#define    PIO_PIN_PA4     (4U)
#define    PIO_PIN_PA5     (5U)
#define    PIO_PIN_PA6     (6U)
#define    PIO_PIN_PA7     (7U)
#define    PIO_PIN_PA8     (8U)
#define    PIO_PIN_PA9     (9U)
#define    PIO_PIN_PA10     (10U)
#define    PIO_PIN_PA11     (11U)
#define    PIO_PIN_PA12     (12U)
#define    PIO_PIN_PA13     (13U)
#define    PIO_PIN_PA14     (14U)
#define    PIO_PIN_PA15     (15U)
#define    PIO_PIN_PA16     (16U)
#define    PIO_PIN_PA17     (17U)
#define    PIO_PIN_PA18     (18U)
#define    PIO_PIN_PA19     (19U)
#define    PIO_PIN_PA20     (20U)
#define    PIO_PIN_PA21     (21U)
#define    PIO_PIN_PA22     (22U)
#define    PIO_PIN_PA23     (23U)
#define    PIO_PIN_PA24     (24U)
#define    PIO_PIN_PA25     (25U)
#define    PIO_PIN_PA26     (26U)
#define    PIO_PIN_PA27     (27U)
#define    PIO_PIN_PA28     (28U)
#define    PIO_PIN_PA29     (29U)
#define    PIO_PIN_PA30     (30U)
#define    PIO_PIN_PA31     (31U)
#define    PIO_PIN_PB0     (32U)
#define    PIO_PIN_PB1     (33U)
#define    PIO_PIN_PB2     (34U)
#define    PIO_PIN_PB3     (35U)
#define    PIO_PIN_PB4     (36U)
#define    PIO_PIN_PB5     (37U)
#define    PIO_PIN_PB6     (38U)
#define    PIO_PIN_PB7     (39U)
#define    PIO_PIN_PB8     (40U)
#define    PIO_PIN_PB9     (41U)
#define    PIO_PIN_PB12     (44U)
#define    PIO_PIN_PB13     (45U)
#define    PIO_PIN_PC0     (64U)
#define    PIO_PIN_PC1     (65U)
#define    PIO_PIN_PC2     (66U)
#define    PIO_PIN_PC3     (67U)
#define    PIO_PIN_PC4     (68U)
#define    PIO_PIN_PC5     (69U)
#define    PIO_PIN_PC6     (70U)
#define    PIO_PIN_PC7     (71U)
#define    PIO_PIN_PC8     (72U)
#define    PIO_PIN_PC9     (73U)
#define    PIO_PIN_PC10     (74U)
#define    PIO_PIN_PC11     (75U)
#define    PIO_PIN_PC12     (76U)
#define    PIO_PIN_PC13     (77U)
#define    PIO_PIN_PC14     (78U)
#define    PIO_PIN_PC15     (79U)
#define    PIO_PIN_PC16     (80U)
#define    PIO_PIN_PC17     (81U)
#define    PIO_PIN_PC18     (82U)
#define    PIO_PIN_PC19     (83U)
#define    PIO_PIN_PC20     (84U)
#define    PIO_PIN_PC21     (85U)
#define    PIO_PIN_PC22     (86U)
#define    PIO_PIN_PC23     (87U)
#define    PIO_PIN_PC24     (88U)
#define    PIO_PIN_PC25     (89U)
#define    PIO_PIN_PC26     (90U)
#define    PIO_PIN_PC27     (91U)
#define    PIO_PIN_PC28     (92U)
#define    PIO_PIN_PC29     (93U)
#define    PIO_PIN_PC30     (94U)
#define    PIO_PIN_PC31     (95U)
#define    PIO_PIN_PD0     (96U)
#define    PIO_PIN_PD1     (97U)
#define    PIO_PIN_PD2     (98U)
#define    PIO_PIN_PD3     (99U)
#define    PIO_PIN_PD4     (100U)
#define    PIO_PIN_PD5     (101U)
#define    PIO_PIN_PD6     (102U)
#define    PIO_PIN_PD7     (103U)
#define    PIO_PIN_PD8     (104U)
#define    PIO_PIN_PD9     (105U)
#define    PIO_PIN_PD10     (106U)
#define    PIO_PIN_PD11     (107U)
#define    PIO_PIN_PD12     (108U)
#define    PIO_PIN_PD13     (109U)
#define    PIO_PIN_PD14     (110U)
#define    PIO_PIN_PD15     (111U)
#define    PIO_PIN_PD16     (112U)
#define    PIO_PIN_PD17     (113U)
#define    PIO_PIN_PD18     (114U)
#define    PIO_PIN_PD19     (115U)
#define    PIO_PIN_PD20     (116U)
#define    PIO_PIN_PD21     (117U)
#define    PIO_PIN_PD22     (118U)
#define    PIO_PIN_PD23     (119U)
#define    PIO_PIN_PD24     (120U)
#define    PIO_PIN_PD25     (121U)
#define    PIO_PIN_PD26     (122U)
#define    PIO_PIN_PD27     (123U)
#define    PIO_PIN_PD28     (124U)
#define    PIO_PIN_PD29     (125U)
#define    PIO_PIN_PD30     (126U)
#define    PIO_PIN_PD31     (127U)
#define    PIO_PIN_PE0     (128U)
#define    PIO_PIN_PE1     (129U)
#define    PIO_PIN_PE2     (130U)
#define    PIO_PIN_PE3     (131U)
#define    PIO_PIN_PE4     (132U)
#define    PIO_PIN_PE5     (133U)

    /* This element should not be used in any of the PIO APIs.
       It will be used by other modules or application to denote that none of the PIO Pin is used */
#define    PIO_PIN_NONE         ( -1)

typedef uint32_t PIO_PIN;

typedef  void (*PIO_PIN_CALLBACK) ( PIO_PIN pin, uintptr_t context);

void PIO_Initialize(void);

// *****************************************************************************
// *****************************************************************************
// Section: PIO Functions which operates on multiple pins of a port
// *****************************************************************************
// *****************************************************************************

uint32_t PIO_PortRead(PIO_PORT port);

void PIO_PortWrite(PIO_PORT port, uint32_t mask, uint32_t value);

uint32_t PIO_PortLatchRead ( PIO_PORT port );

void PIO_PortSet(PIO_PORT port, uint32_t mask);

void PIO_PortClear(PIO_PORT port, uint32_t mask);

void PIO_PortToggle(PIO_PORT port, uint32_t mask);

void PIO_PortInputEnable(PIO_PORT port, uint32_t mask);

void PIO_PortOutputEnable(PIO_PORT port, uint32_t mask);

void PIO_PortInterruptEnable(PIO_PORT port, uint32_t mask);

void PIO_PortInterruptDisable(PIO_PORT port, uint32_t mask);

// *****************************************************************************
// *****************************************************************************
// Section: Local Data types and Prototypes
// *****************************************************************************
// *****************************************************************************

typedef struct {

    /* target pin */
    PIO_PIN                 pin;

    /* Callback for event on target pin*/
    PIO_PIN_CALLBACK        callback;

    /* Callback Context */
    uintptr_t               context;

} PIO_PIN_CALLBACK_OBJ;

// *****************************************************************************
// *****************************************************************************
// Section: PIO Functions which operates on one pin at a time
// *****************************************************************************
// *****************************************************************************

static inline void PIO_PinWrite(PIO_PIN pin, bool value)
{
    PIO_PortWrite((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), (uint32_t)(0x1) << (pin & 0x1fU), (uint32_t)(value) << (pin & 0x1fU));
}

static inline bool PIO_PinRead(PIO_PIN pin)
{
    return (bool)((PIO_PortRead((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U)))) >> (pin & 0x1FU)) & 0x1U);
}

static inline bool PIO_PinLatchRead(PIO_PIN pin)
{
    return (bool)((PIO_PortLatchRead((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U)))) >> (pin & 0x1FU)) & 0x1U);
}

static inline void PIO_PinToggle(PIO_PIN pin)
{
    PIO_PortToggle((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), 0x1UL << (pin & 0x1FU));
}

static inline void PIO_PinSet(PIO_PIN pin)
{
    PIO_PortSet((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5))), 0x1UL << (pin & 0x1FU));
}

static inline void PIO_PinClear(PIO_PIN pin)
{
    PIO_PortClear((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), 0x1UL << (pin & 0x1FU));
}

static inline void PIO_PinInputEnable(PIO_PIN pin)
{
    PIO_PortInputEnable((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), 0x1UL << (pin & 0x1FU));
}

static inline void PIO_PinOutputEnable(PIO_PIN pin)
{
    PIO_PortOutputEnable((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), 0x1UL << (pin & 0x1FU));
}

static inline void PIO_PinInterruptEnable(PIO_PIN pin)
{
    PIO_PortInterruptEnable((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), 0x1UL << (pin & 0x1FU));
}

static inline void PIO_PinInterruptDisable(PIO_PIN pin)
{
    PIO_PortInterruptDisable((PIO_PORT)(PIOA_BASE_ADDRESS + (0x200U * (pin>>5U))), 0x1UL << (pin & 0x1FU));
}

bool PIO_PinInterruptCallbackRegister(
    PIO_PIN pin,
    const PIO_PIN_CALLBACK callback,
    uintptr_t context
);

// DOM-IGNORE-BEGIN
#ifdef __cplusplus  // Provide C++ Compatibility

    }

#endif
// DOM-IGNORE-END
#endif // PLIB_PIO_H
