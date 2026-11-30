Streaminc for Windows
=====================

Install (recommended)
---------------------
1. Install VLC media player (64-bit) from https://www.videolan.org  (plays the videos)
2. Double-click Streaminc-Setup.exe  (no administrator rights needed; Java is included)
   - Windows may show "Windows protected your PC" because the installer isn't signed:
     click "More info" -> "Run anyway".
3. Start Streaminc from the Start menu or the desktop icon.

Uninstall: Windows Settings -> Apps -> Streaminc. Your settings and pairing stay (see below).
Updates: when your bridge has a newer version, Streaminc says "Update available" (Home and Settings);
"Update now" installs it and restarts Streaminc.

Portable instead (this zip)
---------------------------
1. Install VLC (64-bit) and Java 17 or newer (e.g. "Temurin 21 JRE, Windows x64, .msi" from https://adoptium.net)
2. Double-click Streaminc.bat

First start: enter your bridge address (at home, e.g. http://192.168.7.101:8787) and your bridge key,
or an invite code. This PC pairs itself (its own certificate) and then connects securely, at home and,
if remote access is set up on the bridge, from anywhere.

Settings are kept in %APPDATA%\Streaminc\settings.properties (only your Windows account can read them).

Keys: Esc = back / leave full screen, F = full screen while playing.
