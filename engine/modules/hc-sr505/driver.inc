unsigned long poweredOn;
void init() { pinMode(OUT, INPUT); poweredOn = millis(); }
float read() { return millis() - poweredOn >= 30000 ? digitalRead(OUT) : NAN; }
