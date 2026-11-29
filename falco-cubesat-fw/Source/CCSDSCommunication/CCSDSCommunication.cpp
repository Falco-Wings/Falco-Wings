#include "CCSDSCommunication.h"

#include "tcpip/tcpip_helpers.h"

namespace {

constexpr uint16_t crc16Ccitt(const uint8_t* const data, const size_t size)
{
    uint16_t crc = 0xFFFFU;
    for (size_t byteIndex = 0U; byteIndex < size; ++byteIndex)
    {
        crc ^= static_cast<uint16_t>(data[byteIndex]) << 8U;
        for (uint8_t bitIndex = 0U; bitIndex < 8U; ++bitIndex)
        {
            crc = (crc & 0x8000U) != 0U
                      ? static_cast<uint16_t>((crc << 1U) ^ 0x1021U)
                      : static_cast<uint16_t>(crc << 1U);
        }
    }
    return crc;
}

constexpr uint8_t crcCheckData[] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
static_assert(crc16Ccitt(crcCheckData, sizeof(crcCheckData)) == 0x29B1U);

template <size_t size>
void storeBigEndian16(std::array<uint8_t, size>& packet, const size_t offset,
                      const uint16_t value)
{
    packet[offset] = static_cast<uint8_t>(value >> 8U);
    packet[offset + 1U] = static_cast<uint8_t>(value);
}

template <size_t size>
void storeBigEndian32(std::array<uint8_t, size>& packet, const size_t offset,
                      const uint32_t value)
{
    packet[offset] = static_cast<uint8_t>(value >> 24U);
    packet[offset + 1U] = static_cast<uint8_t>(value >> 16U);
    packet[offset + 2U] = static_cast<uint8_t>(value >> 8U);
    packet[offset + 3U] = static_cast<uint8_t>(value);
}

constexpr uint16_t loadBigEndian16(const uint8_t* const data)
{
    return static_cast<uint16_t>((static_cast<uint16_t>(data[0U]) << 8U) | data[1U]);
}

constexpr uint8_t formatVersion = 2U;
constexpr uint8_t spoofingReportMessageType = 1U;
constexpr uint16_t spoofingDetectedFlag = 1U;
constexpr int32_t longitudeMinimumDegreesE7 = 56181070;
constexpr int32_t latitudeMinimumDegreesE7 = 548300130;
constexpr int32_t longitudeMaximumDegreesE7 = 56460530;
constexpr int32_t latitudeMaximumDegreesE7 = 548461070;
constexpr uint8_t simulatedUntrustedGalileoPrn = 11U; // Galileo E11.
constexpr uint8_t galileoE1SignalMask = 1U;
constexpr uint8_t suspectedSpoofingReason = 1U;
constexpr uint8_t simulatedConfidencePercent = 95U;

constexpr uint16_t trustCommandApplicationProcessId = 0x351U;
constexpr uint16_t trustCommandPacketId = 0x1000U | trustCommandApplicationProcessId;
constexpr uint8_t trustCommandVersion = 1U;
constexpr uint8_t loadGalileoTrustCommandId = 1U;
constexpr size_t trustValueSize = 32U;
constexpr size_t trustCommandPacketSize = 106U;
constexpr size_t trustMerkleRootOffset = 8U;
constexpr size_t trustPublicKeyOffset = 40U;
constexpr size_t trustProofOffset = 72U;
constexpr uint8_t commandStatusAccepted = 1U;
constexpr uint8_t commandStatusProofFailed = 2U;

constexpr size_t primaryHeaderSize = 6U;
constexpr size_t fixedApplicationDataSize = 28U;
constexpr size_t satelliteRecordSize = 4U;
constexpr size_t packetCrcSize = 2U;

bool hasExpectedTrustValues(const std::array<uint8_t, trustCommandPacketSize>& command)
{
    for (size_t index = 0U; index < trustValueSize; ++index)
    {
        if (command[trustMerkleRootOffset + index] != static_cast<uint8_t>(index) ||
            command[trustPublicKeyOffset + index] != static_cast<uint8_t>(0x20U + index) ||
            command[trustProofOffset + index] != static_cast<uint8_t>(0x40U + index))
        {
            return false;
        }
    }
    return true;
}

} // namespace

