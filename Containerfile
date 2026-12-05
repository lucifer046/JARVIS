# Jarvis in a container (D249): ghcr.io/lucifer046/jarvis, the package on the repository's GitHub page.
#
# Jarvis installed in a clean Arch Linux, exactly as a user installs it: install.sh downloads the public `main`
# branch from GitHub, so nothing from the computer that builds the image goes in. For developers and contributors:
# run the tests in a clean system, try the commands, see that a fresh install works. It is not a working assistant:
# a container has no microphone, no Hyprland desktop and no screen to control.
#
#   podman run --rm ghcr.io/lucifer046/jarvis                    # jarvis doctor: what this system has and lacks
#   podman run --rm ghcr.io/lucifer046/jarvis uv run pytest -q    # the automated tests
#   podman run --rm -it ghcr.io/lucifer046/jarvis bash            # look around
#
# Build (the maintainer, for a release): podman build -f Containerfile --build-arg VERSION=0.1.29 \
#   -t ghcr.io/lucifer046/jarvis:0.1.29 -t ghcr.io/lucifer046/jarvis:latest <an empty folder>
FROM docker.io/library/archlinux:latest

ARG VERSION=0.1.29
# the source label links the image to the repository, so it shows under its Packages
LABEL org.opencontainers.image.title="Jarvis" \
      org.opencontainers.image.description="Jarvis, a voice assistant for Linux desktops, installed in Arch Linux: run its tests and commands in a clean system" \
      org.opencontainers.image.source="https://github.com/lucifer046/JARVIS" \
      org.opencontainers.image.url="https://github.com/lucifer046/JARVIS" \
      org.opencontainers.image.documentation="https://github.com/lucifer046/JARVIS/blob/main/docs/USER-MANUAL.md" \
      org.opencontainers.image.licenses="MIT OR GPL-3.0-only" \
      org.opencontainers.image.version="${VERSION}"

# 1. what install.sh needs before it starts (sudo, curl) and a normal user: install.sh never runs as root
RUN pacman -Syu --noconfirm --needed sudo curl && pacman -Scc --noconfirm \
 && useradd -m jarvis && echo 'jarvis ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/jarvis
USER jarvis
WORKDIR /home/jarvis
# a login would set these; a build step doesn't (F325: install.sh read $USER)
ENV USER=jarvis HOME=/home/jarvis

# 2. the install a user runs, without the wizard (it asks questions) and the speech models (2 GB, only for talking);
#    then the package cache is emptied so the image stays small
RUN curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash -s -- --no-wizard --no-models \
 && sudo pacman -Scc --noconfirm && rm -rf ~/.cache/uv ~/.npm

ENV PATH="/home/jarvis/.local/bin:${PATH}"
WORKDIR /home/jarvis/.local/share/jarvis
CMD ["jarvis", "doctor"]
