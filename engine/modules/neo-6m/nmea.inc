struct Fix {
    double latitude = NAN, longitude = NAN, altitude = NAN, speed = NAN, heading = NAN, hdop = NAN;
    int satellites = -1, quality = -1;
    char utc[20] = {};
    bool valid = false;
};

bool numeric(const char *text, double &value) {
    if (!*text) return false;
    bool digit = false, point = false;
    for (const char *p = text; *p; ++p) {
        if (*p >= '0' && *p <= '9') digit = true;
        else if (*p == '.' && !point) point = true;
        else if (*p != '-' || p != text) return false;
    }
    if (!digit) return false;
    char *end;
    value = strtod(text, &end);
    return !*end && isfinite(value);
}

bool coordinate(const char *text, const char *hemisphere, bool latitude, double &value) {
    double raw;
    if (!numeric(text, raw) || raw < 0 || strlen(hemisphere) != 1) return false;
    const double degrees = floor(raw / 100), minutes = raw - degrees * 100;
    const int maximum = latitude ? 90 : 180;
    if (degrees > maximum || minutes >= 60 || (degrees == maximum && minutes)) return false;
    const char sign = *hemisphere;
    if (latitude ? (sign != 'N' && sign != 'S') : (sign != 'E' && sign != 'W')) return false;
    value = (degrees + minutes / 60) * (sign == 'S' || sign == 'W' ? -1 : 1);
    return true;
}

bool decodeFix(char *line, Fix &fix, bool &rmc) {
    char *star = strchr(line, '*');
    if (!star || strlen(star) != 3) return false;
    unsigned checksum = 0;
    for (char *p = line; p < star; ++p) checksum ^= static_cast<unsigned char>(*p);
    const int high = hexDigit(star[1]), low = hexDigit(star[2]);
    if (high < 0 || low < 0 || checksum != unsigned(high * 16 + low)) return false;
    *star = 0;
    char *fields[24] = {line};
    int count = 1;
    for (char *p = line; *p && count < 24; ++p) {
        if (*p == ',') { *p = 0; fields[count++] = p + 1; }
    }
    if (strlen(fields[0]) != 5 || (strncmp(fields[0], "GP", 2) && strncmp(fields[0], "GN", 2))) return false;
    rmc = !strcmp(fields[0] + 2, "RMC");
    if (!rmc && strcmp(fields[0] + 2, "GGA")) return false;
    if (count < (rmc ? 10 : 11)) return false;
    Fix next;
    const char *time = fields[1];
    if (strlen(time) < 6 || strlen(time) > 12) return false;
    for (int i = 0; i < 6; ++i) if (time[i] < '0' || time[i] > '9') return false;
    if (time[0] > '2' || (time[0] == '2' && time[1] > '3') || time[2] > '5' || time[4] > '5') return false;
    double timeNumber;
    if (!numeric(time, timeNumber)) return false;
    snprintf(next.utc, sizeof(next.utc), "%c%c:%c%c:%s", time[0], time[1], time[2], time[3], time + 4);
    if (rmc) {
        if (strcmp(fields[2], "A") && strcmp(fields[2], "V")) return false;
        next.valid = !strcmp(fields[2], "A");
        if (next.valid) {
            double knots;
            if (!coordinate(fields[3], fields[4], true, next.latitude) ||
                !coordinate(fields[5], fields[6], false, next.longitude) ||
                !numeric(fields[7], knots) || knots < 0 || knots > 971.9) return false;
            next.speed = knots * metresPerSecondPerKnot;
            if (*fields[8] && (!numeric(fields[8], next.heading) || next.heading < 0 || next.heading > 360)) return false;
        }
    } else {
        double quality, satellites;
        if (!numeric(fields[6], quality) || quality != floor(quality) || quality < 0 || quality > 8 ||
            !numeric(fields[7], satellites) || satellites != floor(satellites) || satellites < 0 || satellites > 99) return false;
        next.quality = int(quality);
        next.satellites = int(satellites);
        next.valid = quality > 0;
        if (*fields[8] && (!numeric(fields[8], next.hdop) || next.hdop < 0 || next.hdop > 999)) return false;
        if (next.valid && (!coordinate(fields[2], fields[3], true, next.latitude) ||
            !coordinate(fields[4], fields[5], false, next.longitude) ||
            !numeric(fields[9], next.altitude) || strcmp(fields[10], "M"))) return false;
    }
    fix = next;
    return true;
}
