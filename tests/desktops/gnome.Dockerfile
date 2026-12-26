FROM fedora:43
RUN dnf -y -q --setopt=install_weak_deps=False install gnome-shell gsettings-desktop-schemas glib2 dbus-daemon adwaita-cursor-theme strace procps-ng python3-dbusmock python3 curl tar findutils diffutils util-linux && dnf clean all