bool Application::CCSDSCommunication::start()
{
    return xTaskCreate(taskEntry, "CCSDS", taskStackDepth, this, taskPriority, nullptr) == pdPASS;
}

void Application::CCSDSCommunication::taskEntry(void* const context)
{
    static_cast<CCSDSCommunication*>(context)->run();
}

void Application::CCSDSCommunication::run()
{
    TickType_t lastWakeTime = xTaskGetTickCount();
    const TickType_t emulatorStartTime = lastWakeTime;

    while (true)
    {
        if (!isNetworkReady())
        {
            closeSockets();
        }
        else
        {
            if (commandSocket != INVALID_UDP_SOCKET || openCommandSocket())
            {
                processCommand();
            }

            if ((transmitSocket != INVALID_UDP_SOCKET || openTransmitSocket()) &&
                !transmitPacket(xTaskGetTickCount() - emulatorStartTime))
            {
                UDP_SOCKET_INFO socketInfo{};
                if (!TCPIP_UDP_SocketInfoGet(transmitSocket, &socketInfo))
                {
                    closeSockets();
                }
            }
        }

        vTaskDelayUntil(&lastWakeTime, transmitPeriodTicks);
    }
}

bool Application::CCSDSCommunication::isNetworkReady() const
{
    const int32_t networkCount = TCPIP_STACK_NumberOfNetworksGet();
    for (int32_t networkIndex = 0; networkIndex < networkCount; ++networkIndex)
    {
        const TCPIP_NET_HANDLE network = TCPIP_STACK_IndexToNet(networkIndex);
        if (network != nullptr && TCPIP_STACK_NetIsReady(network))
        {
            return true;
        }
    }
    return false;
}

bool Application::CCSDSCommunication::openTransmitSocket()
{
    if (!TCPIP_Helper_StringToIPAddress(hostIpAddress, &remoteAddress.v4Add))
    {
        return false;
    }

    transmitSocket = TCPIP_UDP_ClientOpen(IP_ADDRESS_TYPE_IPV4, transmitUdpPort, &remoteAddress);
    return transmitSocket != INVALID_UDP_SOCKET;
}

bool Application::CCSDSCommunication::openCommandSocket()
{
    commandSocket = TCPIP_UDP_ServerOpen(IP_ADDRESS_TYPE_IPV4, commandUdpPort, nullptr);
    return commandSocket != INVALID_UDP_SOCKET;
}

void Application::CCSDSCommunication::closeSockets()
{
    if (transmitSocket != INVALID_UDP_SOCKET)
    {
        TCPIP_UDP_Close(transmitSocket);
        transmitSocket = INVALID_UDP_SOCKET;
    }
    if (commandSocket != INVALID_UDP_SOCKET)
    {
        TCPIP_UDP_Close(commandSocket);
        commandSocket = INVALID_UDP_SOCKET;
    }
}

void Application::CCSDSCommunication::processCommand()
{
    const uint16_t availableBytes = TCPIP_UDP_GetIsReady(commandSocket);
    if (availableBytes == 0U)
    {
        return;
    }

    std::array<uint8_t, trustCommandPacketSize> command{};
    const uint16_t bytesRead = availableBytes == command.size()
                                   ? TCPIP_UDP_ArrayGet(commandSocket, command.data(), command.size())
                                   : 0U;
    static_cast<void>(TCPIP_UDP_Discard(commandSocket));

    if (bytesRead != command.size() ||
        loadBigEndian16(command.data()) != trustCommandPacketId ||
        (loadBigEndian16(command.data() + 2U) >> 14U) != 0b11U ||
        loadBigEndian16(command.data() + 4U) + primaryHeaderSize + 1U != command.size() ||
        command[6U] != trustCommandVersion ||
        command[7U] != loadGalileoTrustCommandId)
    {
        return;
    }

    const uint16_t receivedCrc = loadBigEndian16(command.data() + command.size() - packetCrcSize);
    const uint16_t calculatedCrc = crc16Ccitt(command.data(), command.size() - packetCrcSize);
    if (receivedCrc != calculatedCrc)
    {
        return;
    }

    lastCommandSequence = static_cast<uint16_t>(loadBigEndian16(command.data() + 2U) & 0x3FFFU);
    lastCommandStatus = hasExpectedTrustValues(command)
                            ? commandStatusAccepted
                            : commandStatusProofFailed;
}

