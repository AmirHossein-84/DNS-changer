# ⚡ DNS Changer Pro v3.1.0 — IPv6 Overhaul, Cloudflare Family & Profile Updates

Welcome to **DNS Changer Pro v3.1.0**! This minor feature release focuses on making IPv6 DNS management as reliable and intuitive as IPv4 across Windows, Linux, and macOS, expands the built-in filtering profiles, and cleans up deprecated presets.

---

## 🌟 What's New in v3.1.0

### 1. 🌐 Reliable IPv6 & Dual-Stack DNS Support
- **Windows `netsh` IPv6 Fix:** Fixed `has_ipv6_enabled()` using the correct `netsh interface ipv6 show interfaces interface=<name>` syntax so IPv6 DNS servers are reliably applied on Windows.
- **Clean IPv6 Discovery:** Filtered out Windows' deprecated `fec0:0:0:ffff::1`–`3` site-local placeholder entries and fixed `netsh` continuation-line and localized parsing.
- **IPv6-Only & Dual-Stack Switching:** Both built-in and user custom profiles now support IPv6-only, IPv4-only, and dual-stack configurations—including direct IPv6 or mixed IPv4+IPv6 entry at the prompt or via CLI.
- **Graceful Fallback:** Unavailable or disabled IPv6 on an adapter is reported clearly without disrupting existing IPv4 DNS functionality.
- **Unified Undo & Safe Rollback:** Undo (`[U]` / `--undo`) and Dead-Man's Switch rollback (`--safe`) accurately restore all IPv4/IPv6 DHCP and static state combinations.
- **TUI & CLI IPv6 Controls:**
  - New **`[V]` IPv6 Manager** in the interactive terminal UI (apply IPv6-only or dual-stack profiles, enter custom IPv6 servers, reset IPv6 to DHCPv6/RA, or switch IPv6 policy).
  - New CLI flags: `--ipv6`, `--clear-ipv6`, and `--ipv6-mode` (`dual_stack`, `clear_on_ipv4_only`, `preserve`).
- **Leak Audit Accuracy:** Matching dual-stack configurations (such as Cloudflare IPv4 + Cloudflare IPv6) are now recognized as `SECURE` instead of triggering a false `LEAK_RISK`.

### 2. 🛡️ Built-In DNS Profile Updates
- **Added Cloudflare Family (`1.1.1.3`):** Dedicated malware and adult-content filtering profile (`1.1.1.3`, `1.0.0.3`, `2606:4700:4700::1113`, `2606:4700:4700::1003`, DoH `https://family.cloudflare-dns.com/dns-query`, DoT `family.cloudflare-dns.com`), while preserving standard unfiltered **Cloudflare (`1.1.1.1`)**, **Quad9 (`9.9.9.9`)**, and **Google (`8.8.8.8`)**.
- **Removed Built-In Shecan Presets:** Removed built-in Shecan profiles and references since Shecan now has its own dedicated application. Unrelated Iranian DNS profiles and user-created custom profiles remain untouched.

### 3. 🚀 Automated Semantic Versioning & Release Pipeline
- Future releases on `main` automatically determine the next semantic version (`major`/`minor`/`patch`), synchronize `core/__init__.py` and `pyproject.toml`, pass all CI test/lint gates, tag the exact versioned commit, and publish a non-draft GitHub Release without overwriting existing tags or releases.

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

## 🚀 Quickstart

### Standalone Binaries (No Python Required)
```bash
# Linux
chmod +x DNS-Changer-Linux-x86_64
sudo ./DNS-Changer-Linux-x86_64

# macOS
unzip DNS-Changer-macOS-arm64.zip
./DNS-Changer.command

# Windows
# Double-click DNS-Changer-Windows.exe (elevates via UAC) or run from an elevated terminal
```

### CLI Examples
```bash
# Apply Cloudflare Family (1.1.1.3 + IPv6)
dns-changer --set "cloudflare family"

# Set IPv6 DNS independently without changing IPv4
dns-changer --ipv6 cloudflare
dns-changer --clear-ipv6

# Revert to previous IPv4/IPv6 state
dns-changer --undo
```

---

## 🔐 Checksum Verification

```bash
# Linux / macOS
sha256sum -c SHA256SUMS.txt

# Windows (PowerShell)
Get-FileHash -Algorithm SHA256 .\DNS-Changer-Windows.exe
```

---
*For bug reports, feature requests, and discussions, visit the [GitHub Repository](https://github.com/AmirHossein-84/DNS-changer).*
