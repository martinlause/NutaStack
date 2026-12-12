# Open NutaStack desktop.4 on macOS

Download the ZIP for your Mac and its matching `.zip.sha256` file from the [GitHub release](https://github.com/martinlause/NutaStack/releases/tag/v0.2.1-desktop.4). Choose `macOS-arm64` for Apple Silicon or `macOS-x64` for Intel.

## Allow this app in System Settings

1. Unzip the download and try to open NutaStack. Choose **Cancel** when macOS displays the warning.
2. Open **System Settings → Privacy & Security**. If **Open Anyway** appears for NutaStack, select it and confirm. [Apple instructions](https://support.apple.com/en-us/102445)

## If macOS says the app is damaged and offers no exception

Keep both downloaded files under their original names in `Downloads`. For Intel, replace `arm64` with `x64` in the commands.

```sh
cd ~/Downloads
shasum -a 256 -c NutaStack-0.2.1-desktop.4-macOS-arm64.zip.sha256
```

Continue only if the checksum reports `OK`.

```sh
mkdir -p ~/Applications
destination=$(mktemp -d "$HOME/Applications/NutaStack-desktop.4.XXXXXX")
ditto -x -k "$HOME/Downloads/NutaStack-0.2.1-desktop.4-macOS-arm64.zip" "$destination"
codesign --verify --deep --strict --verbose=2 "$destination/NutaStack.app"
```

If the signature check succeeds, remove the download quarantine attribute from this verified copy, if present, and launch the app. Gatekeeper remains enabled system-wide.

```sh
if xattr -r "$destination/NutaStack.app" | grep -q 'com.apple.quarantine'; then
  xattr -dr com.apple.quarantine "$destination/NutaStack.app"
fi
open "$destination/NutaStack.app"
```

## Terminal shortcut for a previously verified download

If you already verified the ZIP as shown above and extracted the app into `Downloads`, use the following command. Adjust the path if Finder gave the app a different name.

```sh
app="$HOME/Downloads/NutaStack.app"
codesign --verify --deep --strict "$app" &&
  xattr -dr com.apple.quarantine "$app" &&
  open "$app"
```

Regular macOS distribution uses Developer ID signing and Apple notarization. [Apple on Gatekeeper](https://support.apple.com/en-us/102445)

[Deutsche Anleitung](macos-de.md)
