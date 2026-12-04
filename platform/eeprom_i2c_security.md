# EEPROM / I2C Security

On Y181, EEPROM offset `0x0441` is the Manufacturer Enable Counter stored by the VIP in
NvM block `0x18`. The diagnostic-state byte at `0x0A81` belongs to NvM block `0x15`.
The original VIP reconstruction established these roles through the Ea/NvM descriptor
map and the APP code that consumes each block. [EEPROM layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)

The layout audit covers the EEPROM map, record framing, and I²C access. Android’s use of the
reported MEC for ADB certificate authentication is documented in [Platform security](security.md#mec-manufacturer-enable-counter).
