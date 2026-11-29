#ifndef CCSDS_COMMUNICATION_H
#define CCSDS_COMMUNICATION_H

#include "FreeRTOS.h"
#include "task.h"
#include "tcpip/tcpip.h"
#include "tcpip/udp.h"

#include <array>
#include <cstddef>
#include <cstdint>

namespace Application {

inline constexpr char hostIpAddress[] = "192.168.1.1";
inline constexpr uint16_t transmitUdpPort = 10000U;
inline constexpr uint16_t commandUdpPort = 10001U;

class CCSDSCommunication final {
public:
    [[nodiscard]] bool start();

private:
    static constexpr size_t maximumPacketSize = 40U;
    static constexpr TickType_t transmitPeriodTicks = pdMS_TO_TICKS(50U);
    static constexpr TickType_t spoofingDetectionDelayTicks = pdMS_TO_TICKS(10000U);
    static constexpr uint16_t applicationProcessId = 0x350U;
    static constexpr configSTACK_DEPTH_TYPE taskStackDepth = 512U;
    static constexpr UBaseType_t taskPriority = tskIDLE_PRIORITY + 1U;

    struct Packet final {
        std::array<uint8_t, maximumPacketSize> bytes{};
        size_t length = 0U;
    };

    static void taskEntry(void* context);
    void run();
    [[nodiscard]] bool isNetworkReady() const;
    [[nodiscard]] bool openTransmitSocket();
    [[nodiscard]] bool openCommandSocket();
    void closeSockets();
    void processCommand();
    [[nodiscard]] bool transmitPacket(TickType_t elapsedTicks);
    [[nodiscard]] Packet makePacket(TickType_t elapsedTicks) const;

    UDP_SOCKET transmitSocket = INVALID_UDP_SOCKET;
    UDP_SOCKET commandSocket = INVALID_UDP_SOCKET;
    IP_MULTI_ADDRESS remoteAddress{};
    uint16_t sequenceCount = 0U;
    uint16_t lastCommandSequence = 0U;
    uint8_t lastCommandStatus = 0U;
};

} // namespace Application

#endif
