void init() { pinMode(DO, INPUT_PULLUP); } float read() { return digitalRead(DO) == LOW; }
