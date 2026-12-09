// CI supplies the version from the git tag; local builds keep app.json values.
module.exports = ({ config }) => ({
  ...config,
  version: process.env.RBUTA_VERSION || config.version,
  android: {
    ...config.android,
    versionCode: process.env.RBUTA_VERSION_CODE ? Number(process.env.RBUTA_VERSION_CODE) : config.android.versionCode,
  },
});
