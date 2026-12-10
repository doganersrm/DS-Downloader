<div align="center">
  <img src="assets/lightning.png" alt="DS Downloader logo" width="90" />
  <h1>DS Downloader</h1>
  <p><strong>Parallel downloads. One clean interface.</strong></p>
  <p>A free, open-source download manager for Windows, powered by aria2.</p>
  <a href="https://github.com/doganersrm/DS-Downloader/releases/latest"><img alt="Latest version" src="https://img.shields.io/github/v/release/doganersrm/DS-Downloader?label=version&style=flat-square&color=38BDF8" /></a>
  <img alt="Windows 10/11" src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078D4?style=flat-square" />
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-2EA043?style=flat-square" /></a>
  <br /><br />
  <a href="https://github.com/doganersrm/DS-Downloader/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Download%20for%20Windows-Latest%20release-0E7490?style=for-the-badge" /></a>
  <p><a href="https://github.com/doganersrm/DS-Downloader/releases">Releases</a> · <a href="#installation">Installation</a> · <a href="#browser-integration">Browser integration</a> · <a href="README.md">Türkçe</a></p>
</div>

---

## Why DS Downloader?

The project started when a friend told me that downloading an Ubuntu ISO would take an hour, despite having a 1 Gbit/s internet connection. I demonstrated parallel downloading with aria2, but he did not want to run terminal commands every time. With GPT's help, I began turning that workflow into an accessible desktop application.

DS Downloader combines an established open-source download engine with a compact interface and browser integration.

## Screenshots

<p align="center"><img src="docs/screenshots/main-window.png" alt="Main download window showing progress, speed, ETA and 16 connections" width="900" /></p>

<table>
  <tr><th width="50%">System tray · DS / LIVE</th><th width="50%">Chrome / Edge extension</th></tr>
  <tr>
    <td align="center"><img src="docs/screenshots/quick-view.png" alt="Compact system tray panel" width="270" /></td>
    <td align="center"><img src="docs/screenshots/browser-extension.png" alt="Browser extension and duplicate-download warning" width="309" /></td>
  </tr>
  <tr><td>Monitor and manage active downloads without opening the main window.</td><td>Capture downloads, discover file links, or submit a URL manually.</td></tr>
</table>

*Screenshots of the actual app with Turkish UI labels. Displayed speeds are examples, not guaranteed performance.*

## Features

- Up to 16 parallel connections per file, segmented downloading and automatic assembly.
- Pause, resume, download queue, SQLite history, duplicate-URL protection.
- Real-time download speed graph, progress, ETA and active connection count.
- Compact dark desktop interface, background operation and a system tray quick view.
- Chrome and Edge integration: automatic capture, link buttons, context menu and page link discovery.
- Optional deletion of partial files and aria2 resume data when cancelling a download.

## Installation

**Requirements:** Windows 10/11 and internet access. WinGet is required for automatic installation of missing Python or aria2 components.

