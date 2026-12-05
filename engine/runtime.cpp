#include <Arduino.h>
#include <Preferences.h>
#include <Wire.h>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>
@INCLUDES @

    @DRIVERS @

    struct Driver
{
    const char *id;
    void (*init)();
    float (*read)();
    void (*drive)(bool, float);
    float (*status)();
    float minimumReading;
    float maximumReading;
    float minimumAction;
    float maximumAction;
    float maximumOffset;
    bool integerAction;
};

Driver drivers[] = {
    @DRIVER_TABLE @{nullptr, nullptr, nullptr, nullptr, nullptr, 0, 0, 0, 0, 0}};
constexpr size_t driverCount = sizeof(drivers) / sizeof(Driver) - 1;
constexpr size_t maxRules = 16;
constexpr size_t maxCommand = 3500;
const char *topology = "@TOPOLOGY@";
const char *sourceMode = "@SOURCE_MODE@";
const char *sourceIdentity = "@SOURCE_ID@";
const char *defaultConfig = "@CONFIG@";
constexpr int benchLedIndex = @BENCH_LED @;
unsigned long benchStart = 0;
bool benchActive = false;
uint32_t bootToken = 0;
bool testedBefore = false;

constexpr size_t maxTokens = 15, maxActions = 6;
struct Token
{
    uint8_t op, source;
    float threshold;
};
struct Expression
{
    Token tokens[maxTokens];
    uint8_t count;
};
struct Action
{
    uint8_t target;
    float value;
    unsigned start;
};
struct Rule
{
    Expression where, stop;
    Action actions[maxActions];
    uint8_t count, release;
    unsigned duration;
    bool active, waitForClear;
    uint64_t started, lastMatch;
};

Rule rules[maxRules];
size_t ruleCount = 0;
unsigned interval = 200;
char revision[17] = {};
Preferences preferences;
bool storageReady;
String activeConfig;
float readings[sizeof(drivers) / sizeof(Driver)];
@DISPLAY_FUNCTIONS @ float offsets[sizeof(drivers) / sizeof(Driver)] = {};
unsigned long lastSample;
unsigned long lastTelemetry;
char command[maxCommand];
size_t commandLength = 0;
bool overflow = false;

bool number(char *token, long &result, long low, long high)
{
    if (!token || !*token)
        return false;
    char *end;
    result = strtol(token, &end, 10);
    return !*end && result >= low && result <= high;
}

bool decimal(char *token, float &result)
{
    if (!token || !*token)
        return false;
    char *end;
    result = strtof(token, &end);
    return !*end && isfinite(result) && fabsf(result) <= 1000000;
}

bool comparison(Token &token, long op, char *&save)
{
    long source;
    float threshold;
    if (!number(strtok_r(nullptr, " ", &save), source, 0, long(driverCount) - 1) || !drivers[source].read ||
        !decimal(strtok_r(nullptr, " ", &save), threshold) ||
        threshold < drivers[source].minimumReading || threshold > drivers[source].maximumReading)
        return false;
    token = {uint8_t(op), uint8_t(source), threshold};
    return true;
}

bool expression(Expression &expr, char *&save, bool allowEmpty)
{
    long size;
    if (!number(strtok_r(nullptr, " ", &save), size, allowEmpty ? 0 : 1, maxTokens))
        return false;
    expr.count = size;
    int stack = 0;
    for (long i = 0; i < size; ++i)
    {
        long op;
        if (!number(strtok_r(nullptr, " ", &save), op, 0, 4))
            return false;
        if (op < 2)
        {
            if (!comparison(expr.tokens[i], op, save))
                return false;
            ++stack;
        }
        else
        {
            if (stack < (op == 4 ? 1 : 2))
                return false;
            expr.tokens[i].op = op;
            if (op != 4)
                --stack;
        }
    }
    return size == 0 || stack == 1;
}

bool action(Action &step, char *&save, bool scheduled)
{
    long target, delay = 0;
    float value;
    if (!number(strtok_r(nullptr, " ", &save), target, 0, long(driverCount) - 1) || !drivers[target].drive ||
        !decimal(strtok_r(nullptr, " ", &save), value) ||
        value < drivers[target].minimumAction || value > drivers[target].maximumAction ||
        (drivers[target].integerAction && value != floorf(value)) ||
        (scheduled && !number(strtok_r(nullptr, " ", &save), delay, 0, 600000)))
        return false;
    step = {uint8_t(target), value, unsigned(delay)};
    return true;
}

