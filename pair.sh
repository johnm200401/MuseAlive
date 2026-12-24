#!/bin/bash
# 只做一次藍牙配對，把配對檔存回隨身碟。會安裝藍牙需要的套件、改藍牙設定（原本的留在 main.conf.bak），不會讓 Muse 執行指令。
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/state"
STATE=/run/muse-pair
say() { echo; echo "== $*"; }
die() { echo; echo "XX 停止 STOP：$*"; exit 1; }

[ "$(id -u)" = 0 ] || die "請用 sudo 執行：sudo bash $0"
[ -e "$OUT/pairing.json" ] && die "隨身碟裡已經有配對檔（muse/state），不重複配對"

say "1/5 檢查代碼 token"
TOKEN="$(python3 - "$HERE" <<'PY'
import glob, os, re, sys
for f in sorted(glob.glob(os.path.join(sys.argv[1], "token*"))):
    b = open(f, "rb").read()
    t = b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "ignore")
    m = re.search(r"mgst_[A-Za-z0-9_-]+", t)
    if m:
        print(m.group())
        break
PY
)"
[ -n "$TOKEN" ] || die "muse 資料夾裡找不到 token.txt，或裡面沒有 mgst_ 開頭的代碼"
echo "OK"

say "2/5 檢查隨身碟能不能寫入 USB write test"
MNT="$(findmnt -no TARGET -T "$HERE")"
( : > "$HERE/.test" ) 2>/dev/null || mount -o remount,rw "$MNT" 2>/dev/null
( : > "$HERE/.test" ) 2>/dev/null || die "隨身碟不能寫入，先不要配對。請拍下畫面"
rm -f "$HERE/.test"
echo "OK"

say "3/5 檢查網路 Internet"
timedatectl set-ntp true 2>/dev/null
for i in 1 2 3 4 5 6; do
    curl -s -o /dev/null -m 8 https://www.google.com && ok=1 && break
    sleep 3
done
[ -n "${ok:-}" ] || die "沒有網路，請先連上 Wi-Fi 或網路線再重跑"
if ! python3 -c "import dbus, gi, cryptography" 2>/dev/null; then
    echo "安裝需要的元件 installing..."
    apt-get update -qq && apt-get install -y -qq bluez python3-dbus python3-gi python3-cryptography >/dev/null
    python3 -c "import dbus, gi, cryptography" || die "元件安裝失敗"
fi
echo "OK"

say "4/5 準備藍牙 Bluetooth"
rfkill unblock bluetooth 2>/dev/null
CONF=/etc/bluetooth/main.conf
if [ -f "$CONF" ] && ! grep -qE '^ExchangeMTU *= *256' "$CONF"; then
    cp -n "$CONF" "$CONF.bak"
    sed -i '/^#\? *ExchangeMTU *=/d' "$CONF"
    if grep -q '^\[GATT\]' "$CONF"; then sed -i '/^\[GATT\]/a ExchangeMTU = 256' "$CONF"
    else printf '\n[GATT]\nExchangeMTU = 256\n' >> "$CONF"; fi
fi
BT="$(systemctl cat bluetooth.service 2>/dev/null | sed -n 's/^ExecStart=\(..*\)$/\1/p' | tail -1)"
if [ -n "$BT" ] && [[ "$BT" != *noplugin* ]]; then
    mkdir -p /run/systemd/system/bluetooth.service.d
    printf '[Service]\nExecStart=\nExecStart=%s --noplugin=battery\n' "$BT" > /run/systemd/system/bluetooth.service.d/muse.conf
    systemctl daemon-reload
fi
systemctl restart bluetooth; sleep 3
ls /sys/class/bluetooth/ 2>/dev/null | grep -q '^hci' || { dmesg | grep -iE "bluetooth|rtl_bt" | tail -8; die "抓不到藍牙，請拍下畫面"; }
echo "OK"

say "5/5 開始配對 PAIRING（10 分鐘內完成）"
echo "手機 Muse App：Settings > Devices > + ，選 MuseGadget 開頭的裝置"
echo "跳出社群裝置提醒按繼續；問 Wi-Fi 時，選它顯示的目前連線"
install -d -m 700 "$STATE"
MUSEGADGET_SDK_TOKEN="$TOKEN" MUSEGADGET_STATE_DIR="$STATE" PYTHONPATH="$HERE" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m musegadget pair || die "沒有配對成功，請拍下畫面。可以直接重跑"

mkdir -p "$OUT"
for f in identity.json pairing.json; do
    cp "$STATE/$f" "$OUT/$f" && sync && cmp -s "$STATE/$f" "$OUT/$f" || die "配對成功但存檔失敗！先不要關機，請拍下畫面"
done
say "全部完成 ALL DONE。配對檔在隨身碟 muse/state，可以關機了"
echo "複製回電腦後，請把隨身碟裡的 token.txt 和 state 刪掉，撿到的人能用它們連到你的 Muse"
