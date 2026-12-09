# Android APK Install Guide

GitHub Actions builds a signed **release** APK with the JavaScript bundle embedded. The app works fully offline: lessons, quizzes, charts, paper trading, calculators, the strategy lab, journal, and goals all run on the phone and are saved on the device. A server is optional and can be set later in **Me → Settings**.

## One-time setup: signing key

Android only installs an update over an existing app if both are signed with the same key. Create one key, keep a private backup, and store it as repository secrets. If the key is lost, the next APK cannot update the installed app; uninstall first, which erases on-device progress.

```sh
keytool -genkeypair -v -keystore rbuta.keystore -alias rbuta \
  -keyalg RSA -keysize 4096 -validity 10000
base64 -w0 rbuta.keystore > keystore.base64
```

In **Settings → Secrets and variables → Actions → Secrets**, add:

| Secret | Value |
| --- | --- |
| `RBUTA_KEYSTORE_BASE64` | contents of `keystore.base64` |
| `RBUTA_KEYSTORE_PASSWORD` | keystore password |
| `RBUTA_KEY_ALIAS` | `rbuta` |
| `RBUTA_KEY_PASSWORD` | key password |

Delete `keystore.base64` afterwards and keep `rbuta.keystore` outside the repository. Both file types are already listed in `.gitignore`.

## Release a version

Push a semantic-version tag. The tag sets the visible version and Android `versionCode` (`v1.2.3` → `1002003`), preserving semantic version order for Android updates. Components are limited to major < 2100 and minor/patch < 1000:

```sh
git tag v1.0.0
git push origin v1.0.0
```

The workflow typechecks the app, builds `rbuta-1.0.0.apk` plus a `.sha256` checksum, and attaches both to a GitHub Release. Tag builds fail if the signing secrets are missing, so releases are never signed with a throwaway key.

For a quick test build, run **Actions → Android APK → Run workflow** and download the `rbuta-android` artifact. Manual builds use the base app version and are disposable; uninstall any existing Rbuta install before installing one. Without signing secrets, the test build also uses a throwaway key.

Optionally set a default HTTPS server URL with the workflow input or the `EXPO_PUBLIC_API_URL` repository variable. It can always be changed in the app.

## Install on Android

1. On the phone, open the GitHub Release page and download `rbuta-<version>.apk`.
2. Open the file. If Android asks, allow the browser or file manager to **Install unknown apps**, then tap **Install**. Play Protect may warn about an app from outside the Play Store; review the warning before choosing whether to install.
3. Rbuta appears in the launcher with its own icon and opens without any server.

To update, install the newer release APK over the existing app. Progress is kept as long as both APKs use the same signing key.

## Optional server

The signed APK allows only HTTPS. To use server-backed accounts, cited library search, or daily research, deploy the API behind HTTPS and enter its base URL, without `/v1`, in **Me → Settings**. The app checks `/health` before saving the URL.

## Security and scope

This APK is intended for personal sideloading, not the Play Store. Cleartext HTTP and Android cloud backup are disabled, and the app requests no runtime permissions. On-device data is not encrypted by the app and is removed on uninstall. All prices are simulated for fictional instruments; the app places no real trades and is not investment advice. The workflow does not deploy the API.
