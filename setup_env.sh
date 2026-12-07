#!/usr/bin/env bash
# ros2_ws 一括環境構築スクリプト（Raspberry Pi / Debian 13 trixie / aarch64 向け）
#
# 使い方:
#   bash ~/ros2_ws/setup_env.sh            # 全ステップ実行
#   bash ~/ros2_ws/setup_env.sh apt venv   # 指定ステップのみ実行
#
# 最初に PC名・Wi-Fi の SSID とパスワードを入力します（以降は入力なしで進みます）。
# 環境変数で渡すと入力を省略できます:
#   PC_NAME=raspi-T43CD WIFI_SSID=xxx WIFI_PASS=yyy bash ~/ros2_ws/setup_env.sh
#   WIFI_GATEWAY（既定 192.168.11.1）、WIFI_DNS（既定 ゲートウェイ）、WIFI_COUNTRY（既定 JP）
#
# ステップ: hostname wifi apt mosquitto venv ros2 config perms ja terminator autostart check ros2pack
#   hostname   PC名（raspi-T<番号>CD）を設定。反映は再起動後
#   wifi       入力した Wi-Fi に固定IP 192.168.11.<番号> で接続する設定を作成（NetworkManager）
#              SSH 接続中は切り替えず、再起動後に新しい IP で接続
#   apt        システムパッケージ（Mosquitto, Tesseract, Picamera2, OpenCV, ビルドツール, Node.js/npm）
#   mosquitto  mosquitto.conf を配置してサービスを有効化
#   venv       .venv を --system-site-packages 付きで作り直し、pip パッケージを導入
#   ros2       ROS 2 Jazzy (ros_base + cv_bridge) を /opt/ros/jazzy に導入
#              まずビルド済み tar（ROS_TARBALL）を展開し、取得できなければソースビルド（数時間）
#              ROS_TARBALL= （空）で実行すると必ずソースビルド。ローカルの tar のパスも指定可
#   config     入力した PC名（例: raspi-T43CD）から src/config.json を設定
#              bench=T43CD、RestAPI.host=192.168.11.43、mqtt.host=192.168.11.143
#   perms      ros2_ws 直下の *.sh に実行権限を付与
#   ja         日本語入力（fcitx5 + Mozc）と日本語フォントを導入。反映には再ログインが必要
#   terminator terminator.conf を ~/.config/terminator/config に配置（レイアウト video）
#   autostart  デスクトップにログインしたとき start.sh（terminator -l video）を自動起動
#              無効にするには ~/.config/autostart/ros2_ws.desktop を削除
#   check      import と各サービスの確認
#   ros2pack   ビルド済みの /opt/ros/jazzy を tar に固める（全ステップ実行には含まれない）
#              できた tar を GitHub Release に置くと、他の Pi は ros2 ステップでそれを使う
#
# 何度実行しても同じ結果になるように作っています（済んでいるものはスキップ）。

set -euo pipefail

WS="$HOME/ros2_ws"
ROS_DISTRO=jazzy
ROS_PREFIX=/opt/ros/$ROS_DISTRO
ROS_SRC="$HOME/ros2_${ROS_DISTRO}"
LOG_DIR="$WS/setup_logs"
# ビルド済み ROS 2 の tar（URL またはローカルパス）。同じ OS (trixie) / aarch64 でのみ使える
ROS_TARBALL_NAME="ros2_${ROS_DISTRO}-trixie-aarch64.tar.zst"
ROS_RELEASE_TAG="ros2-${ROS_DISTRO}-trixie-aarch64"
ROS_TARBALL="${ROS_TARBALL-https://github.com/sastles-com/ros2_ws/releases/download/$ROS_RELEASE_TAG/$ROS_TARBALL_NAME}"
# rosdep で解決しないキーと、ROS 2 の実行・ビルドに使う apt の Python ライブラリ
ROS_SKIP_KEYS="fastcdr rti-connext-dds-6.0.1 urdfdom_headers"
ROS_PY_DEPS="python3-empy python3-catkin-pkg python3-rospkg python3-rosdistro python3-lark python3-yaml python3-setuptools"
mkdir -p "$LOG_DIR"

