FROM cursors-plasma
RUN dnf -y -q --setopt=install_weak_deps=False install plasma-systemsettings plasma-desktop plasma-integration xorg-x11-server-Xvfb xdotool at-spi2-core python3-pyatspi breeze-icon-theme kde-cli-tools ImageMagick google-noto-sans-fonts qt6-qtwayland libX11 libXfixes && dnf clean all && useradd --create-home person
USER person
ENV HOME=/home/person
