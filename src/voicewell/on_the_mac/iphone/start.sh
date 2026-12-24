#!/usr/bin/env bash
# Starts the finger on the iPhone $3, in place of any other, and leaves it running, asking at the address $2 what to do. The
# folder $1 gets Apple's own empty test runner app, with finger.swift built in, and the file xcodebuild starts it by.
set -euo pipefail
cd "$(dirname "$0")"
platform="$(xcode-select -p)/Platforms/iPhoneSimulator.platform/Developer"
runner=$1/Finger-Runner.app
test=$runner/PlugIns/Finger.xctest

pkill -f "$1/finger.xctestrun" || true
# Every run opens a tab, and Safari would keep them all.
xcrun simctl terminate "$3" com.apple.mobilesafari 2>/dev/null || true
home=$(xcrun simctl getenv "$3" HOME)
rm -f "$home"/Library/Safari/SafariTabs.db*
rm -rf "$1"
mkdir -p "$1"
cp -R "$platform/Library/Xcode/Agents/XCTRunner.app" "$runner"
mkdir -p "$test"
mv "$runner/XCTRunner" "$runner/Finger-Runner"
for key in CFBundleExecutable CFBundleName; do plutil -replace "$key" -string Finger-Runner "$runner/Info.plist"; done
plutil -replace CFBundleIdentifier -string local.finger.runner "$runner/Info.plist"
xcrun --sdk iphonesimulator swiftc -swift-version 5 -target arm64-apple-ios17.0-simulator -module-name Finger \
  -emit-library -Xlinker -bundle -F "$platform/Library/Frameworks" -I "$platform/usr/lib" -L "$platform/usr/lib" \
  -framework XCTest -framework XCUIAutomation finger.swift -o "$test/Finger"
plutil -create xml1 "$test/Info.plist"
for entry in CFBundleExecutable=Finger CFBundleIdentifier=local.finger CFBundleName=Finger CFBundlePackageType=BNDL \
  CFBundleVersion=1 CFBundleShortVersionString=1 MinimumOSVersion=17.0; do
  plutil -insert "${entry%%=*}" -string "${entry#*=}" "$test/Info.plist"
done
codesign --force --sign - "$test"
codesign --force --sign - --entitlements "$runner/RunnerEntitlements.plist" "$runner"

cat >"$1/finger.xctestrun" <<X
<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>Finger</key><dict>
<key>TestHostPath</key><string>__TESTROOT__/Finger-Runner.app</string>
<key>TestBundlePath</key><string>__TESTHOST__/PlugIns/Finger.xctest</string>
<key>TestHostBundleIdentifier</key><string>local.finger.runner</string>
<key>IsUITestBundle</key><true/><key>IsXCTRunnerHostedTestBundle</key><true/>
<key>UseUITargetAppProvidedByTests</key><true/><key>SystemAttachmentLifetime</key><string>keepNever</string>
<key>TestingEnvironmentVariables</key><dict><key>FINGER_ASKS</key><string>$2</string>
<key>DYLD_FRAMEWORK_PATH</key><string>__TESTROOT__:__PLATFORMS__/iPhoneSimulator.platform/Developer/Library/Frameworks:__PLATFORMS__/iPhoneSimulator.platform/Developer/Library/PrivateFrameworks</string>
<key>DYLD_LIBRARY_PATH</key><string>__TESTROOT__:__PLATFORMS__/iPhoneSimulator.platform/Developer/usr/lib</string>
</dict></dict></dict></plist>
X

xcodebuild test-without-building -xctestrun "$1/finger.xctestrun" -destination "id=$3" -derivedDataPath "$1/derived" \
  -collect-test-diagnostics never </dev/null >"$1/log" 2>&1 &
