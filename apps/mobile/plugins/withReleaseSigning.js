const { withAppBuildGradle } = require('expo/config-plugins');

// Signs release builds with a private keystore when CI provides one; otherwise Expo's default signing is kept.
module.exports = function withReleaseSigning(config) {
  return withAppBuildGradle(config, (mod) => {
    if (!process.env.RBUTA_KEYSTORE_PATH) return mod;
    let gradle = mod.modResults.contents;
    if (gradle.includes('RBUTA_KEYSTORE_PATH')) return mod;

    const release = `
        release {
            storeFile file(System.getenv("RBUTA_KEYSTORE_PATH"))
            storePassword System.getenv("RBUTA_KEYSTORE_PASSWORD")
            keyAlias System.getenv("RBUTA_KEY_ALIAS")
            keyPassword System.getenv("RBUTA_KEY_PASSWORD")
        }`;
    gradle = gradle.replace(/signingConfigs\s*\{/, (match) => `${match}${release}`);
    gradle = gradle.replace(
      /(buildTypes\s*\{[\s\S]*?\brelease\s*\{[\s\S]*?)signingConfig signingConfigs\.debug/,
      '$1signingConfig signingConfigs.release',
    );
    if (!gradle.includes('signingConfigs.release')) {
      throw new Error('Could not apply release signing: the Android build.gradle template changed.');
    }
    mod.modResults.contents = gradle;
    return mod;
  });
};
