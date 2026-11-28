void init() {
    pinMode(TRIG, OUTPUT);
    digitalWrite(TRIG, LOW);
    pinMode(ECHO, INPUT);
}
float read() {
    digitalWrite(TRIG, HIGH);
    delayMicroseconds(10);
    digitalWrite(TRIG, LOW);
    unsigned long duration = pulseIn(ECHO, HIGH, 25000);
    float distance = duration / 58.0f;
    return duration && distance >= 2 && distance <= 400 ? distance : NAN;
}
