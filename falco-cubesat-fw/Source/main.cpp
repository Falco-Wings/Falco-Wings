
#include "CCSDSCommunication.h"

extern "C" void app_main()
{
    static Application::CCSDSCommunication communication;
    static_cast<void>(communication.start());
}
