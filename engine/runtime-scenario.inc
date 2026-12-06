// V3 extends the existing Rule/Expression and serial configuration contracts.
// Functions are typed/inlined by the compiler. Sampling allocates no heap memory.
struct ValueToken { uint8_t op, source; float value; };
struct ValueExpression { ValueToken tokens[15]; uint8_t count; };
struct ScenarioRegister { float value, low, high; uint8_t type; bool readonly; };
struct ScenarioEvent {
    ValueExpression expression;
    float low, high;
    uint32_t debounce;
    uint64_t since;
    uint8_t edge;
    bool external, raw, stable, candidate, injected;
};
struct ScenarioEffect { ValueExpression expression; uint32_t delay; uint8_t target; bool fired; };
struct ScenarioTransition { ValueExpression guard; uint8_t target, from, to; };
struct ScenarioRuntime {
    ScenarioRegister registers[16];
    ScenarioEvent events[8];
    ScenarioEffect effects[8];
    ValueExpression when, values[maxActions];
    uint32_t timeout, start, end, every;
    int64_t lastSlot;
    int16_t priority;
    int8_t trigger;
    uint8_t visual, policy, registerCount, eventCount, effectCount;
    uint8_t transitionStart, transitionCount;
};
std::unique_ptr<ScenarioRuntime[]> scenarioRuntime;
std::unique_ptr<ScenarioTransition[]> scenarioTransitions;
bool scenarioV3 = false;
uint32_t scenarioClock = 0;
uint64_t scenarioElapsed = 0;
bool scenarioEnabled[sizeof(drivers) / sizeof(Driver)] = {};
float scenarioValues[sizeof(drivers) / sizeof(Driver)] = {};
uint32_t scenarioFaults = 0;

int registerType(const ScenarioRuntime &rt, unsigned index) {
    return rt.registers[index].type == 2 ? 2 + index : rt.registers[index].type;
}

bool valueExpression(ValueExpression &expr, char *&save, const ScenarioRuntime &rt,
                     bool empty, int expected, bool allowEvents = true) {
    long count;
    if (!number(strtok_r(nullptr, " ", &save), count, empty ? 0 : 1, 15)) return false;
    expr.count = count;
    int types[15], size = 0;
    for (long i = 0; i < count; ++i) {
        long op, source;
        float value;
        if (!number(strtok_r(nullptr, " ", &save), op, 5, 27) ||
            !number(strtok_r(nullptr, " ", &save), source, 0, 255) ||
            !decimal(strtok_r(nullptr, " ", &save), value)) return false;
        expr.tokens[i] = {uint8_t(op), uint8_t(source), value};
        if (op == 5) {
            if (source > 1 && (source - 2 >= rt.registerCount || rt.registers[source - 2].type != 2)) return false;
            if (source == 1 && value != 0 && value != 1) return false;
            if (source > 1 && (value < 0 || value > rt.registers[source - 2].high || value != floorf(value))) return false;
            types[size++] = source;
        } else if (op == 6) {
            if (source >= driverCount || !drivers[source].read || value) return false;
            types[size++] = 0;
        } else if (op == 7) {
            if (source >= rt.registerCount || value) return false;
            types[size++] = registerType(rt, source);
        } else if (op == 8) {
            if (!allowEvents || source >= rt.eventCount || value) return false;
            types[size++] = 1;
        } else {
            bool unary = op == 16 || op == 17 || op == 26;
            if (source || value || size < (unary ? 1 : 2)) return false;
            int right = types[--size], left = unary ? right : types[--size];
            int operand = op >= 24 ? 1 : 0;
            if (op == 20 || op == 21) { if (left != right) return false; }
            else if (left != operand || right != operand) return false;
            types[size++] = op >= 18 ? 1 : 0;
        }
    }
    return !count || (size == 1 && (expected < 0 || types[0] == expected));
}

