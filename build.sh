#!/bin/bash
# Build in a temporary directory. Never replace an application in /Applications.
set -euo pipefail
cd "$(dirname "$0")"
root="$PWD"
mkdir -p .build
work=$(mktemp -d "$root/.build/run.XXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
app="$work/Agents Watch.app"
b="$app/Contents"
f="$b/Frameworks"
mkdir -p "$f" "$b/MacOS" "$b/Resources" Watch.iconset
pkg="$root/.build/python-3.14.11.pkg"
digest=ce89b7aaf6567e80fb08ff2e99626c5779ebf40cba81bcae477060a4b7eefbf9

echo "Checking Python runtime"
if [[ ! -f "$pkg" ]]; then
    curl -fL --retry 2 --proto '=https' --proto-redir '=https' \
        https://www.python.org/ftp/python/3.14.11/python-3.14.11-macos11.pkg -o upstream.pkg
    echo "$digest  upstream.pkg" | shasum -a 256 -c -
    mv upstream.pkg "$pkg"
fi
echo "$digest  $pkg" | shasum -a 256 -c -
pkgutil --check-signature "$pkg" > signature.txt
pkgutil --expand-full "$pkg" upstream
p=upstream/Python_Framework.pkg/Payload/Versions/3.14
cp "$p/lib/python3.14/LICENSE.txt" "$b/Resources/Python-LICENSE.txt"
cp "$p/Python" "$f/libPython.dylib"
chmod u+w "$f/libPython.dylib"
codesign --remove-signature "$f/libPython.dylib"
install_name_tool -id @executable_path/../Frameworks/libPython.dylib "$f/libPython.dylib"
for name in _bisect _blake2 _bz2 _csv _decimal _heapq _json _lzma _md5 _pickle \
    _posixsubprocess _random _sha1 _sha2 _sha3 _sqlite3 _struct array binascii \
    fcntl grp math select termios unicodedata zlib; do
    cp "$p"/lib/python3.14/lib-dynload/"$name".cpython-314-darwin.so "$f/$name.so"
done
for lib in "$f"/*; do
    codesign --force --sign - --timestamp=none --options runtime "$lib" 2>>signing.log || { cat signing.log; exit 1; }
done
/usr/bin/python3 -I -B "$root/scripts/bundle.py" "$p/lib/python3.14" "$b/Resources"
xcrun clang -arch arm64 -arch x86_64 -mmacosx-version-min=15.0 -O2 \
    -I"$p/include/python3.14" "$root/native/core.c" "$f/libPython.dylib" -o "$b/MacOS/WatchCollector"
codesign --force --sign - --timestamp=none "$b/MacOS/WatchCollector"

echo "Compiling universal app"
for arch in arm64 x86_64; do
    xcrun swiftc -target "$arch-apple-macosx15.0" -swift-version 6 -parse-as-library \
        -O -whole-module-optimization "$root"/native/*.swift -o "App-$arch"
done
xcrun lipo -create App-arm64 App-x86_64 -output "$b/MacOS/AgentsWatch"
xcrun swift "$root/scripts/icon.swift"
iconutil -c icns Watch.iconset -o "$b/Resources/Watch.icns"
for language in en ru; do
    mkdir -p "$b/Resources/$language.lproj"
    strings="$root/native/$language.lproj/Localizable.strings"
    plutil -lint "$strings"
    cp "$strings" "$b/Resources/$language.lproj/"
done
cp "$root/native/Info.plist" "$b/Info.plist"
codesign --force --options runtime --sign - --timestamp=none "$app"
codesign --verify --strict --deep "$app"
mkdir empty
env -i HOME="$work/empty" PATH=/usr/bin:/bin:/usr/sbin:/sbin \
    "$b/MacOS/WatchCollector" factory-off > report.json
/usr/bin/python3 -I -B "$root/scripts/check.py" "$app" report.json

if [[ -e "$root/.build/Agents Watch.app" ]]; then
    mv "$root/.build/Agents Watch.app" "$work/previous.app"
fi
mv "$app" "$root/.build/"
echo "Built $root/.build/Agents Watch.app"
