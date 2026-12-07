#!/usr/bin/env bash
source /opt/ros/jazzy/setup.bash
cd ~/ros2_ws/src

VIDEO_FILE=${1:-dummy.mp4}
LOOP=true

for arg in "$@"; do
  case $arg in
    --no-loop) LOOP=false ;;
  esac
done

python3 dummy_camera_publisher.py --ros-args -p video_file:="$VIDEO_FILE" -p loop:="$LOOP"
