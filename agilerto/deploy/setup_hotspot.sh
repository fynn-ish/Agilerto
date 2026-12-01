#!/usr/bin/env bash
# Turn the device into its own WiFi network, so phones can open Agilerto with no router and no internet.
# For the "local server" setup (for example a barangay hall). Needs NetworkManager (Raspberry Pi OS Bookworm,
# Ubuntu Desktop). It makes the WiFi chip an access point, so that chip can no longer be used to reach the
# internet. Use an Ethernet cable if the device should also go online for data refreshes.
#
#   sudo ./deploy/setup_hotspot.sh                                  # network "Agilerto", random password
#   sudo ./deploy/setup_hotspot.sh --ssid BarangayHall --password 'at-least-8-chars'
#   sudo ./deploy/setup_hotspot.sh --iface wlan1                    # a different WiFi adapter
#   sudo ./deploy/setup_hotspot.sh --remove                         # go back to normal WiFi
#
# Phones then open  http://10.42.0.1:8000  (or :80 if you set PORT=80).
set -euo pipefail

SSID="Agilerto" PASS="" IFACE="wlan0" CON="agilerto-hotspot" REMOVE=0 ADDR="10.42.0.1/24"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --ssid)     SSID="${2:?}"; shift 2 ;;
    --password) PASS="${2:?}"; shift 2 ;;
    --iface)    IFACE="${2:?}"; shift 2 ;;
    --remove)   REMOVE=1; shift ;;
    -h|--help)  sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "Run this with sudo."
command -v nmcli >/dev/null || die "NetworkManager (nmcli) was not found. On a system that uses netplan/dhcpcd, set up an access point with hostapd instead (see docs/DEPLOYMENT.md)."

if [ "$REMOVE" -eq 1 ]; then
  nmcli connection delete "$CON" >/dev/null 2>&1 && echo "Hotspot removed." || echo "No hotspot named $CON."
  exit 0
fi

nmcli -t -f DEVICE,TYPE device | grep -q "^$IFACE:wifi$" || die "No WiFi adapter named $IFACE. Found: $(nmcli -t -f DEVICE,TYPE device | tr '\n' ' ')"

if [ -z "$PASS" ]; then
  PASS="$(python3 -c "import secrets; a='abcdefghjkmnpqrstuvwxyz23456789'; print(''.join(secrets.choice(a) for _ in range(10)))")"
  GENERATED=1
else
  GENERATED=0
fi
[ "${#PASS}" -ge 8 ] && [ "${#PASS}" -le 63 ] || die "The WiFi password must be 8 to 63 characters."

nmcli connection delete "$CON" >/dev/null 2>&1 || true
nmcli connection add type wifi ifname "$IFACE" con-name "$CON" autoconnect yes ssid "$SSID" \
  mode ap 802-11-wireless.band bg \
  ipv4.method shared ipv4.addresses "$ADDR" ipv6.method disabled \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PASS" >/dev/null
nmcli connection modify "$CON" connection.autoconnect-priority 100
nmcli connection up "$CON" >/dev/null || die "Could not start the hotspot. Check: nmcli device status"

echo
echo "Hotspot is on and starts at every boot."
echo "  WiFi name : $SSID"
echo "  Password  : $PASS$([ "$GENERATED" -eq 1 ] && echo '   (generated; write it down or print it for the room)')"
echo "  Address   : http://${ADDR%/*}:8000"
echo
echo "Tip: phones may say 'no internet, stay connected?'. People must choose to stay connected."