bool parseScenarioRuntime(ScenarioRuntime &rt, char *&save, const Rule &rule) {
    long visual, priority, policy, timeout, start, end, every, trigger, count;
    if (!number(strtok_r(nullptr, " ", &save), visual, 1, 16) ||
        !number(strtok_r(nullptr, " ", &save), priority, -128, 127) ||
        !number(strtok_r(nullptr, " ", &save), policy, 0, 4) ||
        !number(strtok_r(nullptr, " ", &save), timeout, 0, 600000) ||
        !number(strtok_r(nullptr, " ", &save), start, 0, 600000) ||
        !number(strtok_r(nullptr, " ", &save), end, 0, 600000) || (end && end < start) ||
        !number(strtok_r(nullptr, " ", &save), every, 0, 600000) ||
        !number(strtok_r(nullptr, " ", &save), trigger, -1, 7) ||
        !number(strtok_r(nullptr, " ", &save), count, 0, 16)) return false;
    rt.visual = visual; rt.priority = priority; rt.policy = policy; rt.timeout = timeout;
    rt.start = start; rt.end = end; rt.every = every; rt.trigger = trigger; rt.lastSlot = -1;
    rt.registerCount = count;
    for (long i = 0; i < count; ++i) {
        auto &reg = rt.registers[i];
        long type, readonly;
        if (!number(strtok_r(nullptr, " ", &save), type, 0, 2) ||
            !decimal(strtok_r(nullptr, " ", &save), reg.value) ||
            !decimal(strtok_r(nullptr, " ", &save), reg.low) ||
            !decimal(strtok_r(nullptr, " ", &save), reg.high) ||
            !number(strtok_r(nullptr, " ", &save), readonly, 0, 1) ||
            reg.value < reg.low || reg.value > reg.high ||
            (type && (reg.low != 0 || reg.high > (type == 1 ? 1 : 15) || reg.high != floorf(reg.high) || reg.value != floorf(reg.value)))) return false;
        reg.type = type; reg.readonly = readonly;
    }
    if (!number(strtok_r(nullptr, " ", &save), count, 0, 8) || trigger >= count) return false;
    rt.eventCount = count;
    for (long i = 0; i < count; ++i) {
        auto &event = rt.events[i];
        long edge, debounce, external;
        if (!number(strtok_r(nullptr, " ", &save), edge, 0, 3) ||
            !number(strtok_r(nullptr, " ", &save), debounce, 0, 600000) ||
            !decimal(strtok_r(nullptr, " ", &save), event.low) ||
            !decimal(strtok_r(nullptr, " ", &save), event.high) || event.low > event.high ||
            !number(strtok_r(nullptr, " ", &save), external, 0, 1)) return false;
        event.edge = edge; event.debounce = debounce; event.external = external;
        if (!valueExpression(event.expression, save, rt, external, -1, false) ||
            (external && (event.expression.count || debounce)) || (!external && !event.expression.count)) return false;
    }
    if (!valueExpression(rt.when, save, rt, true, 1) ||
        !number(strtok_r(nullptr, " ", &save), count, 0, 8)) return false;
    rt.effectCount = count;
    for (long i = 0; i < count; ++i) {
        auto &effect = rt.effects[i];
        long target, delay;
        if (!number(strtok_r(nullptr, " ", &save), target, 0, rt.registerCount - 1) ||
            rt.registers[target].readonly ||
            !number(strtok_r(nullptr, " ", &save), delay, 0, 600000) ||
            !valueExpression(effect.expression, save, rt, false, registerType(rt, target))) return false;
        effect.target = target; effect.delay = delay;
    }
    for (size_t i = 0; i < rule.count; ++i)
        if (!valueExpression(rt.values[i], save, rt, true, 0)) return false;
    return true;
}

bool parseTransitions(char *&save, ScenarioRuntime *runtime, long ruleTotal,
                      std::unique_ptr<ScenarioTransition[]> &transitions) {
    long total;
    if (!number(strtok_r(nullptr, " ", &save), total, 1, 64)) return false;
    transitions.reset(new (std::nothrow) ScenarioTransition[total]());
    if (!transitions) return false;
    long used = 0;
    for (long i = 0; i < ruleTotal; ++i) {
        auto &rt = runtime[i];
        long count;
        if (!number(strtok_r(nullptr, " ", &save), count, 0, 16) || used + count > total) return false;
        rt.transitionStart = used;
        rt.transitionCount = count;
        for (long j = 0; j < count; ++j) {
            long target, from, to;
            if (!number(strtok_r(nullptr, " ", &save), target, 0, rt.registerCount - 1)) return false;
            const auto &reg = rt.registers[target];
            if (reg.type != 2 || reg.readonly ||
                !number(strtok_r(nullptr, " ", &save), from, 0, long(reg.high)) ||
                !number(strtok_r(nullptr, " ", &save), to, 0, long(reg.high))) return false;
            for (size_t e = 0; e < rt.effectCount; ++e)
                if (rt.effects[e].target == target) return false;
            auto &step = transitions[used++];
            if (!valueExpression(step.guard, save, rt, true, 1)) return false;
            step.target = target;
            step.from = from;
            step.to = to;
        }
    }
    return used == total;
}

