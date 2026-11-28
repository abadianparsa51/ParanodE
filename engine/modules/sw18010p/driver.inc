volatile bool detected = false;
void IRAM_ATTR onVibration() { detected = true; }
void init() {
    pinMode(DO, INPUT_PULLUP);
    attachInterrupt(digitalPinToInterrupt(DO), onVibration, FALLING);
}
float read() {
    noInterrupts();
    bool pulse = detected;
    detected = false;
    interrupts();
    return pulse || digitalRead(DO) == LOW;
}
