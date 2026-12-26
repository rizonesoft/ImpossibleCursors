FROM fedora:43
RUN dnf -y -q --setopt=install_weak_deps=False install kwin-wayland plasma-workspace kf6-kconfig dbus-daemon adwaita-cursor-theme strace procps-ng python3 curl tar findutils diffutils util-linux && dnf clean all && setcap -r /usr/bin/kwin_wayland
