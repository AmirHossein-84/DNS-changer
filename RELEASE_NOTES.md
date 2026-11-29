# ⚡ DNS Changer Pro v3.0.0 — Major Architecture & Feature Release

Welcome to **DNS Changer Pro v3.0.0**! This milestone release represents a ground-up architectural rewrite, introducing modular OS backends, an advanced DNS security & leak auditor, a concurrent latency benchmarking engine with live health monitoring, and a full-featured terminal interface.

---

## 🌟 Highlights & Key Features

### 1. 🌐 Modular Cross-Platform Backends
DNS Changer Pro now features dedicated, OS-native backend implementations:
- **Windows (`netsh` & Win32 API):** Locale-independent parsing resilient to multi-word localized statuses (e.g., German `"Nicht verbunden"`), full IPv4/IPv6 dual-stack support, Windows 11 native DNS-over-HTTPS (DoH) encryption (`netsh dns add encryption`), and automatic cache flushing (`ipconfig /flushdns`).
- **Linux (`nmcli` + `resolvectl`):** Atomic configuration updates via connection UUID, single-batch IPv4 & IPv6 modifications, live interface reapplying (`nmcli device reapply`) to prevent connection drops, non-interactive `sudo -n` elevation checks, and automatic fallback to `systemd-resolved` when NetworkManager is not present.
- **macOS (`networksetup` + `scutil`):** Precise interface discovery, return code verification, and DHCP resolution parsing via `scutil --dns`.

### 2. 🛡️ Advanced DNS Leak & Hijack Auditor
Detect whether your traffic is leaking or being intercepted with a 5-tier security assessment:
- **`SECURE`:** All egress queries cleanly route through your configured DNS resolvers.
- **`WARNING`:** NXDOMAIN hijacking detected (invalid or non-existent domains resolve to malicious advertisement or redirection IPs).
- **`LEAK_RISK`:** Resolver mismatch or unencrypted IPv6 queries leaking past your configured IPv4 resolver.
- **`UNREACHABLE`:** The configured DNS server is unresponsive or dropping packets.
- **`COMPROMISED`:** Query tampering detected (canonical domains like `one.one.one.one` or `dns.google` return forged IP addresses).

### 3. ⚡ Concurrent Latency Benchmark & Live Watcher
- **UDP Benchmark:** Concurrently benchmarks provider latencies across multiple trials without aborting on occasional packet drops. Ranks servers by reliability, packet loss percentage, and min/average latency.
- **👁️ Live Watcher & Auto-Failover:** A background daemon and live terminal table that continuously audits DNS health (`--watch`), alerting or automatically switching to your secondary DNS if latency exceeds thresholds or queries fail.

### 4. 💾 Crash-Proof Storage, Favorites Pinning & Multi-Step Undo
- **OS-Standard Config Paths:** Stores settings cleanly in standard locations (`%APPDATA%`, `~/.config`, `~/Library/Application Support`), honoring real user homes even when running under `sudo`.
- **Atomic File Writes:** Safe configuration saves via temporary files and atomic `os.replace` + `fsync` to eliminate file corruption.
- **Multi-Step Undo Stack:** Revert up to 10 previous DNS configurations across any adapter using `--undo` or pressing `[U]` in the TUI.
- **Favorites Pinning:** Pin your most frequently used DNS providers to the top of the menu (`0..k-1`).
- **Profile Import/Export:** Back up or migrate custom DNS configurations via `--export` and `--import`.

### 5. 🇮🇷 Curated Anti-Sanction & Bypass Catalog
Built-in presets for international and regional anti-sanction services:
- **Anti-Sanction & Gaming:** Shecan, Electro, 403 Online, Radar Game, Bogzar, Gozar, Host Iran.
- **RFC 1918 Private IP Protection:** Accurately recognizes legitimate anti-sanction servers using private ranges (`10.202.10.202`, `10.202.10.10`, `172.29.2.100`) as static custom resolvers, never misidentifying them as router defaults.
- **Global & Privacy:** Cloudflare (1.1.1.1), Google Public DNS, Quad9 (Malware Blocking), AdGuard (Ad-blocking), OpenDNS, CleanBrowsing, DNS.Watch, OpenNIC.

### 6. 💻 Strict CLI & Interactive Terminal UX
- **Interactive TUI:** Powered by `rich` and `questionary`, featuring dynamic OS status cards, latency visualization bars, fuzzy search, and single-key navigation.
- **Comprehensive CLI Automation:**
  - `--dry-run`: Preview all underlying OS commands without mutating network settings.
  - `--json`: Output machine-readable structured JSON for scripting and integrations.
  - `--safe`: Dead-man's switch auto-rollback if applying new DNS drops internet connectivity.
  - `--completions [bash|zsh|powershell]`: Generate native shell tab-completion scripts.

---

## 📥 Downloads & Release Assets

| Binary File | Operating System / Architecture | Description |
| :--- | :---: | :--- |
| `DNS-Changer-Windows.exe` | Windows (x86_64) | Standalone executable with embedded UAC admin manifest & icon |
| `DNS-Changer-macOS-arm64.zip` | macOS (Apple Silicon arm64) | Standalone Mach-O binary + double-clickable `DNS-Changer.command` |
| `DNS-Changer-Linux-x86_64` | Linux (x86_64) | Standalone ELF binary |
| `DNS-Changer-Linux.tar.gz` | Linux (x86_64) | Compressed archive containing Linux executable |
| `SHA256SUMS.txt` | All | Cryptographic SHA256 hashes for all downloadable assets |

---

## 🚀 Quickstart Guide

### Option 1: Standalone Binaries (No Python Required)
Download the binary for your operating system from the **Assets** section below, make it executable (Linux/macOS), and run:
```bash
# Linux
chmod +x DNS-Changer-Linux-x86_64
sudo ./DNS-Changer-Linux-x86_64

# macOS
unzip DNS-Changer-macOS-arm64.zip
./DNS-Changer.command

# Windows
# Right-click DNS-Changer-Windows.exe and Run as Administrator (or launch from an elevated terminal)
```

### Option 2: Install via pipx / pip
```bash
# Install globally in an isolated environment
pipx install git+https://github.com/AmirHossein-84/DNS-changer.git

# Launch the interactive menu
dns-changer

# Or use the short CLI alias
dnsc --status
```

---

## 🛠️ CLI Cheat Sheet

```bash
# Apply a preset with safe connectivity auto-rollback
dns-changer --set cloudflare --safe

# Test commands safely without mutating system network configuration
dns-changer --set radar --dry-run

# Run DNS leak and query tampering auditor
dns-changer --leak-test

# Concurrently benchmark all DNS providers
dns-changer --benchmark

# Revert to previous DNS configuration
dns-changer --undo

# Reset active adapter to automatic DHCP
dns-changer --clear

# Start live health monitoring daemon
dns-changer --watch

# Export all presets and custom DNS servers to JSON
dns-changer --export my-dns-backup.json
```

---

## 🔐 Checksum Verification

Verify asset integrity against `SHA256SUMS.txt`:
```bash
# On Linux/macOS
sha256sum -c SHA256SUMS.txt

# On Windows (PowerShell)
Get-FileHash -Algorithm SHA256 .\DNS-Changer-Windows.exe
```

---
*For bug reports, feature requests, and discussions, visit the [GitHub Repository](https://github.com/AmirHossein-84/DNS-changer).*