Application::CCSDSCommunication::Packet
Application::CCSDSCommunication::makePacket(const TickType_t elapsedTicks) const
{
    Packet packet{};
    const bool spoofingDetected = elapsedTicks >= spoofingDetectionDelayTicks;
    const size_t satelliteDataSize = spoofingDetected ? satelliteRecordSize : 0U;
    const size_t dataFieldSize = fixedApplicationDataSize + satelliteDataSize + packetCrcSize;
    packet.length = primaryHeaderSize + dataFieldSize;

    // CCSDS primary header: telemetry, no secondary header, APID 0x350.
    storeBigEndian16(packet.bytes, 0U, applicationProcessId);
    // Unsegmented packet followed by the 14-bit packet sequence count.
    storeBigEndian16(packet.bytes, 2U, static_cast<uint16_t>(0xC000U | sequenceCount));
    // The CCSDS packet length is the number of data-field octets minus one.
    storeBigEndian16(packet.bytes, 4U, static_cast<uint16_t>(dataFieldSize - 1U));

    // Mission-defined spoofing report. Coordinates are signed degrees * 10^7.
    packet.bytes[6U] = formatVersion;
    packet.bytes[7U] = spoofingReportMessageType;
    storeBigEndian16(packet.bytes, 8U, spoofingDetected ? spoofingDetectedFlag : 0U);
    storeBigEndian32(packet.bytes, 10U, static_cast<uint32_t>(pdTICKS_TO_MS(elapsedTicks)));
    storeBigEndian32(packet.bytes, 14U, static_cast<uint32_t>(longitudeMinimumDegreesE7));
    storeBigEndian32(packet.bytes, 18U, static_cast<uint32_t>(latitudeMinimumDegreesE7));
    storeBigEndian32(packet.bytes, 22U, static_cast<uint32_t>(longitudeMaximumDegreesE7));
    storeBigEndian32(packet.bytes, 26U, static_cast<uint32_t>(latitudeMaximumDegreesE7));
    packet.bytes[30U] = lastCommandStatus;
    storeBigEndian16(packet.bytes, 31U, lastCommandSequence);
    packet.bytes[33U] = spoofingDetected ? 1U : 0U;

    if (spoofingDetected)
    {
        packet.bytes[34U] = simulatedUntrustedGalileoPrn;
        packet.bytes[35U] = galileoE1SignalMask;
        packet.bytes[36U] = suspectedSpoofingReason;
        packet.bytes[37U] = simulatedConfidencePercent;
    }

    const size_t crcOffset = packet.length - packetCrcSize;
    const uint16_t crc = crc16Ccitt(packet.bytes.data(), crcOffset);
    storeBigEndian16(packet.bytes, crcOffset, crc);
    return packet;
}

bool Application::CCSDSCommunication::transmitPacket(const TickType_t elapsedTicks)
{
    const Packet packet = makePacket(elapsedTicks);
    if (TCPIP_UDP_PutIsReady(transmitSocket) < packet.length)
    {
        return false;
    }

    const uint16_t bytesWritten =
        TCPIP_UDP_ArrayPut(transmitSocket, packet.bytes.data(), packet.length);
    const bool transmitted = bytesWritten == packet.length &&
                             TCPIP_UDP_Flush(transmitSocket) == packet.length;
    if (!transmitted)
    {
        static_cast<void>(TCPIP_UDP_TxOffsetSet(transmitSocket, 0U, false));
        return false;
    }

    sequenceCount = static_cast<uint16_t>((sequenceCount + 1U) & 0x3FFFU);
    return true;
}