bool matches(const Expression &expr)
{
    // -1 represents an unavailable reading. NOT preserves it.
    int8_t stack[maxTokens];
    int size = 0;
    for (size_t i = 0; i < expr.count; ++i)
    {
        const auto &token = expr.tokens[i];
        if (token.op < 2)
        {
            const float value = readings[token.source];
            stack[size++] = !isfinite(value) ? -1 : token.op == 0 ? value < token.threshold
                                                                  : value >= token.threshold;
        }
        else if (token.op == 4)
        {
            if (stack[size - 1] >= 0)
                stack[size - 1] = !stack[size - 1];
        }
        else
        {
            const int8_t right = stack[--size], left = stack[size - 1];
            const int8_t decisive = token.op == 3;
            stack[size - 1] = left == decisive || right == decisive ? decisive : left < 0 || right < 0 ? -1
                                                                                                       : !decisive;
        }
    }
    return size == 1 && stack[0] == 1;
}

void advance(Rule &rule, unsigned long now)
{
    const bool match = matches(rule.where);
    if (rule.waitForClear && !match)
        rule.waitForClear = false;
    const bool blocked = rule.release == 3 && matches(rule.stop);
    if (rule.active)
    {
        const bool expired = rule.release == 2 && uint32_t(now - rule.started) >= rule.duration;
        if (expired || blocked || (!match && rule.release <= 1 && uint32_t(now - rule.lastMatch) >= rule.duration))
        {
            rule.active = false;
            rule.waitForClear = expired && match;
        }
    }
    if (!rule.active && match && !blocked && !rule.waitForClear)
    {
        rule.active = true;
        rule.started = now;
    }
    if (match)
        rule.lastMatch = now;
}

