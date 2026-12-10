"""Single source of the application version (extension/manifest.json must match)."""
VERSION = '5.8.2'
SHORT_VERSION = VERSION[:-2] if VERSION.endswith('.0') else VERSION
