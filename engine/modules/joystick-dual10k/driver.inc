namespace push {
constexpr int SENSE=SWITCH, ACTIVE_HIGH=0, DEBOUNCE_MS=25, LONG_PRESS_MS=800, CLICK_WINDOW_MS=300;
#include "../../button-events.inc"
}
float yValue=NAN;
float axis(int pin,int low,int centre,int high,bool inverted){
    const int raw=analogRead(pin);
    float value=raw<centre ? (raw-centre)*100.0f/(centre-low) : (raw-centre)*100.0f/(high-centre);
    value=fminf(100,fmaxf(-100,value));
    const float magnitude=fabsf(value);
    value=magnitude<=DEAD_ZONE ? 0 : (value<0 ? -1 : 1)*(magnitude-DEAD_ZONE)*100/(100-DEAD_ZONE);
    return inverted ? -value : value;
}
void init(){
    pinMode(X,INPUT);pinMode(Y,INPUT);analogReadResolution(12);
    analogSetPinAttenuation(X,ADC_11db);analogSetPinAttenuation(Y,ADC_11db);push::init();
}
float read(){yValue=axis(Y,Y_MIN,Y_CENTRE,Y_MAX,INVERT_Y);return axis(X,X_MIN,X_CENTRE,X_MAX,INVERT_X);}
float read_y(){return yValue;}
float read_button(){return push::read();}
float read_button_press(){return push::read_press();}
