constexpr double fenceTolerance = 1e-10;

float read_polygon_geofence() {
    portENTER_CRITICAL(&sampleLock);
    const Fix fix = rmcFix;
    const uint32_t now = millis();
    const bool valid = receivedData && !invalidData && rmcAt &&
                       uint32_t(now - rmcAt) < fixTimeoutMs && fix.valid &&
                       (!ggaAt || uint32_t(now - ggaAt) >= fixTimeoutMs || ggaFix.valid);
    portEXIT_CRITICAL(&sampleLock);
    if (!valid) return NAN;
    const double origin = FENCE_VERTICES[0][1];
    const double lon = fmod(fix.longitude - origin + 540.0, 360.0) - 180.0 + origin;
    const double lat = fix.latitude;
    bool inside = false;
    for (unsigned i = 0, j = FENCE_SIZE - 1; i < FENCE_SIZE; j = i++) {
        const double ay = FENCE_VERTICES[j][0], ax = FENCE_VERTICES[j][1];
        const double by = FENCE_VERTICES[i][0], bx = FENCE_VERTICES[i][1];
        const double cross = (bx - ax) * (lat - ay) - (by - ay) * (lon - ax);
        if (fabs(cross) <= fenceTolerance && lon >= fmin(ax, bx) - fenceTolerance &&
            lon <= fmax(ax, bx) + fenceTolerance && lat >= fmin(ay, by) - fenceTolerance &&
            lat <= fmax(ay, by) + fenceTolerance) return 1.0f;
        if ((ay > lat) != (by > lat) && lon < ax + (bx - ax) * (lat - ay) / (by - ay))
            inside = !inside;
    }
    return inside ? 1.0f : 0.0f;
}
