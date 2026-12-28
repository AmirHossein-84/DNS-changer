# ⚡ DNS Changer Pro

<div align="center">

[![Python Version](https://img.shields.io/badge/Python-3.9%2B-blue.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D6.svg?style=for-the-badge&logo=linux&logoColor=white)](https://github.com/AmirHossein-84/DNS-changer)
[![Build & Release](https://img.shields.io/badge/Release-Automated%20CI%2FCD-success.svg?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/AmirHossein-84/DNS-changer/releases)
[![License](https://img.shields.io/badge/License-MIT-green.svg?style=for-the-badge)](LICENSE)
[![Interface](https://img.shields.io/badge/UI-Rich%20TUI-cyan.svg?style=for-the-badge&logo=gnubash&logoColor=white)](https://github.com/Textualize/rich)
[![Speed](https://img.shields.io/badge/Startup-0.19s%20(Instant)-success.svg?style=for-the-badge)](https://github.com/AmirHossein-84/DNS-changer)

**A high-speed, modern, cross-platform terminal-based DNS switcher, security auditor, speed benchmark suite, and profile manager for Windows, macOS & Linux.**  
*Switch DNS in 1 step, benchmark UDP resolution in <0.6s, audit DNS leaks & tampering, pin favorites, and automate via CLI flags.*

[Quick Start](#-quick-start) • [Features](#-key-features) • [Advanced TUI](#-optional-advanced-tui---tui) • [CLI Automation](#-cli-automation--headless-mode) • [DNS Providers](#-included-dns-providers) • [Benchmark](#-real-udp-dns-benchmark) • [Leak Test](#-dns-leak--security-audit) • [Hotkeys](#-hotkeys--navigation)

</div>

---

## 📺 Terminal Interface Preview

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│         ⚡ DNS CHANGER PRO ⚡                                               │
│         Instant 1-Step DNS Switcher • Low Latency & Bypass • Windows Native │
└─────────────────────────────────────────────────────────────────────────────┘
┌─────────────────────────── 📡 Live System Status ───────────────────────────┐
│ Interface:  📶 Wi-Fi (192.168.1.102)     Privileges: 🛡️ Administrator       │
│ IPv4 DNS:   1.1.1.1  |  1.0.0.1          Profile: ● Cloudflare (1.1.1.1)    │
│ IPv6 DNS:   2606:4700:4700::1111 | ...   Static IPv6 • Dual-Stack           │
│ Previous:   192.168.1.1                  ([U] Undo)                         │
└─────────────────────────────────────────────────────────────────────────────┘
┌─────┬──────────────────────────┬─────────────────┬─────┬──────────────────────────┬─────────────────┐
│   # │ Provider Name            │ Primary IP      │   # │ Provider Name            │ Primary IP      │
├─────┼──────────────────────────┼─────────────────┼─────┼──────────────────────────┼─────────────────┤
│  1. │ ⭐ Electro               │ 78.157.42.100   │ 14. │ Neustar UltraDNS         │ 156.154.70.1    │
│  2. │ ⭐ Cloudflare (1.1.1.1)  │ 1.1.1.1         │ 15. │ Comodo Secure            │ 8.26.56.26      │
│  3. │ ⭐ Quad9 (Malware Block) │ 9.9.9.9         │ 16. │ Yandex DNS               │ 77.88.8.8       │
│  4. │ 403 Online               │ 10.202.10.202   │ 17. │ Dyn DNS                  │ 216.146.35.35   │
│  5. │ Radar Game               │ 10.202.10.10    │ 18. │ Cloudflare Family        │ 1.1.1.3         │
│  6. │ Bogzar DNS               │ 185.55.226.26   │ 19. │ AdGuard DNS (Default)    │ 94.140.14.14    │
│  7. │ Gozar DNS                │ 185.55.225.25   │ 20. │ AdGuard DNS (Legacy)     │ 176.103.130.130 │
│  8. │ Host Iran                │ 172.29.2.100    │ 21. │ CleanBrowsing (Security) │ 185.228.168.9   │
│  9. │ Shatel DNS               │ 85.15.1.15      │ 22. │ SafeDNS                  │ 195.46.39.39    │
│ 10. │ Pishgaman DNS            │ 5.202.100.100   │ 23. │ DNS.Watch                │ 84.200.69.80    │
│ 11. │ Google Public DNS        │ 8.8.8.8         │ 24. │ OpenNIC                  │ 46.151.208.154  │
│ 12. │ OpenDNS (Cisco)          │ 208.67.222.222  │ 25. │ Verisign                 │ 64.6.64.6       │
│ 13. │ Alternate DNS            │ 76.76.19.19     │     │                          │                 │
└─────┴──────────────────────────┴─────────────────┴─────┴──────────────────────────┴─────────────────┘
0. Reset DHCP • 1-N/Name/IP: Apply • [V] IPv6 • [U] Undo • [B] Benchmark • [L] Leak Test • [W] Watch
[P] Fav Pin • [G] Filter • [M] Custom Profiles • [S] Adapter • [F] Flush • [O] Settings • [Q] Exit

👉 Enter DNS number [0-25], Name, IP, or Hotkey: 
```

---

## 🌟 Key Features

* ⚡ **Instant 1-Step Switching**: Type any provider number (`1`-`26` or `0` for DHCP) and hit `Enter`. DNS applies immediately, flushes cache via native Win32 API in 0.1ms, and exits automatically in 1 second.
* 🤖 **Full CLI Headless Automation**: Automate everything without opening the GUI (`--set 1`, `--auto-best`, `--clear`, `--status`, `--leak-test`, `--flush`).
* ⏪ **1-Click Undo / Revert (`[U]`)**: Automatically remembers your previous DNS configuration before every change, enabling instant rollback with `[U]`.
* ⭐ **Favorite Server Pinning (`[P]`)**: Pin your top-preferred DNS servers with golden star badges at the top of the grid.
* 🕵️ **DNS Leak & Hijack Auditor (`[L]`)**: Detects transparent ISP DNS proxying, NXDOMAIN query hijacking, and DNS response poisoning.
* 🌐 **Dual-Stack & IPv6-Only Support**: Full IPv6 DNS switching, custom IPv6 profiles, `[V]` IPv6 Manager, `--ipv6` / `--clear-ipv6` / `--ipv6-mode` CLI flags, and graceful fallback when IPv6 is disabled or unavailable on an adapter.
* 👨‍👩‍👧 **Family & Threat Filtering**: Includes **Cloudflare Family (`1.1.1.3` / `1.0.0.3` / `2606:4700:4700::1113`)** alongside standard Cloudflare (`1.1.1.1`), Quad9 (`9.9.9.9`), Google (`8.8.8.8`), AdGuard, and CleanBrowsing.
* 🚀 **0.59s Parallel UDP Speed Benchmark (`[B]`)**: Concurrently tests actual domain resolution latency (UDP Port 53) across 26+ servers with 1-click connect to the fastest responder.
* 🏷️ **Service & Gaming Badges**: Visual tags identifying ideal use-cases (`[🎮 Gaming]`, `[💻 Dev / Docker]`, `[⚡ Bypass]`, `[🛡️ AdBlock]`).
* 🛡️ **Zero-Friction Windows Integration**:
  * **Native Win32 C API Cache Flushing**: Direct `DnsFlushResolverCache` (0.1ms latency).
  * **Embedded UAC Admin Manifest**: Seamless elevation without duplicate console windows.
  * **Spaces-Safe Adapter Detection**: Handles interfaces with spaces (`"Wi-Fi"`, `"Local Area Connection"`).

---

## 🖥️ Optional Advanced TUI (`--tui`)

DNS Changer Pro keeps its fast Rich/Questionary default menu and headless CLI intact while adding an optional, lazy-loaded interactive TUI powered by [Textual](https://textual.textualize.io/). Ordinary CLI commands never import Textual, so cold startup remains fast.

### Launching

```bash
# Launch the optional Textual TUI
python main.py --tui
# or with standalone executables / installed script:
DNS-Changer.exe --tui
dns-changer --tui

# Optional flags
dns-changer --tui --theme light          # start in light theme (persisted on toggle)
dns-changer --tui --adapter "Ethernet"   # start on a specific network adapter
dns-changer --tui --category gaming      # pre-filter provider list
dns-changer --tui --dry-run              # preview commands without modifying DNS
```

You can also press **`T`** inside the default quick-switch menu to open the Textual TUI directly.

### Views & Features

| Tab | View | Capabilities |
| :---: | :--- | :--- |
| **`1`** | **Providers** | Compact status dashboard, live search/filter, direct IPv4/IPv6 quick apply, favorites pinning, latency column, detail pane, and one-key safe apply. |
| **`2`** | **IPv6** | Adapter IPv6 status, IPv6 policy selector (`dual_stack`, `clear_on_ipv4_only`, `preserve`), IPv6-only/dual-stack presets, custom IPv6 form, and DHCPv6 reset. |
| **`3`** | **Profiles** | Add, edit, delete, apply, export, and import custom DNS profiles (IPv4-only, IPv6-only, or dual-stack). |
| **`4`** | **Diagnostics** | Non-blocking DNS leak, egress IP, NXDOMAIN hijack, and tampering audit; live health monitor with optional auto-failover; cache flush. |
| **`5`** | **History** | Multi-step undo stack viewer, snapshot restore, and recently used providers. |
| **`6`** | **Settings** | Safe rollback, auto-exit, DoH/DoT toggle, IPv6 mode, theme, benchmark domain, watch settings, and multi-adapter batch apply. |

### TUI Keyboard Shortcuts

| Key | Action | Key | Action |
| :---: | :--- | :---: | :--- |
| **`1`–`6`** | Switch tabs | **`/` / `Ctrl+F`** | Focus search / quick IP input |
| **`Enter`** | Apply selected DNS / submit IP | **`Esc`** | Clear search / return focus / close modal |
| **`b`** | Run UDP benchmark (non-blocking) | **`a`** | Auto-Best (benchmark & connect fastest) |
| **`u`** | Undo previous DNS | **`0`** | Reset adapter DNS to Automatic (DHCP) |
| **`p`** | Toggle favorite pin | **`s`** | Switch active network adapter |
| **`f`** | Flush OS DNS cache | **`l`** | Run DNS leak & security audit |
| **`w`** | Toggle live health watch | **`r`** | Refresh adapters & DNS config |
| **`t`** | Toggle dark / light theme | **`?` / `F1`** | Keyboard shortcut help modal |
| **`q` / `Ctrl+Q`** | Quit TUI | | |

---

## 🤖 CLI Automation & Headless Mode

DNS Changer Pro supports rich command-line arguments for scripting, scheduled tasks, and desktop shortcuts:

```powershell
# Instantly apply a preset by number
DNS-Changer.exe --set 1

# Apply by provider name (fuzzy match)
DNS-Changer.exe --set electro

# Apply custom DNS addresses directly (IPv4, IPv6, or mixed dual-stack)
DNS-Changer.exe --set "1.1.1.1, 1.0.0.1"
DNS-Changer.exe --set "2606:4700:4700::1111, 2606:4700:4700::1001"

# Apply Cloudflare Family (malware + adult-content filter)
DNS-Changer.exe --set "cloudflare family"

# Apply or reset IPv6 DNS independently (without changing IPv4)
DNS-Changer.exe --ipv6 cloudflare
DNS-Changer.exe --ipv6 "2606:4700:4700::1113, 2606:4700:4700::1003"
DNS-Changer.exe --clear-ipv6

# Override IPv6 handling policy (dual_stack | clear_on_ipv4_only | preserve)
DNS-Changer.exe --set electro --ipv6-mode clear_on_ipv4_only

# Silently benchmark and auto-connect to the lowest latency DNS
DNS-Changer.exe --auto-best

# Reset active adapter to DHCP (Router Default) and flush cache
DNS-Changer.exe --clear

# Print current adapter, DNS servers, and matching preset provider name
DNS-Changer.exe --current

# Print current adapter, DNS servers, and profile name to terminal
DNS-Changer.exe --status

# Run DNS leak, hijack, and tampering security audit
DNS-Changer.exe --leak-test

# Run high-speed UDP speed benchmark table
DNS-Changer.exe --benchmark

# Flush Windows DNS resolver cache directly
DNS-Changer.exe --flush

# Target a specific network interface
dns-changer --set 1 --adapter "Ethernet"

# Restore previously saved DNS configuration (multi-step undo)
dns-changer --undo

# Dry-run: inspect exact OS commands without modifying system
dns-changer --set cloudflare --dry-run

# Output clean machine-readable JSON (ideal for scripting and agent integration)
dns-changer --status --json
dns-changer --current --json
dns-changer --list --json
dns-changer --benchmark --json

# Apply with Dead-Man's Switch safe auto-rollback verification
dns-changer --set 1 --safe

# Enable native encrypted DNS (DoH on Windows 11 / DoT on Linux)
dns-changer --set cloudflare --doh

# Batch apply to all connected physical network adapters
dns-changer --set 1 --all-adapters --exclude-vpn

# Run live DNS health monitoring & auto-failover
dns-changer --watch --interval 30 --failover

# Filter presets by category or tag
dns-changer --list --category gaming
dns-changer --auto-best --tag anti-sanction

# Export or import custom DNS profiles JSON
dns-changer --export profiles.json
dns-changer --import profiles.json

# Generate shell autocompletion script (bash, zsh, powershell)
dns-changer --completions bash
```

---

## 🚀 Quick Start

### 📥 Option A: Standalone Executable (Recommended — No Python Needed)

#### 🪟 Windows
1. Download **`DNS-Changer-Windows.exe`** from the **[Latest GitHub Releases](https://github.com/AmirHossein-84/DNS-changer/releases)**.
2. Double-click **`DNS-Changer-Windows.exe`** to run!

#### 🍎 macOS (MacBook / iMac / Mac Studio)
1. Download **`DNS-Changer-macOS-Universal.zip`** from GitHub Releases.
2. Unzip and double-click **`DNS-Changer.command`** (or run `sudo ./DNS-Changer` in Terminal).

#### 🐧 Linux (Ubuntu / Debian / Fedora / Arch)
1. Download **`DNS-Changer-Linux-x86_64`** (or `DNS-Changer-Linux.tar.gz`).
2. Make executable & run:
   ```bash
   chmod +x DNS-Changer-Linux-x86_64
   sudo ./DNS-Changer-Linux-x86_64
   ```

---

### 🛠️ Option B: Building Standalone Executable from Source

#### 🪟 Windows (`.exe` Build)
Simply double-click `build.bat` or run:
```cmd
build.bat
```
The compiled standalone executable with the custom icon will be generated in `dist/DNS-Changer.exe`.

#### 🍎 macOS (Mach-O Binary & `.command` Launcher)
Run the automated zero-config build script in Terminal:
```bash
chmod +x build.sh
./build.sh
```
*`build.sh` automatically manages an isolated virtual environment (`.build_venv`) to fully comply with modern macOS Homebrew / PEP 668 standards.*  
This outputs `dist/DNS-Changer` and a double-clickable `dist/DNS-Changer.command`!

---

### 🐍 Option C: Run from Source (Python)

#### 1. Prerequisites
- **Operating System**: Windows 10 / 11 / Windows Server OR macOS 11+ (Big Sur, Monterey, Ventura, Sonoma, Sequoia)
- **Python**: Python 3.9 or higher

#### 2. Clone the Repository
```bash
git clone https://github.com/AmirHossein-84/DNS-changer.git
cd DNS-changer
```

#### 3. Setup & Run

##### 🪟 Windows:
```powershell
pip install -r requirements.txt
python main.py
```

##### 🍎 macOS (with Virtual Environment):
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
sudo python3 main.py
```
*(Or use the legacy entry point: `python DNS.py`)*

> [!TIP]
> On Windows, DNS Changer Pro automatically requests UAC Administrator elevation. On macOS, running with `sudo` gives permission to update system network services via `networksetup`.

---

## ⚡ Performance & Benchmarks

DNS Changer Pro is engineered for near-zero latency and instant execution:

| Metric / Phase | Before Optimization | After Optimization | Speedup |
| :--- | :--- | :--- | :--- |
| **Active Route & Adapter Detection** | `2,497 ms` *(Cold PowerShell)* | **`0.59 ms`** *(Native Socket Route)* | **~4,200x faster** ⚡ |
| **DNS Cache Flush** | `45 ms` *(Subprocess ipconfig)* | **`0.10 ms`** *(Native Win32 C API)* | **~450x faster** ⚡ |
| **Startup Module Imports** | `513 ms` *(Eager Load)* | **`117 ms`** *(Lazy Loading)* | **~4.4x faster** ⚡ |
| **Total Cold Startup Latency** | **`3,198 ms` (~3.2s)** | **`268 ms` (~0.26s)** | **~12x Faster (Instant Launch)** 🚀 |
| **Full 26-Server Benchmark** | `~2.2 seconds` | **`0.59 seconds`** *(26 Parallel Workers)* | **~3.7x faster** 🚀 |

---

## ⌨️ Hotkeys & Navigation

| Key | Action | Description |
| :---: | :--- | :--- |
| **`0` - `N`** | **Quick Apply** | Sets chosen DNS (or type a provider name / IPv4 / IPv6 directly). |
| **`0`** | **Reset DHCP** | Reverts adapter IPv4 and IPv6 DNS back to automatic router defaults. |
| **`V`** | **IPv6 Manager** | Apply IPv6-only or dual-stack profiles, enter custom IPv6, reset DHCPv6, or set policy. |
| **`U`** | **Undo / Revert** | Restores the previous IPv4/IPv6 DNS configuration in 1 click. |
| **`P`** | **Pin Favorites** | Toggle golden star pinned status for your preferred servers. |
| **`C`** | **Current DNS** | Inspects active DNS servers and matches against preset provider names. |
| **`L`** | **Leak Audit** | Runs comprehensive DNS leak, NXDOMAIN hijack & tampering audit. |
| **`B`** | **Benchmark** | Runs concurrent UDP latency queries and offers 1-click connect to fastest. |
| **`M`** | **Custom DNS** | Opens manager to add, edit, or delete your own custom DNS servers. |
| **`S`** | **Switch Adapter** | Switch between Wi-Fi, Ethernet, VPN, or virtual adapters. |
| **`F`** | **Flush Cache** | Manually flushes Windows DNS resolver cache via native Win32 API. |
| **`T`** | **Advanced TUI** | Launches the optional interactive Textual TUI (`--tui`). |
| **`Q`** | **Exit** | Exits the program without making any changes. |

---

## 🕵️ DNS Leak & Security Audit

Press **`L`** (or run `DNS-Changer.exe --leak-test`) to run an instant security evaluation on your connection:

```text
┌──────────────────── 🕵️ DNS Leak & Security Audit Report ─────────────────────┐
│                                                                             │
│       Target Adapter:  Wi-Fi                                                │
│       Configured DNS:  1.1.1.1, 1.0.0.1                                     │
│     Security Posture:  🛡️ SECURE (Clean & Untampered)                        │
│  Resolver Responsive:  ✔ Yes                                                │
│   NXDOMAIN Hijacking:  ✔ Clean (Standard NXDOMAIN behavior)                 │
│     Domain Tampering:  ✔ Clean (Authentic query results)                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 🏎️ Real UDP DNS Benchmark

Press **`B`** (or run `DNS-Changer.exe --benchmark`) to run a live speed benchmark across all 26+ DNS servers in 0.59s:

```text
              🚀 DNS Query Benchmark Results (Fastest to Slowest)              
┌───┬─────────┬──────────────────────┬────────────┬────────────────┬───────────┐
│ # │ Status  │ Provider Name        │ Category   │ Primary DNS    │   Latency │
├───┼─────────┼──────────────────────┼────────────┼────────────────┼───────────┤
│ 1 │ ⚡ FAST │ 403 Online           │ Anti-Sanc… │ 10.202.10.202  │    1.0 ms │
│ 2 │ ⚡ FAST │ Electro              │ Anti-Sanc… │ 78.157.42.100  │    1.2 ms │
│ 3 │ ⚡ FAST │ Cloudflare Family    │ Privacy &… │ 1.1.1.3        │    9.7 ms │
│ 4 │  ✔ OK   │ Cloudflare (1.1.1.1) │ Global & … │ 1.1.1.1        │   45.2 ms │
│ 5 │  ✔ OK   │ Google Public DNS    │ Global & … │ 8.8.8.8        │   52.1 ms │
│ 6 │ ✖ FAIL  │ SafeDNS              │ Privacy &… │ 195.46.39.39   │ Timed out │
└───┴─────────┴──────────────────────┴────────────┴────────────────┴───────────┘
```

---

## 📁 Architecture & File Structure

```text
DNS-changer/
├── .github/workflows/
│   ├── ci.yml                 # Lint + Test matrix (Windows, Linux, macOS)
│   └── release.yml            # Multi-OS PyInstaller build pipeline with SHA256SUMS
├── assets/
│   ├── DNS-Changer.ico
│   ├── DNS-Changer.icns
│   └── DNS-Changer.png
├── core/
│   ├── __init__.py            # __version__ = "3.1.0"
│   ├── models.py              # Strict dataclasses & stdlib IP validators
│   ├── logging_utils.py       # Rotating file logger & debug command trace
│   ├── backends/              # Modular OS networking backends
│   │   ├── __init__.py        # Factory returning active OS backend
│   │   ├── base.py            # Abstract DNSBackend base class
│   │   ├── windows.py         # Windows netsh/Win32 backend (DoH + IPv6)
│   │   ├── linux.py           # Linux NetworkManager + systemd-resolved fallback
│   │   └── macos.py           # macOS networksetup + scutil backend
│   ├── network.py             # Thin facade + safe rollback + batch interface
│   ├── storage.py             # Atomic OS config persistence & multi-step undo
│   ├── benchmark.py           # Concurrent UDP latency benchmark engine
│   ├── leak_test.py           # True egress resolver leak & tampering auditor
│   ├── watcher.py             # Live health monitor & auto-failover engine
│   ├── completions.py         # Bash, Zsh, PowerShell completion generator
│   └── cli.py                 # Strict argparse CLI with --json, --dry-run, --undo
├── ui/
│   ├── __init__.py
│   ├── display.py             # Rich UI, responsive grid, latency bars
│   ├── menu.py                # Default quick-switch menu & prompts
│   └── tui/                   # Optional lazy-loaded Textual interactive TUI
│       ├── __init__.py        # launch_tui() & headless smoke check
│       ├── app.py             # Main DNSChangerApp (6 tabs & async workers)
│       ├── modals.py          # Help, adapter, profile editor, import/export, confirm
│       └── styles.py          # Theme-aware inline CSS (dark & light)
├── tests/                     # Comprehensive test suite with mocked OS commands
├── main.py                    # Clean application entrypoint
├── DNS.py                     # Backward-compatible wrapper
├── pyproject.toml             # Modern packaging (dns-changer & dnsc console scripts)
├── requirements.txt           # Runtime dependencies
├── requirements-dev.txt       # Development & packaging dependencies
├── build.sh                   # Unix build script
├── build.bat                  # Windows build script
├── LICENSE                    # MIT License
└── README.md                  # Comprehensive documentation
```

---

## 📜 License

This project is open-source and licensed under the [MIT License](LICENSE).
