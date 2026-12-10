# Builds BurrTools' command-line solver (burrTxt) for use as an outside oracle.
# BurrTools is GPL software; this image is a local tool and nothing from it is
# copied into the repository.
#   docker build -t burrtools-src ml/tools/burrtools
FROM debian:trixie-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    ca-certificates git build-essential meson ninja-build cmake pkg-config \
    zlib1g-dev libpng-dev libfltk1.3-dev libboost-all-dev libgl-dev \
    libglu1-mesa-dev freeglut3-dev python3 > /dev/null
RUN git clone --depth 1 https://github.com/burr-tools/burr-tools /src
WORKDIR /src
RUN meson setup build -Dpython=disabled -Dqt_gui=disabled > /tmp/setup.log 2>&1 \
    && ninja -C build burrTxt > /tmp/build.log 2>&1
