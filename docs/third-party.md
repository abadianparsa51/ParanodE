# Third-party components

PA OS source uses the repository's MIT license. The browser bundle, build dependencies, and operating system image retain their upstream license terms.

| Component | License source |
| --- | --- |
| Angular | [Angular license](https://github.com/angular/angular/blob/main/LICENSE) |
| Lucide Angular | [Lucide license](https://github.com/lucide-icons/lucide/blob/main/LICENSE) |
| Inter and IBM Plex Mono | SIL Open Font License 1.1 from the installed Fontsource packages |
| PlatformIO Core | [PlatformIO Core license](https://github.com/platformio/platformio-core/blob/develop/LICENSE) |
| pySerial | [pySerial license](https://github.com/pyserial/pyserial/blob/master/LICENSE.txt) |
| Arduino ESP32 framework | [Arduino ESP32 license](https://github.com/espressif/arduino-esp32/blob/master/LICENSE.md) |
| Espressif camera and serial upload dependencies | [esp32-camera license](https://github.com/espressif/esp32-camera/blob/master/LICENSE), [esptool license](https://github.com/espressif/esptool/blob/master/LICENSE) |
| Debian image packages | Per-package notices retained in the image under `/usr/share/doc` |

The Angular production build emits `3rdpartylicenses.txt`. Keep the pinned dependency manifests with release artifacts and retain upstream notices when packaging. A full license and dependency inventory of the bootable image is pending its first verified build.
