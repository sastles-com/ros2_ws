#!/usr/bin/env bash
# ros2_ws 一括環境構築スクリプト（Raspberry Pi / Debian 13 trixie / aarch64 向け）
#
# 使い方:
#   bash ~/ros2_ws/setup_env.sh            # 全ステップ実行
#   bash ~/ros2_ws/setup_env.sh apt venv   # 指定ステップのみ実行
#
# ステップ: apt mosquitto venv ros2 config check
#   apt        システムパッケージ（Mosquitto, Tesseract, Picamera2, OpenCV, ビルドツール）
#   mosquitto  mosquitto.conf を配置してサービスを有効化
#   venv       .venv を --system-site-packages 付きで作り直し、pip パッケージを導入
#   ros2       ROS 2 Jazzy (ros_base + cv_bridge) をソースビルドして /opt/ros/jazzy に導入（数時間）
#   config     PC名（例: raspi-T43CD）から src/config.json を設定
#              bench=T43CD、RestAPI.host=192.168.11.43、mqtt.host=192.168.11.143
#   check      import と各サービスの確認
#
# 何度実行しても同じ結果になるように作っています（済んでいるものはスキップ）。

set -euo pipefail

WS="$HOME/ros2_ws"
ROS_DISTRO=jazzy
ROS_PREFIX=/opt/ros/$ROS_DISTRO
ROS_SRC="$HOME/ros2_${ROS_DISTRO}"
LOG_DIR="$WS/setup_logs"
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
    terminator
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
step_ros2() {
  if [ -f "$ROS_PREFIX/setup.bash" ]; then
    log "ROS 2 $ROS_DISTRO は導入済み（$ROS_PREFIX）。スキップします"
    return
  fi
  log "ROS 2 $ROS_DISTRO をソースビルド（ros_base + cv_bridge）。数時間かかります"

  # ビルドツールは venv ではなくシステムの Python で動かす（venv 有効のまま実行されても外す）
  local PY=/usr/bin/python3
  unset VIRTUAL_ENV PYTHONHOME
  export PATH="$HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
  hash -r

  # ROS のビルド時に使う Python ライブラリ（trixie の apt にある）
  sudo apt-get install -y python3-empy python3-catkin-pkg python3-rospkg \
    python3-rosdistro python3-lark python3-yaml python3-setuptools \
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
    --os=debian:bookworm --skip-keys "fastcdr rti-connext-dds-6.0.1 urdfdom_headers" \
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
# PC名 raspi-T<番号>CD の <番号> から config.json を設定する
#   RestAPI.host = 192.168.11.<番号>、mqtt.host = 192.168.11.<100+番号>、bench = T<番号>CD
CONFIG_SUBNET="${CONFIG_SUBNET:-192.168.11}"
step_config() {
  log "PC名から config.json を設定"
  local cfg="$WS/src/config.json" host
  host=$(hostname)
  [ -f "$cfg" ] || die "$cfg がありません"
  cp "$cfg" "$cfg.bak-$(date +%Y%m%d%H%M%S)"
  /usr/bin/python3 - "$cfg" "$host" "$CONFIG_SUBNET" <<'EOF'
import json, re, sys
path, host, subnet = sys.argv[1:4]
m = re.search(r'(\d+)', host)
if not m:
    sys.exit(f"PC名 {host} に番号がありません（例: raspi-T43CD）")
num = int(m.group(1))
if not 1 <= num <= 154:
    sys.exit(f"番号 {num} では mqtt.host（100+番号）が 254 を超えます")
cfg = json.load(open(path))
before = (cfg['mqtt']['host'], cfg['RestAPI']['host'], cfg.get('bench'))
cfg['RestAPI']['host'] = f"{subnet}.{num}"
cfg['mqtt']['host'] = f"{subnet}.{100 + num}"
cfg['bench'] = host.split('-', 1)[-1]
with open(path, 'w') as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False); f.write('\n')
for k, b, a in zip(('mqtt.host', 'RestAPI.host', 'bench'), before,
                   (cfg['mqtt']['host'], cfg['RestAPI']['host'], cfg['bench'])):
    print(f"  {k}: {b} -> {a}")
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
steps=("$@")
[ ${#steps[@]} -eq 0 ] && steps=(apt mosquitto venv ros2 config check)
for s in "${steps[@]}"; do
  case "$s" in
    apt|mosquitto|venv|ros2|config|check) "step_$s" ;;
    *) die "不明なステップ: $s（apt mosquitto venv ros2 config check）" ;;
  esac
done