float scenarioValue(const ValueExpression &expr, const ScenarioRuntime &rt, const bool *events) {
    float stack[15]; int size = 0;
    for (uint8_t i = 0; i < expr.count; ++i) {
        const auto &token = expr.tokens[i];
        unsigned op = token.op;
        if (op == 5) stack[size++] = token.value;
        else if (op == 6) stack[size++] = readings[token.source];
        else if (op == 7) stack[size++] = rt.registers[token.source].value;
        else if (op == 8) stack[size++] = events[token.source] ? 1 : 0;
        else if (op == 16 || op == 17 || op == 26) {
            float &a = stack[size - 1];
            if (isfinite(a)) a = op == 16 ? -a : op == 17 ? fabsf(a) : !a;
        } else {
            const float b = stack[--size], a = stack[--size];
            float value = NAN;
            if (op == 24 || op == 25) {
                const float decisive = op == 25;
                value = a == decisive || b == decisive ? decisive :
                    !isfinite(a) || !isfinite(b) ? NAN : 1 - decisive;
            } else if (isfinite(a) && isfinite(b)) {
                switch (op) {
                    case 9: value = a + b; break; case 10: value = a - b; break;
                    case 11: value = a * b; break; case 12: value = b == 0 ? NAN : a / b; break;
                    case 13: value = b == 0 ? NAN : fmodf(a, b); break;
                    case 14: value = a < b ? a : b; break; case 15: value = a > b ? a : b; break;
                    case 18: value = a < b; break; case 19: value = a <= b; break;
                    case 20: value = a == b; break; case 21: value = a != b; break;
                    case 22: value = a > b; break; case 23: value = a >= b; break;
                    case 27: value = bool(a) != bool(b); break;
                }
            }
            stack[size++] = value;
        }
        if (isfinite(stack[size - 1]) && fabsf(stack[size - 1]) > 1000000) stack[size - 1] = NAN;
    }
    return size ? stack[0] : 1;
}

