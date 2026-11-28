bool resetRuntime(const char *line) {
    char expected[48];
    snprintf(expected,sizeof(expected),"RESET %s %s ",topology,revision);
    if(strncmp(line,expected,strlen(expected)))return false;
    const char *nonce=line+strlen(expected);
    if(strlen(nonce)!=8 || strspn(nonce,"0123456789abcdef")!=8)return false;
    if(benchActive){Serial.printf("RESET-REJECT %s\n",nonce);return true;}
    for(size_t i=0;i<driverCount;++i)if(drivers[i].drive)drivers[i].drive(false,0);
    Serial.printf("RESET-ACK %s\n",nonce);Serial.flush();
    ESP.restart();
    return true;
}

