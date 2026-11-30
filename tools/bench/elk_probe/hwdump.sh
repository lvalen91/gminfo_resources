#!/bin/sh
# Full hardware inventory of the Y175 radio — every bus/device with all
# identifying info and firmware versions. Reads live hardware + sysfs only;
# NO eMMC partition contents, NO IFWI/SPI flash contents.
PATH=/usr/sbin:/usr/bin:/sbin:/bin:$PATH
sec(){ echo; echo "======================================================"; echo "== $*"; echo "======================================================"; }

sec "CPU / microcode / MSRs"
grep -E "model name|microcode|stepping|cpu family|physical id|flags" /proc/cpuinfo | sort -u
echo "-- security MSRs --"
msrtool 0x8B 0x17 0xCE 0x3A 0xE2 0x10A 0x13A 2>/dev/null

sec "PCI — full detail (vendor:device:subsystem, rev, caps)"
lspci -vvnn 2>/dev/null || lspci -nn 2>/dev/null
echo "-- PCI modaliases --"
for d in /sys/bus/pci/devices/*; do echo "$(basename "$d"): $(cat "$d/modalias" 2>/dev/null)"; done

sec "USB devices"
for d in /sys/bus/usb/devices/*; do
  [ -f "$d/idVendor" ] || continue
  echo "$(basename "$d"): $(cat "$d/idVendor"):$(cat "$d/idProduct") spd=$(cat "$d/speed" 2>/dev/null) '$(cat "$d/manufacturer" 2>/dev/null)' '$(cat "$d/product" 2>/dev/null)' sn=$(cat "$d/serial" 2>/dev/null)"
done

sec "I2C buses + devices + live address scan"
ls -l /dev/i2c-* 2>/dev/null
for b in /sys/bus/i2c/devices/*; do
  [ -e "$b" ] || continue
  echo "$(basename "$b"): name=$(cat "$b/name" 2>/dev/null) modalias=$(cat "$b/modalias" 2>/dev/null)"
done
for n in $(ls /dev/i2c-* 2>/dev/null | sed 's|/dev/i2c-||'); do
  echo "--- scan i2c-$n ---"
  i2cscan "$n" 2>/dev/null || i2cdetect -y -r "$n" 2>/dev/null
done

sec "INPUT devices — touchscreen, panel buttons, keys (FULL)"
echo "---- /proc/bus/input/devices ----"
cat /proc/bus/input/devices 2>/dev/null
echo "---- /sys/class/input ids ----"
for i in /sys/class/input/input*; do
  [ -e "$i" ] || continue
  echo "$(basename "$i"): name='$(cat "$i/name" 2>/dev/null)' vendor=$(cat "$i/id/vendor" 2>/dev/null) product=$(cat "$i/id/product" 2>/dev/null) version=$(cat "$i/id/version" 2>/dev/null) phys=$(cat "$i/phys" 2>/dev/null)"
done

sec "HID devices"
for d in /sys/bus/hid/devices/*; do [ -e "$d" ] && echo "$(basename "$d"): $(cat "$d/modalias" 2>/dev/null)"; done

sec "Display panel / DRM / EDID / serializer"
for c in /sys/class/drm/*/; do
  [ -f "$c/status" ] || continue
  echo "$(basename "$c"): status=$(cat "$c/status" 2>/dev/null) enabled=$(cat "$c/enabled" 2>/dev/null) modes=$(head -1 "$c/modes" 2>/dev/null)"