@SCENARIO_RUNTIME @

    bool
    loadConfig(const char *config, bool persist)
{
    static char buffer[maxCommand];
    if (strlen(config) >= sizeof(buffer))
        return false;
    strcpy(buffer, config);
    char *save;
    char *header = strtok_r(buffer, " ", &save);
    if (!header || strcmp(header, "CONFIG"))
        return false;
    char *id = strtok_r(nullptr, " ", &save);
    char *nextRevision = strtok_r(nullptr, " ", &save);
    char *intervalToken = strtok_r(nullptr, " ", &save);
    const bool v3 = intervalToken && !strcmp(intervalToken, "V3");
    const bool v2 = v3 || (intervalToken && !strcmp(intervalToken, "V2"));
    if (v2)
        intervalToken = strtok_r(nullptr, " ", &save);
    long nextInterval, nextCount;
    if (!id || strcmp(id, topology) || !nextRevision || strlen(nextRevision) != 16 ||
        strspn(nextRevision, "0123456789abcdef") != 16 ||
        !number(intervalToken, nextInterval, 80, 5000) ||
        !number(strtok_r(nullptr, " ", &save), nextCount, 0, maxRules))
        return false;

    static Rule next[maxRules];
    std::unique_ptr<ScenarioRuntime[]> nextRuntime;
    if (v3 && nextCount)
    {
        nextRuntime.reset(new (std::nothrow) ScenarioRuntime[nextCount]());
        if (!nextRuntime)
            return false; // Preserve the installed configuration on memory pressure.
    }
    memset(next, 0, sizeof(next));

    for (long i = 0; i < nextCount; ++i)
    {
        auto &rule = next[i];
        long duration;
        if (v2)
        {
            long count, mode;
            if (!expression(rule.where, save, v3) ||
                !number(strtok_r(nullptr, " ", &save), count, v3 ? 0 : 1, maxActions))
                return false;
            rule.count = count;
            for (long j = 0; j < count; ++j)
                if (!action(rule.actions[j], save, true))
                    return false;
            if (!number(strtok_r(nullptr, " ", &save), mode, 0, 3) ||
                !number(strtok_r(nullptr, " ", &save), duration, 0, 600000) ||
                !expression(rule.stop, save, mode != 3) ||
                ((mode == 0 || mode == 3) && duration) || (mode == 2 && !duration) ||
                (mode != 3 && rule.stop.count))
                return false;
            rule.release = mode;
        }
        else
        {
            long source, op;
            float threshold;
            if (!number(strtok_r(nullptr, " ", &save), source, 0, long(driverCount) - 1) || !drivers[source].read ||
                !number(strtok_r(nullptr, " ", &save), op, 0, 1) ||
                !decimal(strtok_r(nullptr, " ", &save), threshold) ||
                threshold < drivers[source].minimumReading || threshold > drivers[source].maximumReading ||
                !action(rule.actions[0], save, false) ||
                !number(strtok_r(nullptr, " ", &save), duration, 0, 600000))
                return false;
            rule.where.tokens[0] = {uint8_t(op), uint8_t(source), threshold};
            rule.where.count = rule.count = rule.release = 1;
        }
        rule.duration = duration;
        if (v3 && !parseScenarioRuntime(nextRuntime[i], save, rule))
            return false;
        if (v3)
        {
            for (long prior = 0; prior < i; ++prior)
            {
                if (nextRuntime[prior].visual == nextRuntime[i].visual)
                    return false;
                for (size_t a = 0; a < rule.count; ++a)
                    for (size_t b = 0; b < next[prior].count; ++b)
                        if (rule.actions[a].target == next[prior].actions[b].target &&
                            nextRuntime[i].policy != nextRuntime[prior].policy)
                            return false;
            }
        }
    }
    float nextOffsets[sizeof(drivers) / sizeof(Driver)] = {};
    std::unique_ptr<ScenarioTransition[]> nextTransitions;
    char *extension = strtok_r(nullptr, " ", &save);
    if (extension && !strcmp(extension, "FSM"))
    {
        if (!v3 || !parseTransitions(save, nextRuntime.get(), nextCount, nextTransitions))
            return false;
        extension = strtok_r(nullptr, " ", &save);
    }
    for (long i = 0; v3 && i < nextCount; ++i)
        if (!next[i].count && !nextRuntime[i].effectCount && !nextRuntime[i].transitionCount)
            return false;
    if (extension)
    {
        long count;
        if (strcmp(extension, "CAL") || !number(strtok_r(nullptr, " ", &save), count, 1, driverCount))
            return false;
        for (long i = 0; i < count; ++i)
        {
            long sensor;
            float offset;
            if (!number(strtok_r(nullptr, " ", &save), sensor, 0, long(driverCount) - 1) ||
                !drivers[sensor].read || nextOffsets[sensor] ||
                !decimal(strtok_r(nullptr, " ", &save), offset) || offset == 0 ||
                fabsf(offset) > drivers[sensor].maximumOffset)
                return false;
            nextOffsets[sensor] = offset;
        }
        if (strtok_r(nullptr, " ", &save))
            return false;
    }
    if (persist && !strcmp(revision, nextRevision))
        return activeConfig == config;
    if (persist)
    {
        if (!storageReady || preferences.putString("config", config) != strlen(config))
            return false;
    }
    memcpy(rules, next, sizeof(Rule) * nextCount);
    scenarioRuntime = std::move(nextRuntime);
    scenarioTransitions = std::move(nextTransitions);
    scenarioV3 = v3;
    scenarioClock = uint32_t(millis());
    scenarioElapsed = 0;
    if (v3)
        lastSample = scenarioClock;
    memset(scenarioEnabled, 0, sizeof(scenarioEnabled));
    memset(scenarioValues, 0, sizeof(scenarioValues));
    scenarioFaults = 0;
    memcpy(offsets, nextOffsets, sizeof(offsets));
    interval = nextInterval;
    ruleCount = nextCount;
    strcpy(revision, nextRevision);
    activeConfig = config;
    return true;
}

void ready()
{
    Serial.printf("SOURCE %s %s\n", sourceMode, sourceIdentity);
    Serial.printf("READY %s %s\n", topology, revision);
}

void identify()
{
    Serial.printf("DEVICE %012llx\n", static_cast<unsigned long long>(ESP.getEfuseMac()) & 0xffffffffffffULL);
}

bool benchPulse(const char *line)
{
    if (benchLedIndex < 0)
        return false;
    char expected[48];
    snprintf(expected, sizeof(expected), "BENCH %s %s ", topology, revision);
    if (strncmp(line, expected, strlen(expected)))
        return false;
    const char *nonce = line + strlen(expected);
    if (strlen(nonce) != 8 || strspn(nonce, "0123456789abcdef") != 8)
        return false;
    const auto now = millis();
    if (benchActive || (testedBefore && now - benchStart < 3000) || drivers[benchLedIndex].status() != 0)
    {
        Serial.printf("BENCH-REJECT %s\n", nonce);
        return true;
    }
    benchStart = now;
    benchActive = testedBefore = true;
    drivers[benchLedIndex].drive(true, 1);
    Serial.printf("BENCH-ACK %s\n", nonce);
    return true;
}

