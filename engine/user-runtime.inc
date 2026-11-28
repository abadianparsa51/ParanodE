bool userEnabled[sizeof(drivers)/sizeof(Driver)] = {};
float userValues[sizeof(drivers)/sizeof(Driver)] = {};
void __attribute__((weak)) paosUserSetup() {}
void __attribute__((weak)) paosUserLoop() {}
float paosValue(const char *module) {
    if(!module)return NAN;
    for(size_t i=0;i<driverCount;++i)if(!strcmp(drivers[i].id,module) && drivers[i].read)return readings[i];
    return NAN;
}
bool paosSet(const char *module,float value) {
    if(!module || !isfinite(value))return false;
    for(size_t i=0;i<driverCount;++i)if(!strcmp(drivers[i].id,module) && drivers[i].drive) {
        if(value<drivers[i].minimumAction || value>drivers[i].maximumAction ||
           (drivers[i].integerAction && value!=floorf(value)))return false;
        userEnabled[i]=true;userValues[i]=value;return true;
    }
    return false;
}
bool paosRelease(const char *module) {
    if(!module)return false;
    for(size_t i=0;i<driverCount;++i)if(!strcmp(drivers[i].id,module) && drivers[i].drive){userEnabled[i]=false;return true;}
    return false;
}