done
for e in /sys/class/drm/*/edid; do [ -s "$e" ] && { echo "EDID $e:"; od -An -tx1 "$e" 2>/dev/null | head -8; }; done
echo "-- display/touch/serdes kernel log --"
dmesg 2>/dev/null | grep -iE "atmel|mxt|touch|fpd|fpdlink|ti9|ds90|serdes|deseriali|max969|sn65|elan|goodix|edid|panel|backlight|pwm" | head -40
echo "-- backlight/pwm --"
for b in /sys/class/backlight/*; do [ -e "$b" ] && echo "$(basename "$b"): bright=$(cat "$b/brightness" 2>/dev/null)/$(cat "$b/max_brightness" 2>/dev/null)"; done

sec "Serial / UART ports (incl. VIP display link)"
for s in /sys/class/tty/ttyS*; do
  [ -e "$s/device" ] || continue
  echo "$(basename "$s"): type=$(cat "$s/type" 2>/dev/null) uartclk=$(cat "$s/uartclk" 2>/dev/null)"
done
dmesg 2>/dev/null | grep -iE "ttyS|serial|8250|dw-apb-uart|uart" | head -15

sec "SPI devices"
for d in /sys/bus/spi/devices/*; do [ -e "$d" ] && echo "$(basename "$d"): modalias=$(cat "$d/modalias" 2>/dev/null)"; done

sec "Network interfaces + driver/firmware"
for i in $(ls /sys/class/net 2>/dev/null); do
  echo "--- $i ---"
  cat "/sys/class/net/$i/device/uevent" 2>/dev/null | grep -E "DRIVER|PCI_ID|PCI_SUBSYS_ID|OF_"
  echo "mac=$(cat /sys/class/net/$i/address 2>/dev/null) speed=$(cat /sys/class/net/$i/speed 2>/dev/null)"
  ethtool -i "$i" 2>/dev/null
done

sec "Wi-Fi / Bluetooth firmware (Broadcom)"
dmesg 2>/dev/null | grep -iE "brcmfmac|brcmutil|bluetooth|btbcm|wl[0-9]|cypress|43[0-9][0-9]" | head -20

sec "CSE / ME firmware + TPM"
echo "CSE fw_ver: $(cat /sys/class/mei/mei0/fw_ver 2>/dev/null | head -1)  dev_state=$(cat /sys/class/mei/mei0/dev_state 2>/dev/null)"
echo "CSE HFSTS1-6:"; cat /sys/class/mei/mei0/fw_status 2>/dev/null
echo "FPF SocCfgLock:"; fpf-read 2>/dev/null | tail -1
echo "TPM:"; ls /sys/class/tpm/ 2>/dev/null; dmesg 2>/dev/null | grep -i tpm | head -4

sec "Loaded firmware blobs + request log"
dmesg 2>/dev/null | grep -iE "firmware|loading|direct-loading|microcode" | head -30
ls -R /lib/firmware 2>/dev/null | head -40

sec "ACPI tables present"
ls /sys/firmware/acpi/tables/ 2>/dev/null

sec "GPIO controllers (panel buttons often here)"
for g in /sys/class/gpio/gpiochip*; do [ -e "$g" ] && echo "$(basename "$g"): label=$(cat "$g/label" 2>/dev/null) ngpio=$(cat "$g/ngpio" 2>/dev/null)"; done
cat /sys/kernel/debug/gpio 2>/dev/null | head -40

sec "Block devices (IDs/sizes only — NO contents)"
for d in /sys/block/*; do
  [ -e "$d" ] || continue
  echo "$(basename "$d"): size_sectors=$(cat "$d/size" 2>/dev/null) ro=$(cat "$d/ro" 2>/dev/null) name=$(cat "$d/device/name" 2>/dev/null) type=$(cat "$d/device/type" 2>/dev/null)"
done

sec "EVERY device modalias (complete identifying-ID sweep)"
find /sys/devices -name modalias 2>/dev/null | while read -r m; do v=$(cat "$m" 2>/dev/null); [ -n "$v" ] && echo "$v"; done | sort | uniq -c | sort -rn

sec "DMI / SMBIOS"
for f in sys_vendor product_name board_name bios_version bios_date chassis_type; do printf "%s=" "$f"; cat "/sys/class/dmi/id/$f" 2>/dev/null; echo; done

echo
echo "==== hwdump complete ===="
