"""
DNS Changer Pro - Shell Autocompletion Script Generator
Generates autocompletion scripts for Bash, Zsh, and PowerShell.
"""

from typing import List

CLI_FLAGS = [
    "--set", "-s",
    "--auto-best", "-a",
    "--clear", "--dhcp",
    "--undo", "-u",
    "--status",
    "--current", "-c",
    "--leak-test", "-t",
    "--benchmark", "-b",
    "--watch", "-w",
    "--list", "-l",
    "--flush", "-f",
    "--adapter",
    "--all-adapters",
    "--exclude-vpn",
    "--doh", "--encrypted",
    "--safe", "--no-safe",
    "--dry-run",
    "--json",
    "--category", "--tag",
    "--domain",
    "--export",
    "--import",
    "--completions",
    "--debug",
    "--version", "-v",
    "--help", "-h",
]

PROVIDER_SUGGESTIONS = [
    "cloudflare",
    "google",
    "shecan",
    "electro",
    "403",
    "radar",
    "quad9",
    "adguard",
    "opendns",
    "cleanbrowsing",
    "verisign",
    "yandex",
    "dyn",
    "safedns",
    "openic",
]


def generate_completion_script(shell: str) -> str:
    """Generates shell completion code for the specified shell (bash, zsh, powershell)."""
    shell_norm = shell.strip().lower()

    if shell_norm == "bash":
        flags_str = " ".join(CLI_FLAGS)
        providers_str = " ".join(PROVIDER_SUGGESTIONS)
        return f"""# DNS Changer Pro Bash Completion
_dns_changer_completion() {{
    local cur prev opts providers
    COMPREPLY=()
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    prev="${{COMP_WORDS[COMP_CWORD-1]}}"
    opts="{flags_str}"
    providers="{providers_str}"

    case "$prev" in
        --set|-s)
            COMPREPLY=( $(compgen -W "$providers" -- "$cur") )
            return 0
            ;;
        --completions)
            COMPREPLY=( $(compgen -W "bash zsh powershell" -- "$cur") )
            return 0
            ;;
        --category|--tag)
            COMPREPLY=( $(compgen -W "gaming anti-sanction privacy global adblock" -- "$cur") )
            return 0
            ;;
    esac

    if [[ "$cur" == -* ]]; then
        COMPREPLY=( $(compgen -W "$opts" -- "$cur") )
        return 0
    fi
}}

complete -F _dns_changer_completion dns-changer dnsc python\\ main.py
"""

    elif shell_norm == "zsh":
        return """#compdef dns-changer dnsc

_dns_changer() {
    local -a opts
    opts=(
        '--set[Apply DNS by preset number, name, or IP]:preset:(cloudflare google shecan electro 403 radar quad9 adguard opendns)'
        '-s[Apply DNS by preset number, name, or IP]:preset:(cloudflare google shecan electro 403 radar quad9 adguard opendns)'
        '--auto-best[Benchmark and auto-connect to fastest provider]'
        '-a[Benchmark and auto-connect to fastest provider]'
        '--clear[Reset adapter DNS to Automatic (DHCP)]'
        '--undo[Restore previously saved DNS configuration]'
        '-u[Restore previously saved DNS configuration]'
        '--status[Display current network adapter DNS status]'
        '--current[Output active DNS server IPs]'
        '-c[Output active DNS server IPs]'
        '--leak-test[Run security, leak, and tampering audit]'
        '-t[Run security, leak, and tampering audit]'
        '--benchmark[Run concurrent UDP latency benchmark]'
        '-b[Run concurrent UDP latency benchmark]'
        '--watch[Run live DNS health monitoring]'
        '-w[Run live DNS health monitoring]'
        '--list[List all available DNS presets]'
        '-l[List all available DNS presets]'
        '--flush[Flush OS DNS resolver cache]'
        '-f[Flush OS DNS resolver cache]'
        '--adapter[Target specific network adapter]:adapter:'
        '--all-adapters[Apply to all connected physical adapters]'
        '--exclude-vpn[Skip VPN/TUN adapters when using --all-adapters]'
        '--doh[Enable native DNS-over-HTTPS encryption]'
        '--safe[Enable Dead-Man switch auto-rollback verification]'
        '--dry-run[Simulate commands without modifying system]'
        '--json[Output clean machine-readable JSON]'
        '--category[Filter presets by category or tag]:category:(gaming anti-sanction privacy global adblock)'
        '--export[Export custom profiles to JSON]:file:_files'
        '--import[Import custom profiles from JSON]:file:_files'
        '--completions[Generate shell autocompletion script]:shell:(bash zsh powershell)'
        '--debug[Enable verbose debug logging to stderr]'
        '--version[Show application version and exit]'
        '-v[Show application version and exit]'
    )
    _arguments -s $opts
}

_dns_changer "$@"
"""

    elif shell_norm in ("powershell", "pwsh"):
        flags_array = ", ".join(f"'{f}'" for f in CLI_FLAGS)
        providers_array = ", ".join(f"'{p}'" for p in PROVIDER_SUGGESTIONS)
        return f"""# DNS Changer Pro PowerShell Completion
Register-ArgumentCompleter -Native -CommandName 'dns-changer', 'dnsc', 'main.py' -ScriptBlock {{
    param($wordToComplete, $commandAst, $cursorPosition)

    $flags = @({flags_array})
    $providers = @({providers_array})

    $elements = $commandAst.Elements
    $prev = if ($elements.Count -gt 1) {{ $elements[$elements.Count - 2].Value }} else {{ '' }}

    if ($prev -in @('--set', '-s')) {{
        $providers | Where-Object {{ $_ -like "$wordToComplete*" }} | ForEach-Object {{
            [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterValue', $_)
        }}
        return
    }}

    if ($prev -eq '--completions') {{
        @('bash', 'zsh', 'powershell') | Where-Object {{ $_ -like "$wordToComplete*" }} | ForEach-Object {{
            [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterValue', $_)
        }}
        return
    }}

    $flags | Where-Object {{ $_ -like "$wordToComplete*" }} | ForEach-Object {{
        [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterName', $_)
    }}
}}
"""

    return f"# Unsupported shell: {shell}. Supported: bash, zsh, powershell"
