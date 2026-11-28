# Display Designer

Battery and location icons can be clicked or dragged onto the canvas. Icons are static artwork. Import PNG, JPEG or WebP to create an image widget. The browser resizes images to at most 64 × 64 pixels and encodes either full-color RGB565 or a monochrome mask. Transparency is flattened to the current screen background. Monochrome widgets use their foreground color.

Image data is stored inside the project and compiled as static firmware arrays. Total image data is bounded to 8 KiB per project. Firmware transfer uses SPI with the image's scaled pixel dimensions. The preview renders the same pixel values. Display Designer is loaded on demand to keep its editor code outside the initial application bundle.

Install **Adafruit 358 ST7735R TFT** and use Display Designer to create a 128 × 160 layout. The **Smart GPS Display** template includes receiver position, speed, satellite count and fix validity bindings.

Drag Text widget or Sensor widget onto the preview. Select a widget to change its text or prefix, sensor binding, pixel coordinates, RGB color, font scale and numeric precision. Up to four screens and twelve widgets per screen are stored with the project. The selected screen is the default. All saved screens are compiled into firmware. Undo, redo, autosave, backup and project recovery use the existing workspace model.

Use **Show TFT screen** in a rule's THEN actions to select a screen by name while the rule is active. If more than one active rule selects a screen, the first eligible rule wins. On RELEASE the screen returns to the default unless another active rule supplies a selection. The display's brightness remains a separate action, so screen selection preserves the configured backlight behavior.

The preview shows binding names. The firmware reads the runtime sensor channels and draws a measured value or `?` when a channel is unavailable. The built-in font supports uppercase Latin letters, digits and common punctuation at scales 1–3. Values can use zero to seven decimal places. Metric text is clipped at the screen edge.

The ST7735 redraw rate is capped at four frames per second. Scenario brightness actions enable the display. Release can turn off the backlight and optionally put the controller to sleep. These operations leave the module connected to its supply.

Screen layout changes alter the expected runtime topology and require a deliberate firmware build and deployment with wiring approvals. Wiring diagram position changes remain independent from the firmware. Icons, images, additional fonts, display panels and physical calibration are tracked in TASKS.md.