@RESET_FUNCTIONS @

    void
    readSerial()
{
    while (Serial.available())
    {
        char byte = Serial.read();
        if (byte == '\r')
            continue;
        if (byte != '\n')
        {
            if (commandLength + 1 < sizeof(command))
                command[commandLength++] = byte;
            else
                overflow = true;
            continue;
        }
        command[commandLength] = 0;
        if (!overflow && !strcmp(command, "HELLO"))
            ready();
        else if (!overflow && !strcmp(command, "WHO"))
            identify();
        else if (!overflow && !strcmp(command, "SOURCE"))
            Serial.printf("SOURCE %s %s\n", sourceMode, sourceIdentity);
        else if (!overflow && !strcmp(command, "BOOT"))
            Serial.printf("BOOT %08lx\n", static_cast<unsigned long>(bootToken));
        else if (!overflow && resetRuntime(command))
        {
        }
        else if (!overflow && benchPulse(command))
        {
        }
        else if (!overflow && scenarioEventCommand(command))
        {
        }
        else if (!overflow && loadConfig(command, true))
            Serial.printf("ACK %s\n", revision);
        else
            Serial.println("ERROR invalid or unsaved configuration");
        commandLength = 0;
        overflow = false;
    }
}

@USER_API @

    void
    setup()
{
    Serial.begin(115200);
    bootToken = esp_random();
    for (size_t i = 0; i < driverCount; ++i)
    {
        if (drivers[i].init)
            drivers[i].init();
        readings[i] = NAN;
    }
    storageReady = preferences.begin("paos", false);
    loadConfig(defaultConfig, false);
    if (storageReady)
    {
        String saved = preferences.getString("config", "");
        if (!saved.isEmpty())
            loadConfig(saved.c_str(), false);
    }
    ready();
    @USER_SETUP @
}

void loop()
{
    readSerial();
    unsigned long now = millis();
    bool enabled[sizeof(drivers) / sizeof(Driver)] = {};
    float values[sizeof(drivers) / sizeof(Driver)] = {};
    if (now - lastSample >= interval)
    {
        lastSample = now;
        for (size_t i = 0; i < driverCount; ++i)
        {
            if (!drivers[i].read)
                continue;
            float reading = drivers[i].read();
            readings[i] = offsets[i] && isfinite(reading)
                              ? constrain(reading + offsets[i], drivers[i].minimumReading, drivers[i].maximumReading)
                              : reading;
        }
        if (scenarioV3)
            sampleScenario(uint32_t(now));
        else
            for (size_t i = 0; i < ruleCount; ++i)
                advance(rules[i], now);
    }
    if (scenarioV3)
    {
        memcpy(enabled, scenarioEnabled, sizeof(enabled));
        memcpy(values, scenarioValues, sizeof(values));
    }
    for (size_t i = 0; !scenarioV3 && i < ruleCount; ++i)
    {
        Rule &rule = rules[i];
        if (!rule.active)
            continue;
        for (size_t j = rule.count; j > 0; --j)
        {
            const auto &step = rule.actions[j - 1];
            if (!enabled[step.target] && uint32_t(lastSample - rule.started) >= step.start)
            {
                enabled[step.target] = true;
                values[step.target] = step.value;
            }
        }
    }
    if (benchActive && now - benchStart >= 500)
        benchActive = false;
    if (benchLedIndex >= 0 && benchActive)
    {
        enabled[benchLedIndex] = true;
        values[benchLedIndex] = 1;
    }
    @USER_OUTPUTS @ for (size_t i = 0; i < driverCount; ++i) if (drivers[i].drive) drivers[i].drive(enabled[i], values[i]);
    @DISPLAY_UPDATE @ if (now - lastTelemetry >= 750)
    {
        lastTelemetry = now;
        if (scenarioV3 && scenarioFaults)
            Serial.printf("SCENARIO-FAULT %lu\n", static_cast<unsigned long>(scenarioFaults));
        @GPS_TELEMETRY @ for (size_t i = 0; i < driverCount; ++i)
        {
            if (!drivers[i].status && !drivers[i].read)
                continue;
            float value = drivers[i].status ? drivers[i].status() : readings[i];
            if (isfinite(value))
                Serial.printf("VALUE %s %.3f\n", drivers[i].id, value);
            else
                Serial.printf("VALUE %s NA\n", drivers[i].id);
        }
    }
    delay(2);
    @USER_LOOP @
}