1. [Open the latest release](https://github.com/doganersrm/DS-Downloader/releases/latest) and download `DS_Downloader_v….zip` from **Assets**.
2. Extract the entire ZIP archive.
3. Run `Kurulum.bat` to install dependencies, build the Windows executables locally and register the browser native messaging host.
4. Open DS Downloader from the desktop or Start menu shortcut.

The archive does **not** contain prebuilt EXE or MSI installers. Browser extensions require an additional first-time manual installation.

Installation directory: `%LOCALAPPDATA%\Programs\DSDownloader`. Downloads are saved to the Windows Downloads folder by default and can be redirected in Settings.

## Browser integration

In the desktop application settings, choose the Chrome or Edge connection button. The application opens the extensions page and copies the extension directory to your clipboard.

| Google Chrome | Microsoft Edge |
| :--- | :--- |
| `chrome://extensions` | `edge://extensions` |
| Enable Developer mode in the upper-right corner | Enable Developer mode in the left sidebar |
| Click Load unpacked | Click Load unpacked |

Select `%LOCALAPPDATA%\Programs\DSDownloader\extension` in the Windows folder picker, pin **DS Download Capture**, open it (the connection is checked automatically; the refresh icon at the top right checks again) and confirm the green status `Bağlı · <version>` (for example `Bağlı · 5.7.2`), then enable automatic capture and select the minimum file size. Choose All (`Tümü`) to capture eligible files regardless of size.

The extension is not published in the Chrome or Edge extension stores. Initial installation requires user approval. From version 5.7 on, the app checks GitHub Releases for new versions: when one is available a banner appears in the main window. Click **Güncelle** (Update) and the app downloads the package, verifies its SHA-256 digest, closes, installs the new version and restarts. Settings, history and unfinished downloads are kept, and the browser extension reloads itself. Updating from 5.6 or older requires running the new `Kurulum.bat` once by hand.

## How it works

DS Downloader uses [aria2](https://github.com/aria2/aria2) to download different byte ranges concurrently when supported by the server. The equivalent terminal command is:

```bash
aria2c -x 16 -s 16 -k 1M -c "https://example.com/file.iso"
```

Actual speed depends on server limits, HTTP Range support, network capacity and disk performance. More connections do not necessarily improve throughput.

The desktop interface is built with Python, Tkinter, Pillow and pystray. It communicates with aria2 through local JSON-RPC, stores history in SQLite and accepts browser requests through Manifest V3 extensions and Native Messaging. The installer builds executables with PyInstaller.

## Video downloads

From version 5.8 on, DS Downloader can download video and audio from YouTube and many other sites using the open-source [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [ffmpeg](https://ffmpeg.org). Hover over a video, embedded players from other sites included, and use the **Videoyu indir** (Download video) button to pick a quality (best, 1080p, 720p or audio only), use **Bu sayfadaki videoyu indir** in the extension popup, or paste a video page link into the main window. Separate video and audio streams are merged into one MP4; video downloads can be paused and resume after a restart.

On first use yt-dlp, Deno (for YouTube's challenges) and ffmpeg (about 160 MB) are downloaded once from their official GitHub releases and verified against their SHA-256 sums; yt-dlp updates itself every few days. DRM-protected media cannot be downloaded, and sign-in or age-restricted videos work when you are signed in to the site in the browser and session cookies are enabled. Failures are classified (plain 403, expired link, sign-in required, or a Cloudflare challenge); a Cloudflare challenge cannot be downloaded automatically and the app tells you to open the video in your browser — DS Downloader does not try to defeat site protections. The extension's file list offers **Tarayıcıyla indir** (download with the browser) as an alternative that hands the URL to the browser's own download manager. An optional advanced diagnostics mode writes troubleshooting logs to `video-logs`; session data (cookies, auth headers, URL tokens) is never written to them. Respecting each site's terms of service and copyright is the user's responsibility; YouTube's terms, for example, do not allow downloading except where YouTube offers it.

## Usage and limitations

Paste a direct HTTP/HTTPS file URL into the desktop window or use the browser extension. Single-click the lightning tray icon to open the quick view; double-click it to open the main window. Successful browser handoffs display the quick view temporarily. Minimize sends the main window to the taskbar; closing it hides it in the tray. Use Exit to close the application completely.

The browser extension requests HTTP/HTTPS site permissions to discover links and capture downloads. Regular file downloads get no browser cookies. For **video downloads** the app sends the browser's User-Agent and the page showing the video (Referer) and, while **Oturum çerezlerini gönder** (send session cookies, on by default) is enabled, the cookies of that video's own sites only (page, player, media), never other sites'. Cookies are not stored: they live in memory and a temporary file only while the download runs, and are deleted when it stops. The setting can be turned off in the extension popup. The browser download is cancelled only after the desktop application accepts the job; if handoff fails, the extension attempts to resume the browser download.

This is a **beta** release. Authenticated downloads, single-use URLs, DRM-protected content and Firefox are not supported. Automated and simulated tests do not replace real Windows and browser validation. If startup fails, try `Guvenli_Mod.bat` and inspect the logs in `%LOCALAPPDATA%\DSDownloaderV2`.

See [technical notes (Turkish)](docs/technical-notes.md) for the changelog, detailed behavior and test coverage.

## Contributing

Bug reports, feature suggestions and pull requests are welcome. Please include the application version, Windows version, browser and reproduction steps. Remove private data from URLs and logs before sharing them.

[Open an issue](https://github.com/doganersrm/DS-Downloader/issues) · [Pull requests](https://github.com/doganersrm/DS-Downloader/pulls)

## License

DS Downloader source code is released under the [MIT License](LICENSE). aria2 and other third-party dependencies retain their respective licenses. See the [aria2 repository](https://github.com/aria2/aria2) for details.

---

<div align="center"><strong>DS Downloader</strong><br />Built with GPT assistance, inspired by a real-world need.</div>
