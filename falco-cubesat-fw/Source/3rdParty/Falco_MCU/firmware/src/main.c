/*******************************************************************************
  Main Source File

  Company:
    Microchip Technology Inc.

  File Name:
    main.c

  Summary:
    This file contains the "main" function for a project.

  Description:
    This file contains the "main" function for a project.  The
    "main" function calls the "SYS_Initialize" function to initialize the state
    machines of all modules in the system
 *******************************************************************************/

// *****************************************************************************
// *****************************************************************************
// Section: Included Files
// *****************************************************************************
// *****************************************************************************

#include <stddef.h>                     // Defines NULL
#include <stdbool.h>                    // Defines true
#include <stdlib.h>                     // Defines EXIT_FAILURE
#include "definitions.h"                // SYS function prototypes

// *****************************************************************************
// *****************************************************************************
// Section: Main Entry Point
// *****************************************************************************
// *****************************************************************************

extern void app_main();
extern void app_init();

int main ( void )
{
    /* Initialize all modules */
    SYS_Initialize ( NULL );

    app_main();
    SYS_Tasks ( );

    while ( true )
    {
        /* Maintain state machines of all polled MPLAB Harmony modules. */
    }

  return ( EXIT_FAILURE );
}


/*******************************************************************************
End of File
*/
