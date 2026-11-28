namespace push {
constexpr int SENSE = SWITCH, ACTIVE_HIGH = 0;
#include "../../button-events.inc"
}
portMUX_TYPE encoderLock=portMUX_INITIALIZER_UNLOCKED;
esp_timer_handle_t encoderTimer=nullptr;
bool available=false, cw=false, ccw=false;
int position=0, pendingDelta=0, partial=0, stable=3, candidate=3;
int64_t candidateAt=0;
void sample(void *){
    const int next=(digitalRead(A)==HIGH ? 2 : 0) | (digitalRead(B)==HIGH ? 1 : 0);
    const int64_t now=esp_timer_get_time();
    if(next!=candidate){candidate=next;candidateAt=now;return;}
    if(next==stable || now-candidateAt<STABLE_US)return;
    constexpr int8_t transitions[]={0,-1,1,0,1,0,0,-1,-1,0,0,1,0,1,-1,0};
    if((stable^next)==3){partial=0;stable=next;return;}
    partial+=transitions[(stable<<2)|next];stable=next;
    if(partial<4 && partial>-4)return;
    int direction=partial>0 ? 1 : -1;if(INVERTED)direction=-direction;partial=0;
    portENTER_CRITICAL(&encoderLock);
    const int nextPosition=position+direction;
    if(nextPosition>=-1000 && nextPosition<=1000)position=nextPosition;
    const int delta=pendingDelta+direction;if(delta>=-1000 && delta<=1000)pendingDelta=delta;
    if(direction>0)cw=true;else ccw=true;
    portEXIT_CRITICAL(&encoderLock);
}
void init(){
    pinMode(A,INPUT);pinMode(B,INPUT);push::init();
    stable=candidate=(digitalRead(A)==HIGH ? 2 : 0)|(digitalRead(B)==HIGH ? 1 : 0);candidateAt=esp_timer_get_time();
    esp_timer_create_args_t args={};args.callback=sample;args.name="paos-encoder";
    available=esp_timer_create(&args,&encoderTimer)==ESP_OK && esp_timer_start_periodic(encoderTimer,500)==ESP_OK;
}
float read(){if(!available)return NAN;portENTER_CRITICAL(&encoderLock);const int value=position;portEXIT_CRITICAL(&encoderLock);return float(value);}
float read_delta(){if(!available)return NAN;portENTER_CRITICAL(&encoderLock);const int value=pendingDelta;pendingDelta=0;portEXIT_CRITICAL(&encoderLock);return float(value);}
float direction(bool clockwise){if(!available)return NAN;portENTER_CRITICAL(&encoderLock);const bool value=clockwise ? cw : ccw;if(clockwise)cw=false;else ccw=false;portEXIT_CRITICAL(&encoderLock);return float(value);}
float read_clockwise(){return direction(true);}
float read_counterclockwise(){return direction(false);}
float read_button(){return push::read();}
float read_button_press(){return push::read_press();}
float read_button_long(){return push::read_long_press();}
