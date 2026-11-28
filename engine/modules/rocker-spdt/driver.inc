portMUX_TYPE rockerLock = portMUX_INITIALIZER_UNLOCKED;
esp_timer_handle_t rockerTimer = nullptr;
bool available = false, changed = false;
int candidate = 0, position = 0;
int64_t candidateAt = 0;
void sample(void *) {
    const int contacts = (digitalRead(LEFT)==LOW ? 1 : 0) | (digitalRead(RIGHT)==LOW ? 2 : 0);
    const int next = contacts==3 ? 2 : contacts==1 ? -1 : contacts==2 ? 1 : 0;
    const int64_t now=esp_timer_get_time();
    if(next!=candidate){candidate=next;candidateAt=now;return;}
    if(now-candidateAt<int64_t(DEBOUNCE_MS)*1000)return;
    portENTER_CRITICAL(&rockerLock);
    if(position!=next){position=next;changed=true;}
    portEXIT_CRITICAL(&rockerLock);
}
void init(){
    pinMode(LEFT,INPUT);pinMode(RIGHT,INPUT);position=2;candidateAt=esp_timer_get_time();
    esp_timer_create_args_t args={};args.callback=sample;args.name="paos-rocker";
    available=esp_timer_create(&args,&rockerTimer)==ESP_OK && esp_timer_start_periodic(rockerTimer,5000)==ESP_OK;
}
float read(){
    if(!available)return NAN;
    portENTER_CRITICAL(&rockerLock);const int value=position;portEXIT_CRITICAL(&rockerLock);
    return value==2 ? NAN : float(value);
}
float read_changed(){
    if(!available)return NAN;
    portENTER_CRITICAL(&rockerLock);const bool value=changed;changed=false;const bool valid=position!=2;portEXIT_CRITICAL(&rockerLock);
    return valid ? float(value) : NAN;
}
