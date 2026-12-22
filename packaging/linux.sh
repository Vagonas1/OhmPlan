#!/bin/bash
# Makes the Linux packages from the folder PyInstaller made:
#   packaging/linux.sh <folder with OhmPlan/> <folder for the packages>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
app=$(cd "$1/OhmPlan" && pwd)
mkdir -p "$2"
out=$(cd "$2" && pwd)
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$here/../src/ohmplan/__init__.py")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# The files as they lie on the computer afterwards
root=$work/root
install -d "$root/opt" "$root/usr/bin" "$root/usr/share/doc/ohmplan"
cp -a "$app" "$root/opt/ohmplan"
ln -s /opt/ohmplan/ohmplan "$root/usr/bin/ohmplan"
install -Dm644 "$here/ohmplan.desktop" "$root/usr/share/applications/ohmplan.desktop"
install -Dm644 "$here/icon/ohmplan.svg" "$root/usr/share/icons/hicolor/scalable/apps/ohmplan.svg"
install -Dm644 "$here/../src/ohmplan/resources/icon.png" \
    "$root/usr/share/icons/hicolor/256x256/apps/ohmplan.png"
cat "$here/../LICENSE" "$here/THIRD-PARTY.txt" > "$root/usr/share/doc/ohmplan/copyright"
chmod -R u=rwX,go=rX "$root"

# Debian, Ubuntu, Linux Mint
deb=$work/deb
cp -a "$root" "$deb"
install -d "$deb/DEBIAN"
cat > "$deb/DEBIAN/control" <<EOF
Package: ohmplan
Version: $version
Section: electronics
Priority: optional
Architecture: amd64
Depends: libc6 (>= 2.35), libegl1, libgl1, libfontconfig1, libdbus-1-3, libxkbcommon0
Installed-Size: $(du -sk "$root" | cut -f1)
Maintainer: OhmPlan <https://github.com/Vagonas1/OhmPlan/issues>
Homepage: https://github.com/Vagonas1/OhmPlan
Description: Simple editor for electrical schematics
 Draw circuit diagrams on a grid, place symbols from your own libraries, and
 print clean pages with a frame and title block.
EOF
dpkg-deb --root-owner-group --build "$deb" "$out/ohmplan_${version}_amd64.deb" > /dev/null &
deb_job=$!

# Fedora, openSUSE
cat > "$work/ohmplan.spec" <<EOF
Name: ohmplan
Version: $version
Release: 1
Summary: Simple editor for electrical schematics
License: MIT AND LGPL-3.0-only AND PSF-2.0
URL: https://github.com/Vagonas1/OhmPlan
AutoReqProv: no
Requires: libEGL.so.1()(64bit), libGL.so.1()(64bit), libfontconfig.so.1()(64bit)
Requires: libdbus-1.so.3()(64bit), libxkbcommon.so.0()(64bit)
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
%description
Draw circuit diagrams on a grid, place symbols from your own libraries, and
print clean pages with a frame and title block.
%install
cp -a "$root/." %{buildroot}
%files
/opt/ohmplan
/usr/bin/ohmplan
/usr/share/applications/ohmplan.desktop
/usr/share/icons/hicolor/scalable/apps/ohmplan.svg
/usr/share/icons/hicolor/256x256/apps/ohmplan.png
/usr/share/doc/ohmplan
EOF
rpmbuild -bb --quiet --target x86_64 --define "_topdir $work/rpm" --define "_dbpath $work/rpmdb" --define "_rpmdir $out" \
    --define "_rpmfilename ohmplan-$version.x86_64.rpm" "$work/ohmplan.spec" &
rpm_job=$!

# Any other Linux: unpack and start OhmPlan/ohmplan
tar -czf "$out/ohmplan-$version-linux-x86_64.tar.gz" --owner=0 --group=0 -C "$(dirname "$app")" OhmPlan
wait $deb_job
wait $rpm_job
