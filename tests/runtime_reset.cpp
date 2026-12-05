#include <cassert>
#include <cstring>
#include <cstdio>
#include <cstdarg>
#include <string>
const char *topology = "123456789abcdef0", *revision = "fedcba9876543210";
bool benchActive = false;
bool stopped = false;
struct
{
    void (*drive)(bool, float);
} drivers[] = {{[](bool enabled, float value)
                {assert(!enabled && value==0);stopped=true; }},
               {nullptr}};
constexpr size_t driverCount = 2;
struct
{
    std::string output;
    bool flushed = false;
    void printf(const char *format, ...)
    {
        char buffer[256];
        va_list args;
        va_start(args, format);
        vsnprintf(buffer, sizeof(buffer), format, args);
        va_end(args);
        output += buffer;
    }
    void flush() { flushed = true; }
} Serial;
struct
{
    int reboots = 0;
    void restart()
    {
        assert(Serial.flushed && stopped);
        ++reboots;
    }
} ESP;
#include "../engine/runtime-reset.inc"
int main()
{
    assert(!resetRuntime("RESET 0000000000000000 fedcba9876543210 1234abcd"));
    assert(!resetRuntime("RESET 123456789abcdef0 0000000000000000 1234abcd"));
    assert(!resetRuntime("RESET 123456789abcdef0 fedcba9876543210 z234abcd"));
    assert(!resetRuntime("RESET 123456789abcdef0 fedcba9876543210 1234abcd extra"));
    benchActive = true;
    assert(resetRuntime("RESET 123456789abcdef0 fedcba9876543210 1234abcd"));
    assert(ESP.reboots == 0 && !stopped && Serial.output == "RESET-REJECT 1234abcd\n");
    benchActive = false;
    Serial.output.clear();
    assert(resetRuntime("RESET 123456789abcdef0 fedcba9876543210 1234abcd"));
    assert(ESP.reboots == 1 && Serial.output == "RESET-ACK 1234abcd\n");
    puts("Runtime reset: matching topology/revision/nonce, bench exclusion, output stop and flushed acknowledgment passed");
}
