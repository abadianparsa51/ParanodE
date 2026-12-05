#include <cassert>
#include <cmath>
#include <cstring>
#include <cstdio>
#define __attribute__(value)
struct Driver
{
    const char *id;
    float (*read)();
    void (*drive)(bool, float);
    float minimumAction;
    float maximumAction;
    bool integerAction;
};
Driver drivers[] = {{"sensor", []()
                     { return 1.0f; }, nullptr, 0, 0, false},
                    {"motor", nullptr, [](bool, float) {}, 0, 100, false},
                    {"screen", nullptr, [](bool, float) {}, 0, 3, true}};
constexpr size_t driverCount = 3;
float readings[] = {2.5f, NAN, NAN};
#include "../engine/user-runtime.inc"
int main()
{
    assert(paosValue("sensor") == 2.5f && std::isnan(paosValue("motor")) && std::isnan(paosValue(nullptr)));
    assert(!paosSet("sensor", 1) && !paosSet("missing", 1) && !paosSet(nullptr, 1));
    assert(!paosSet("motor", NAN) && !paosSet("motor", 101) && !paosSet("motor", -1));
    assert(paosSet("motor", 50.5f) && userEnabled[1] && userValues[1] == 50.5f);
    assert(!paosSet("screen", 1.5f) && paosSet("screen", 2) && userValues[2] == 2);
    assert(paosRelease("motor") && !userEnabled[1]);
    assert(!paosRelease("sensor"));
    puts("User runtime production API: registered channels, finite/bounded/integer writes and release passed");
}