// Samples all rules in priority order, retaining the existing release state machine.
void sampleScenario(uint32_t now) {
    // Accumulate modular millis() deltas so a one-shot window stays closed across rollover.
    scenarioElapsed += uint32_t(now - scenarioClock);
    scenarioClock = now;
    const uint64_t elapsed = scenarioElapsed;
    memset(scenarioEnabled, 0, sizeof(scenarioEnabled));
    memset(scenarioValues, 0, sizeof(scenarioValues));
    uint8_t candidates[sizeof(drivers) / sizeof(Driver)] = {};
    uint8_t policies[sizeof(drivers) / sizeof(Driver)] = {};
    uint8_t order[maxRules];
    scenarioFaults = 0;
    for (size_t i = 0; i < ruleCount; ++i) order[i] = i;
    for (size_t i = 1; i < ruleCount; ++i) {
        uint8_t key = order[i]; size_t j = i;
        while (j && scenarioRuntime[order[j - 1]].priority < scenarioRuntime[key].priority) {
            order[j] = order[j - 1]; --j;
        }
        order[j] = key;
    }
    for (size_t n = 0; n < ruleCount; ++n) {
        size_t i = order[n]; auto &rule = rules[i]; auto &rt = scenarioRuntime[i];
        bool pulses[8] = {};
        for (size_t e = 0; e < rt.eventCount; ++e) {
            auto &event = rt.events[e];
            if (event.external) { pulses[e] = event.injected; event.injected = false; continue; }
            float value = scenarioValue(event.expression, rt, pulses);
            if (!isfinite(value)) { event.since = elapsed; continue; }
            bool raw = event.raw && event.low < event.high ? value > event.low : value >= event.high;
            event.raw = raw;
            if (raw != event.candidate) { event.candidate = raw; event.since = elapsed; }
            bool old = event.stable;
            if (elapsed - event.since >= event.debounce) event.stable = raw;
            pulses[e] = event.edge == 0 ? event.stable : event.edge == 1 ? event.stable && !old :
                event.edge == 2 ? old && !event.stable : old != event.stable;
        }
        const int64_t slot = rt.every && elapsed >= rt.start ? int64_t((elapsed - rt.start) / rt.every) : -1;
        const bool gate = (!rt.every || (slot >= 0 && slot != rt.lastSlot)) && (rt.trigger < 0 || pulses[rt.trigger]);
        rt.lastSlot = slot;
        const bool match = gate && (!rule.where.count || matches(rule.where)) && scenarioValue(rt.when, rt, pulses) == 1 &&
            elapsed >= rt.start && (!rt.end || elapsed < rt.end);
        const bool blocked = rule.release == 3 && matches(rule.stop);
        if (rule.waitForClear && (!match || !gate)) rule.waitForClear = false;
        if (rule.active) {
            const bool expired = (rule.release == 2 && elapsed - rule.started >= rule.duration) ||
                (rt.timeout && elapsed - rule.started >= rt.timeout);
            const bool pulseTriggered = rt.every || (rt.trigger >= 0 &&
                (rt.events[rt.trigger].external || rt.events[rt.trigger].edge != 0));
            const bool followingPulse = pulseTriggered && match && rule.release <= 1 && !rule.duration;
            if (expired || blocked || followingPulse || (!match && rule.release <= 1 && elapsed - rule.lastMatch >= rule.duration)) {
                rule.active = false; rule.waitForClear = expired && match && !pulseTriggered;
                for (size_t e = 0; e < rt.effectCount; ++e) rt.effects[e].fired = false;
            }
        }
        if (!rule.active && match && gate && !blocked && !rule.waitForClear) {
            rule.active = true; rule.started = elapsed;
            for (size_t e = 0; e < rt.effectCount; ++e) rt.effects[e].fired = false;
        }
        if (match) rule.lastMatch = elapsed;
        if (!rule.active) continue;
        bool owned[sizeof(drivers) / sizeof(Driver)] = {};
        for (size_t j = rule.count; j > 0; --j) {
            const auto &action = rule.actions[j - 1];
            if (owned[action.target] || elapsed - rule.started < action.start) continue;
            owned[action.target] = true;
            const auto &driver = drivers[action.target];
            float value = rt.values[j - 1].count ? scenarioValue(rt.values[j - 1], rt, pulses) : action.value;
            if (!isfinite(value) || value < driver.minimumAction || value > driver.maximumAction ||
                (driver.integerAction && value != floorf(value))) { scenarioFaults |= 1; continue; }
            auto &count = candidates[action.target]; auto &output = scenarioValues[action.target];
            policies[action.target] = rt.policy;
            if (!count) output = value;
            else if (rt.policy == 2) output = value < output ? value : output;
            else if (rt.policy == 3) output = value > output ? value : output;
            else if (rt.policy == 4) output += value;
            ++count;
        }
        float pending[16]; bool written[16] = {};
        for (size_t e = 0; e < rt.effectCount; ++e) {
            auto &effect = rt.effects[e];
            if (effect.fired || elapsed - rule.started < effect.delay) continue;
            effect.fired = true;
            float value = scenarioValue(effect.expression, rt, pulses);
            const auto &reg = rt.registers[effect.target];
            if (!isfinite(value) || value < reg.low || value > reg.high || (reg.type && value != floorf(value))) {
                scenarioFaults |= 2; continue;
            }
            pending[effect.target] = value; written[effect.target] = true;
        }
        // All guards read the same snapshot. The first enabled transition for each machine wins.
        for (size_t t = 0; t < rt.transitionCount; ++t) {
            const auto &step = scenarioTransitions[rt.transitionStart + t];
            if (!written[step.target] && rt.registers[step.target].value == step.from &&
                scenarioValue(step.guard, rt, pulses) == 1) {
                pending[step.target] = step.to;
                written[step.target] = true;
            }
        }
        for (size_t r = 0; r < rt.registerCount; ++r) if (written[r]) rt.registers[r].value = pending[r];
    }
    for (size_t d = 0; d < driverCount; ++d) {
        if (!candidates[d]) continue;
        float value = scenarioValues[d]; const auto &driver = drivers[d];
        if (policies[d] == 1 && candidates[d] > 1) { scenarioFaults |= 4; continue; }
        if (!isfinite(value) || value < driver.minimumAction || value > driver.maximumAction ||
            (driver.integerAction && value != floorf(value))) { scenarioFaults |= 8; continue; }
        scenarioEnabled[d] = true;
    }
}

bool scenarioEventCommand(const char *command) {
    if (strncmp(command, "EVENT ", 6)) return false;
    if (!scenarioV3 || strlen(command) >= 128) return false;
    char copy[128]; strcpy(copy, command); char *save;
    strtok_r(copy, " ", &save);
    char *project = strtok_r(nullptr, " ", &save), *config = strtok_r(nullptr, " ", &save);
    long ruleIndex, eventIndex;
    if (!project || strcmp(project, topology) || !config || strcmp(config, revision) ||
        !number(strtok_r(nullptr, " ", &save), ruleIndex, 1, 16) ||
        !number(strtok_r(nullptr, " ", &save), eventIndex, 0, 7) || strtok_r(nullptr, " ", &save)) return false;
    for (size_t i = 0; i < ruleCount; ++i) {
        auto &rt = scenarioRuntime[i];
        if (rt.visual != ruleIndex || eventIndex >= rt.eventCount || !rt.events[eventIndex].external) continue;
        rt.events[eventIndex].injected = true;
        Serial.println("EVENT-ACK"); return true;
    }
    return false;
}