log()  { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[warn] %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m[error] %s\033[0m\n' "$*"; exit 1; }

[ "$(uname -m)" = "aarch64" ] || warn "aarch64 以外で実行しています: $(uname -m)"
grep -q 'trixie' /etc/os-release || warn "Debian trixie 以外で実行しています"

# ---------------------------------------------------------------------------
step_apt() {
  log "システムパッケージを導入"
  sudo apt-get update
  sudo apt-get install -y \
    git cmake build-essential python3-dev python3-pip python3-venv \
    mosquitto mosquitto-clients \
    tesseract-ocr tesseract-ocr-eng \
    python3-picamera2 python3-libcamera rpicam-apps \
    python3-opencv python3-numpy libopencv-dev libboost-python-dev \
    terminator fonts-noto-cjk zstd curl \
    nodejs npm
}

# ---------------------------------------------------------------------------
step_mosquitto() {
  log "Mosquitto を設定"
  sudo install -m 644 "$WS/mosquitto.conf" /etc/mosquitto/conf.d/ros2_ws.conf
  sudo systemctl enable mosquitto
  sudo systemctl restart mosquitto
  sleep 1
  ss -ltn | grep -E ':(1883|9001) ' || warn "1883/9001 で待ち受けていません。journalctl -u mosquitto を確認してください"
}

# ---------------------------------------------------------------------------
step_venv() {
  log "Python venv を作成（system site-packages 有効）"
  cd "$WS"
  if [ -d .venv ] && grep -q 'include-system-site-packages = true' .venv/pyvenv.cfg; then
    echo ".venv は既に system site-packages 有効です。パッケージのみ更新します"
  else
    if [ -d .venv ]; then
      backup=".venv.old.$(date +%Y%m%d%H%M%S)"
      echo "既存の .venv を $backup に退避"
      mv .venv "$backup"
    fi
    python3 -m venv --system-site-packages .venv
  fi
  # opencv-python / numpy は apt 版（cv_bridge と同じ OpenCV）を使うため pip では入れない
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install paho-mqtt requests pandas pillow uvicorn fastapi \
    python-multipart pyocr pytesseract
  if .venv/bin/pip show opencv-python >/dev/null 2>&1; then
    warn "venv に pip 版 opencv-python があります。apt 版と競合するため削除します"
    .venv/bin/pip uninstall -y opencv-python
  fi
}

# ---------------------------------------------------------------------------
# ビルド済み tar を展開する。成功したら 0、使えなければ 1（ソースビルドへ）
install_ros2_prebuilt() {
  [ -n "$ROS_TARBALL" ] || return 1
  local src="$ROS_TARBALL" dl="" tmp="$ROS_PREFIX.extract"
  if [[ "$src" =~ ^https?:// ]]; then
    log "ビルド済み ROS 2 を取得: $src"
    dl="$HOME/$ROS_TARBALL_NAME.part"
    if ! curl -fL --retry 5 --retry-delay 5 -o "$dl" "$src"; then
      rm -f "$dl"; warn "取得できませんでした。ソースビルドに切り替えます"; return 1
    fi
    src="$dl"
  fi
  [ -f "$src" ] || { warn "$src がありません。ソースビルドに切り替えます"; return 1; }
  command -v zstd >/dev/null || sudo apt-get install -y zstd

  log "ビルド済み ROS 2 を $ROS_PREFIX に展開"
  # 途中で失敗しても setup.bash だけ残らないよう、一時ディレクトリに展開してから移す
  sudo rm -rf "$tmp"; sudo mkdir -p "$tmp"
  if ! sudo tar --zstd -xf "$src" -C "$tmp"; then
    sudo rm -rf "$tmp"; [ -n "$dl" ] && rm -f "$dl"
    warn "展開に失敗しました。ソースビルドに切り替えます"; return 1
  fi
  sudo rm -rf "$ROS_PREFIX"; sudo mv "$tmp" "$ROS_PREFIX"
  sudo chown -R "$USER" "$ROS_PREFIX"
  [ -n "$dl" ] && rm -f "$dl"

  # 実行に必要なライブラリ（ビルドした Pi で rosdep が入れたもの）
  sudo apt-get install -y $ROS_PY_DEPS || warn "一部の Python ライブラリが apt で入りませんでした"
  if [ -s "$ROS_PREFIX/apt-deps.txt" ]; then
    xargs -a "$ROS_PREFIX/apt-deps.txt" sudo apt-get install -y \
      || warn "apt-deps.txt の一部が入りませんでした"
  else
    warn "apt-deps.txt がありません。実行時に足りないライブラリがあれば apt で入れてください"
  fi
  [ -f "$ROS_PREFIX/setup.bash" ]
}

step_ros2() {
  if [ -f "$ROS_PREFIX/setup.bash" ]; then
    log "ROS 2 $ROS_DISTRO は導入済み（${ROS_PREFIX}）。スキップします"
    return
  fi
  install_ros2_prebuilt && { log "ビルド済み ROS 2 を導入しました"; return; }
  log "ROS 2 $ROS_DISTRO をソースビルド（ros_base + cv_bridge）。数時間かかります"

  # ビルドツールは venv ではなくシステムの Python で動かす（venv 有効のまま実行されても外す）
  local PY=/usr/bin/python3
  unset VIRTUAL_ENV PYTHONHOME
  export PATH="$HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
  hash -r

  # ROS のビルド時に使う Python ライブラリ（trixie の apt にある）
  sudo apt-get install -y $ROS_PY_DEPS \
    || warn "一部の Python ライブラリが apt で入りませんでした"

  # colcon / rosdep / vcstool は trixie の apt にないため、ユーザー領域に pip で入れる
  # piwheels が不安定なことがあるので PyPI のみを使う
  if ! command -v colcon >/dev/null || ! command -v rosdep >/dev/null \
     || ! command -v vcs >/dev/null || ! command -v rosinstall_generator >/dev/null; then
    PIP_EXTRA_INDEX_URL= $PY -m pip install --user --break-system-packages \
      --index-url https://pypi.org/simple --retries 10 --timeout 60 \
      colcon-common-extensions rosdep vcstool rosinstall-generator
  fi
  # ROS 2 のコード生成は EmPy 3 系が前提（pip の依存で 4 系が入ることがあるので固定）
  PIP_EXTRA_INDEX_URL= $PY -m pip install --user --break-system-packages \
    --index-url https://pypi.org/simple "EmPy==3.3.4"

  sudo mkdir -p "$ROS_PREFIX"
  sudo chown "$USER" "$ROS_PREFIX"

  mkdir -p "$ROS_SRC/src"
  cd "$ROS_SRC"
  if [ ! -f jazzy.repos ]; then
    rosinstall_generator ros_base cv_bridge --rosdistro "$ROS_DISTRO" --deps --tar > jazzy.repos
  fi
  # tar 形式は --skip-existing でも再取得してしまうため、未取得のパッケージだけを取りに行く。
  # ネットワークが不安定でタイムアウトすることがあるので、揃うまで最大 5 回繰り返す
  local missing="$ROS_SRC/missing.repos" n
  for i in 1 2 3 4 5 6; do
    n=$($PY - "$missing" <<'EOF'
import os, sys, yaml
repos = yaml.safe_load(open('jazzy.repos'))
miss = [r for r in repos
        if not os.path.isfile(os.path.join('src', next(iter(r.values()))['local-name'], 'package.xml'))]
yaml.safe_dump(miss, open(sys.argv[1], 'w'))
print(len(miss))
EOF
)
    [ "$n" -eq 0 ] || [ "$i" -eq 6 ] && break
    echo "未取得 $n パッケージを取得（$i 回目）"
    vcs import --retry 5 --workers 8 src < "$missing" || true
  done
  [ "$n" -eq 0 ] || die "ROS 2 のソースを取得しきれませんでした。ネットワークを確認して再実行してください"

  # rosdep は ~/.local に入れているので、root で動かすときは PYTHONPATH で場所を教える
  [ -f /etc/ros/rosdep/sources.list.d/20-default.list ] || \
    sudo env PYTHONPATH="$($PY -m site --user-site)" "$(command -v rosdep)" init
  rosdep update
  # trixie 用の rosdep 定義がない場合に備え bookworm として解決。失敗しても続行し、ビルドで判断する
  rosdep install --from-paths src --ignore-src -y -r --rosdistro "$ROS_DISTRO" \
    --os=debian:bookworm --skip-keys "$ROS_SKIP_KEYS" \
    2>&1 | tee "$LOG_DIR/rosdep.log" || warn "rosdep で解決できないキーがあります（$LOG_DIR/rosdep.log）"

  # メモリが 4GB 以下なら並列数を絞る
  local mem_gb workers=4
  mem_gb=$(awk '/MemTotal/{print int($2/1024/1024)}' /proc/meminfo)
  [ "$mem_gb" -le 4 ] && workers=2
  export MAKEFLAGS="-j$workers"

  if ! colcon build --merge-install --install-base "$ROS_PREFIX" \
      --parallel-workers "$workers" \
      --cmake-args -DBUILD_TESTING=OFF -DPython3_EXECUTABLE=$PY \
      2>&1 | tee "$LOG_DIR/colcon.log"; then
    die "colcon build に失敗しました（$LOG_DIR/colcon.log）"
  fi
}

# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 入力（PC名・Wi-Fi）。長いビルドの途中で止まらないよう、最初にまとめて聞く
#   PC名 raspi-T<番号>CD の <番号> から
#   固定IP = RestAPI.host = 192.168.11.<番号>、mqtt.host = 192.168.11.<100+番号>、bench = T<番号>CD
NET_SUBNET="${NET_SUBNET:-${CONFIG_SUBNET:-192.168.11}}"
WIFI_SSID_GIVEN=${WIFI_SSID+1}
WIFI_PASS_GIVEN=${WIFI_PASS+1}
PC_NAME="${PC_NAME:-}"
WIFI_SSID="${WIFI_SSID-}"
WIFI_PASS="${WIFI_PASS-}"
WIFI_GATEWAY="${WIFI_GATEWAY:-$NET_SUBNET.1}"
WIFI_DNS="${WIFI_DNS:-}"
WIFI_COUNTRY="${WIFI_COUNTRY:-JP}"
WIFI_CON="ros2_ws-wifi"
PC_NUM=""
BENCH=""

# raspi-T<番号>CD を分解して PC_NUM と BENCH に入れる。形が違えば 1 を返す
parse_pc_name() {
  [[ "$1" =~ ^raspi-(T([0-9]{1,3})CD)$ ]] || return 1
  BENCH=${BASH_REMATCH[1]}
  PC_NUM=$((10#${BASH_REMATCH[2]}))
  # .1 はゲートウェイ、mqtt.host（100+番号）は 254 まで
  (( PC_NUM >= 2 && PC_NUM <= 154 ))
}

ask_inputs() {
  local need_pc=$1 need_wifi=$2 ans def
  if [ "$need_pc" = 1 ]; then
    def=${PC_NAME:-$(hostname)}
    if [ -z "$PC_NAME" ] && [ -t 0 ]; then
      read -rp "PC名 [$def]: " ans
      PC_NAME=${ans:-$def}
    else
      PC_NAME=$def
    fi
    until parse_pc_name "$PC_NAME"; do
      [ -t 0 ] || die "PC名 $PC_NAME は raspi-T<番号>CD（番号 2〜154）の形ではありません。PC_NAME=raspi-T43CD のように指定してください"
      read -rp "PC名は raspi-T<番号>CD（番号 2〜154）の形で入力してください: " PC_NAME
    done
    echo "  bench=$BENCH  固定IP / RestAPI.host=$NET_SUBNET.$PC_NUM  mqtt.host=$NET_SUBNET.$((100 + PC_NUM))"
  fi

  [ "$need_wifi" = 1 ] || return 0
  if [ -z "$WIFI_SSID_GIVEN" ] && [ -t 0 ]; then
    read -rp "接続する Wi-Fi の SSID（空なら Wi-Fi 設定をスキップ）: " WIFI_SSID
  fi
  [ -n "$WIFI_SSID" ] || return 0
  if [ -z "$WIFI_PASS_GIVEN" ] && [ -t 0 ]; then
    while :; do
      read -rsp "Wi-Fi のパスワード（空ならパスワードなし）: " WIFI_PASS; echo
      [ -z "$WIFI_PASS" ] && break
      if (( ${#WIFI_PASS} < 8 || ${#WIFI_PASS} > 64 )); then
        echo "  パスワードは 8〜63 文字です"; continue
      fi
      read -rsp "確認のためもう一度: " ans; echo
      [ "$ans" = "$WIFI_PASS" ] && break
      echo "  一致しません。もう一度入力してください"
    done
    read -rp "ゲートウェイ [$WIFI_GATEWAY]: " ans
    WIFI_GATEWAY=${ans:-$WIFI_GATEWAY}
  fi
}

# ---------------------------------------------------------------------------
step_hostname() {
  log "PC名を $PC_NAME に設定"
  if [ "$(hostname)" = "$PC_NAME" ]; then
    echo "  設定済みです"
    return
  fi
  if command -v raspi-config >/dev/null; then
    sudo raspi-config nonint do_hostname "$PC_NAME"
  else
    sudo hostnamectl set-hostname "$PC_NAME"
    sudo sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t$PC_NAME/" /etc/hosts
  fi
  warn "PC名の変更はすべてのプログラムには再起動後に反映されます"
}

# ---------------------------------------------------------------------------
# NetworkManager の keyfile として書き出す（パスワードをコマンドライン引数に出さないため）
kf_escape() { local v=${1//\\/\\\\}; printf '%s' "$v"; }

step_wifi() {
  if [ -z "$WIFI_SSID" ]; then
    log "Wi-Fi: SSID が未入力のためスキップ"
    return
  fi
  command -v nmcli >/dev/null || die "NetworkManager (nmcli) がありません"
  local ip="$NET_SUBNET.$PC_NUM" dns="${WIFI_DNS:-$WIFI_GATEWAY}" uuid
  local file="/etc/NetworkManager/system-connections/$WIFI_CON.nmconnection"
  log "Wi-Fi「${WIFI_SSID}」に固定IP ${ip}（ゲートウェイ ${WIFI_GATEWAY}）で接続する設定を作成"

  if command -v raspi-config >/dev/null; then
    sudo raspi-config nonint do_wifi_country "$WIFI_COUNTRY" || warn "Wi-Fi の国設定に失敗しました"
  fi
  sudo rfkill unblock wifi 2>/dev/null || true

  # 作り直しても同じ接続として扱われるよう UUID は引き継ぐ
  uuid=$(sudo nmcli -g connection.uuid con show "$WIFI_CON" 2>/dev/null) \
    || uuid=$(cat /proc/sys/kernel/random/uuid)
  {
    printf '[connection]\nid=%s\nuuid=%s\ntype=wifi\ninterface-name=wlan0\n' "$WIFI_CON" "$uuid"
    printf 'autoconnect=true\nautoconnect-priority=100\n\n'
    printf '[wifi]\nmode=infrastructure\nssid=%s\n\n' "$(kf_escape "$WIFI_SSID")"
    if [ -n "$WIFI_PASS" ]; then
      printf '[wifi-security]\nkey-mgmt=wpa-psk\npsk=%s\n\n' "$(kf_escape "$WIFI_PASS")"
    fi
    printf '[ipv4]\nmethod=manual\naddress1=%s/24,%s\ndns=%s;\n\n' "$ip" "$WIFI_GATEWAY" "$dns"
    printf '[ipv6]\nmethod=auto\n'
  } | sudo sh -c "umask 077; cat > '$file'"
  sudo nmcli con reload
  echo "  $file を作成（優先度 100 で自動接続）"

  if [ -n "${SSH_CONNECTION:-}" ]; then
    warn "SSH 接続中のため今は切り替えません。再起動すると $ip で接続します（今すぐ切り替えるなら: sudo nmcli con up ${WIFI_CON}）"
    return
  fi
  if sudo nmcli --wait 30 con up "$WIFI_CON"; then
    echo "  接続しました: wlan0 = $(ip -4 -o addr show wlan0 | awk '{print $4}' | head -1)"
  else
    warn "接続できませんでした。SSID・パスワード・ゲートウェイを確認し、bash ~/ros2_ws/setup_env.sh wifi で設定し直してください"
  fi
}

# ---------------------------------------------------------------------------
# 入力した PC名から config.json を設定する
step_config() {
  log "PC名 $PC_NAME から config.json を設定"
  local cfg="$WS/src/config.json"
  [ -f "$cfg" ] || die "$cfg がありません"
  cp "$cfg" "$cfg.bak-$(date +%Y%m%d%H%M%S)"
  /usr/bin/python3 - "$cfg" "$NET_SUBNET" "$PC_NUM" "$BENCH" <<'EOF'
import json, sys
path, subnet, num, bench = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
cfg = json.load(open(path))
before = (cfg['mqtt']['host'], cfg['RestAPI']['host'], cfg.get('bench'))
cfg['RestAPI']['host'] = f"{subnet}.{num}"
cfg['mqtt']['host'] = f"{subnet}.{100 + num}"
cfg['bench'] = bench
with open(path, 'w') as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False); f.write('\n')
for k, b, a in zip(('mqtt.host', 'RestAPI.host', 'bench'), before,
                   (cfg['mqtt']['host'], cfg['RestAPI']['host'], cfg['bench'])):
    print(f"  {k}: {b} -> {a}")
EOF
}

# ---------------------------------------------------------------------------
step_perms() {
  log "ros2_ws 直下の .sh に実行権限を付与"
  find "$WS" -maxdepth 1 -type f -name '*.sh' -print -exec chmod +x {} +
}

# ---------------------------------------------------------------------------
# 日本語入力: fcitx5 + Mozc。Raspberry Pi OS (labwc / Wayland) と X11 の両方に対応
step_ja() {
  log "日本語入力（fcitx5 + Mozc）を導入"
  sudo apt-get install -y fcitx5 fcitx5-mozc fcitx5-config-qt fcitx5-frontend-gtk3 \
    fcitx5-frontend-gtk4 fcitx5-frontend-qt5 im-config fonts-noto-cjk
  # X11 セッション用
  im-config -n fcitx5

  # labwc (Wayland) セッション用の環境変数と自動起動
  local labwc="$HOME/.config/labwc" kv
  mkdir -p "$labwc"
  touch "$labwc/environment" "$labwc/autostart"
  for kv in XMODIFIERS=@im=fcitx GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx SDL_IM_MODULE=fcitx; do
    grep -qx "$kv" "$labwc/environment" || echo "$kv" >> "$labwc/environment"
  done
  grep -q 'fcitx5' "$labwc/autostart" || echo 'fcitx5 -d --replace &' >> "$labwc/autostart"

  # 入力メソッドの並び（キーボード配列 + Mozc）。既存の設定があれば触らない
  local profile="$HOME/.config/fcitx5/profile" layout
  layout=$(. /etc/default/keyboard 2>/dev/null; echo "${XKBLAYOUT:-jp}" | cut -d, -f1)
  if [ ! -f "$profile" ]; then
    mkdir -p "$(dirname "$profile")"
    cat > "$profile" <<EOF
[Groups/0]
Name=Default
Default Layout=$layout
DefaultIM=mozc

[Groups/0/Items/0]
Name=keyboard-$layout
Layout=

[Groups/0/Items/1]
Name=mozc
Layout=

[GroupOrder]
0=Default
EOF
    echo "  $profile を作成（配列: ${layout}）"
  else
    echo "  $profile は既にあるので変更しません"
  fi
  warn "日本語入力は再ログイン（または再起動）後に有効になります。切替: Ctrl+Space / 半角全角"
}

# ---------------------------------------------------------------------------
step_terminator() {
  log "Terminator を設定"
  command -v terminator >/dev/null || sudo apt-get install -y terminator fonts-noto-cjk
  local dst="$HOME/.config/terminator/config"
  if [ -f "$dst" ] && ! cmp -s "$WS/terminator.conf" "$dst"; then
    cp "$dst" "$dst.bak-$(date +%Y%m%d%H%M%S)"
    echo "  既存の設定を $dst.bak-* に退避"
  fi
  install -D -m 644 "$WS/terminator.conf" "$dst"
  echo "  レイアウト video: bash ~/ros2_ws/start.sh で起動"
}

# ---------------------------------------------------------------------------
# XDG autostart は labwc (Wayland) と X11 (LXDE) の両方で読まれる
step_autostart() {
  log "ログイン時に start.sh を自動起動するよう設定"
  local dst="$HOME/.config/autostart/ros2_ws.desktop"
  mkdir -p "$(dirname "$dst")"
  cat > "$dst" <<EOF
[Desktop Entry]
Type=Application
Name=ros2_ws
Comment=ログイン時に terminator のレイアウト video を起動
Exec=/bin/bash -c "sleep 5; exec $WS/start.sh"
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
  echo "  $dst を作成"
  warn "電源投入だけで起動させるには、デスクトップへの自動ログインを有効にしてください（sudo raspi-config → System Options → Boot / Auto Login）"
}

# ---------------------------------------------------------------------------
# /opt/ros/jazzy を tar に固める。rosdep が入れた apt パッケージの一覧も同梱する
step_ros2pack() {
  [ -f "$ROS_PREFIX/setup.bash" ] || die "$ROS_PREFIX に ROS 2 がありません。先に ros2 ステップを実行してください"
  log "rosdep が必要とする apt パッケージの一覧を作成"
  local rosdep out="$HOME/$ROS_TARBALL_NAME"
  rosdep=$(command -v rosdep || echo "$HOME/.local/bin/rosdep")
  if [ -d "$ROS_SRC/src" ] && [ -x "$rosdep" ]; then
    { "$rosdep" install -s --reinstall --from-paths "$ROS_SRC/src" --ignore-src -r \
        --rosdistro "$ROS_DISTRO" --os=debian:bookworm --skip-keys "$ROS_SKIP_KEYS" 2>/dev/null || true; } \
      | awk '/apt-get install/{print $NF}' | sort -u > "$ROS_PREFIX/apt-deps.txt"
    echo "  $(wc -l < "$ROS_PREFIX/apt-deps.txt") パッケージ → $ROS_PREFIX/apt-deps.txt"
  else
    warn "$ROS_SRC/src か rosdep がないため apt-deps.txt を作れません"
  fi

  log "$ROS_PREFIX を $out に固める"
  command -v zstd >/dev/null || sudo apt-get install -y zstd
  tar -C "$ROS_PREFIX" -I 'zstd -T0 -10' -cf "$out.part" . && mv "$out.part" "$out"
  ls -lh "$out"
  cat <<EOF

  GitHub Release に置くには（gh にログイン済みの Pi で）:
    gh release create $ROS_RELEASE_TAG "$out" -R sastles-com/ros2_ws \\
      --title "ROS 2 $ROS_DISTRO (trixie / aarch64)" --notes "setup_env.sh ros2 が使うビルド済み ROS 2"
  更新するとき:
    gh release upload $ROS_RELEASE_TAG "$out" -R sastles-com/ros2_ws --clobber
  USB などで渡すとき:
    ROS_TARBALL=/media/\$USER/USB/$ROS_TARBALL_NAME bash ~/ros2_ws/setup_env.sh ros2
EOF
}

# ---------------------------------------------------------------------------
step_check() {
  log "動作確認"
  set +eu
  [ -f "$ROS_PREFIX/setup.bash" ] && source "$ROS_PREFIX/setup.bash" || warn "$ROS_PREFIX/setup.bash がありません"
  source "$WS/.venv/bin/activate"
  local ok=0
  for mod in rclpy cv_bridge sensor_msgs.msg picamera2 libcamera cv2 numpy pandas PIL \
             paho.mqtt.client requests fastapi uvicorn pyocr; do
    if python -c "import $mod" 2>/dev/null; then
      printf '  [ok] %s\n' "$mod"
    else
      printf '  [NG] %s\n' "$mod"; ok=1
    fi
  done
  python -c "import pyocr; t=pyocr.get_available_tools(); print('  pyocr tools:', [x.get_name() for x in t])"
  command -v tesseract >/dev/null && echo "  tesseract: $(tesseract --version 2>&1 | head -1)" || { echo "  [NG] tesseract"; ok=1; }
  systemctl is-active --quiet mosquitto && echo "  [ok] mosquitto 稼働中" || { echo "  [NG] mosquitto 停止中"; ok=1; }
  [ -f "$WS/src/calib_files/calibration.pkl" ] && echo "  [ok] calibration.pkl" || { echo "  [NG] calibration.pkl なし"; ok=1; }

  local ip
  ip=$(hostname -I | awk '{print $1}')
  echo
  echo "  この Pi の IP: $ip"
  python - "$WS/src/config.json" "$ip" <<'EOF'
import json, sys
cfg = json.load(open(sys.argv[1])); ip = sys.argv[2]
for key in ("mqtt", "RestAPI"):
    host = cfg.get(key, {}).get("host")
    mark = "ok" if host in (ip, "localhost", "127.0.0.1") else "要確認"
    print(f"  [{mark}] config.json {key}.host = {host}")
EOF
  set -eu
  [ $ok -eq 0 ] && log "確認完了" || warn "NG の項目があります"
}

# ---------------------------------------------------------------------------
ALL_STEPS="hostname wifi apt mosquitto venv ros2 config perms ja terminator autostart check ros2pack"
steps=("$@")
[ ${#steps[@]} -eq 0 ] && steps=(hostname wifi apt mosquitto venv ros2 config perms ja terminator autostart check)

need_pc=0 need_wifi=0
for s in "${steps[@]}"; do
  [[ " $ALL_STEPS " == *" $s "* ]] || die "不明なステップ: ${s}（${ALL_STEPS}）"
  case "$s" in
    hostname|config) need_pc=1 ;;
    wifi) need_pc=1; need_wifi=1 ;;
  esac
done
ask_inputs "$need_pc" "$need_wifi"

for s in "${steps[@]}"; do
  "step_$s"
done
