"""
DNS Changer Pro - Optional Advanced Interactive Textual TUI
Keyboard-first, responsive terminal interface reusing all shared core modules.
"""

import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from rich.markup import escape
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
    Select,
    Static,
    Switch,
    TabbedContent,
    TabPane,
)

import core
from core import benchmark, leak_test, network, storage, watcher
from core.models import AppSettings, is_valid_ipv6
from ui.tui.modals import (
    AdapterModal,
    ConfirmModal,
    ExportImportModal,
    HelpModal,
    ProfileEditorModal,
)
from ui.tui.styles import APP_CSS

CATEGORY_OPTIONS: List[Tuple[str, str]] = [
    ("All Providers", "all"),
    ("Favorites", "favorites"),
    ("Recently Used", "recents"),
    ("Anti-Sanction & Bypass", "Anti-Sanction & Bypass"),
    ("Global & Fast", "Global & Fast"),
    ("Privacy & Security", "Privacy & Security"),
    ("Gaming & Low Ping", "gaming"),
    ("IPv6 Capable", "ipv6"),
    ("Custom Profiles", "Custom"),
]

IPV6_MODE_OPTIONS: List[Tuple[str, str]] = [
    ("Dual-Stack (IPv4 + IPv6)", "dual_stack"),
    ("Clear IPv6 on IPv4-Only", "clear_on_ipv4_only"),
    ("Preserve Existing IPv6", "preserve"),
]

THEME_OPTIONS: List[Tuple[str, str]] = [
    ("Dark (textual-dark)", "textual-dark"),
    ("Light (textual-light)", "textual-light"),
]

TAB_IDS = [
    "tab-providers",
    "tab-ipv6",
    "tab-profiles",
    "tab-diagnostics",
    "tab-history",
    "tab-settings",
]


def _normalize_theme_name(theme: Optional[str]) -> str:
    val = (theme or "").strip().lower()
    if val in ("light", "textual-light"):
        return "textual-light"
    return "textual-dark"


def _provider_key(provider: Dict[str, Any]) -> str:
    return (
        f"{provider.get('name', '')}|"
        f"{provider.get('dns1', '')}|"
        f"{provider.get('ipv6_1', '')}"
    )


def _format_latency(result: Optional[Dict[str, Any]]) -> str:
    if not result:
        return "—"
    status = result.get("status")
    lat = result.get("latency")
    if status == "ok" and lat is not None:
        loss = result.get("packet_loss_pct", 0.0)
        if loss and loss > 0:
            return f"{lat:.1f}ms ({int(loss)}%)"
        return f"{lat:.1f}ms"
    if status == "timeout":
        return "Timeout"
    return "Error"


def _short_v6(ipv6_1: str, ipv6_2: str = "") -> str:
    if not ipv6_1:
        return "—"
    if ipv6_2 and len(ipv6_1) <= 22:
        return f"{ipv6_1} +"
    return ipv6_1


class DNSChangerApp(App[None]):
    """Interactive Textual TUI for DNS Changer Pro."""

    CSS = APP_CSS
    TITLE = f"DNS Changer Pro v{core.__version__}"
    SUB_TITLE = "Advanced TUI"

    BINDINGS = [
        Binding("q", "quit_app", "Quit", priority=False),
        Binding("ctrl+q", "quit_app", "Quit", show=False),
        Binding("slash", "focus_search", "Search", priority=False),
        Binding("ctrl+f", "focus_search", "Search", show=False),
        Binding("escape", "escape_context", "Back/Clear", show=False),
        Binding("1", "switch_tab('tab-providers')", "Providers", show=False, priority=False),
        Binding("2", "switch_tab('tab-ipv6')", "IPv6", show=False, priority=False),
        Binding("3", "switch_tab('tab-profiles')", "Profiles", show=False, priority=False),
        Binding("4", "switch_tab('tab-diagnostics')", "Diagnostics", show=False, priority=False),
        Binding("5", "switch_tab('tab-history')", "History", show=False, priority=False),
        Binding("6", "switch_tab('tab-settings')", "Settings", show=False, priority=False),
        Binding("b", "run_benchmark", "Bench", priority=False),
        Binding("a", "auto_best", "Auto-Best", priority=False),
        Binding("u", "undo_dns", "Undo", priority=False),
        Binding("0", "reset_dhcp", "DHCP", show=False, priority=False),
        Binding("p", "toggle_favorite", "Pin", priority=False),
        Binding("s", "switch_adapter", "Adapter", priority=False),
        Binding("f", "flush_cache", "Flush", show=False, priority=False),
        Binding("l", "run_leak_test", "Leak", priority=False),
        Binding("w", "toggle_watch", "Watch", show=False, priority=False),
        Binding("r", "refresh_state", "Refresh", show=False, priority=False),
        Binding("t", "toggle_theme", "Theme", priority=False),
        Binding("question_mark", "show_help", "Help", priority=False),
        Binding("f1", "show_help", "Help", show=False),
    ]

    def __init__(
        self,
        initial_adapter: Optional[str] = None,
        dry_run: bool = False,
        initial_theme: Optional[str] = None,
        initial_category: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.dry_run = dry_run
        self._initial_adapter = initial_adapter
        self._settings: AppSettings = storage.load_settings()
        self.theme = _normalize_theme_name(initial_theme or self._settings.tui_theme)
        self.sub_title = "Advanced TUI • DRY RUN" if dry_run else "Advanced TUI"

        # Runtime state
        self.adapters: List[Dict[str, Any]] = []
        self.dns_configs: Dict[str, Dict[str, Any]] = {}
        self.active_adapter: Optional[str] = None
        self.active_filter: str = self._resolve_initial_category(initial_category)
        self.search_query: str = ""
        self.enable_encrypted: bool = False

        # Provider caches & row key maps
        self._all_providers: List[Dict[str, Any]] = []
        self._visible_providers: List[Dict[str, Any]] = []
        self._provider_row_map: Dict[str, Dict[str, Any]] = {}
        self._ipv6_row_map: Dict[str, Dict[str, Any]] = {}
        self._profile_row_map: Dict[str, Dict[str, Any]] = {}
        self._history_row_map: Dict[str, Dict[str, Any]] = {}
        self._recent_row_map: Dict[str, Dict[str, Any]] = {}
        self._benchmark_results: Dict[str, Dict[str, Any]] = {}

        # Status & health indicators
        self._health_status: str = "Unknown"
        self._status_note: str = ""
        self._op_busy: bool = False
        self._last_leak_report: Optional[Dict[str, Any]] = None

        # Watch state
        self._watch_stop_event: Optional[threading.Event] = None
        self._watch_active: bool = False
        self._watch_ticks: List[Dict[str, Any]] = []

    @staticmethod
    def _resolve_initial_category(raw: Optional[str]) -> str:
        if not raw:
            return "all"
        low = raw.strip().lower()
        for _, value in CATEGORY_OPTIONS:
            if value.lower() == low:
                return value
        return raw.strip()

    # ------------------------------------------------------------------
    # Composition
    # ------------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)

        with Vertical(id="dashboard"):
            with Horizontal(classes="dash-row"):
                yield Static("Adapter: —", id="dash-adapter", classes="dash-cell dash-cell-wide")
                yield Static("Privileges: —", id="dash-priv", classes="dash-cell")
                yield Static("Health: Unknown", id="dash-health", classes="dash-cell-right")
            with Horizontal(classes="dash-row"):
                yield Static("IPv4 DNS: —", id="dash-v4", classes="dash-cell dash-cell-wide")
                yield Static("IPv6 DNS: —", id="dash-v6", classes="dash-cell dash-cell-wide")
            with Horizontal(classes="dash-row"):
                yield Static("Profile: —", id="dash-profile", classes="dash-cell dash-cell-wide")
                yield Static("Undo: 0 saved", id="dash-undo", classes="dash-cell-right")
            yield Static("", id="dash-note", classes="dash-status-note hidden")

        with Horizontal(id="op-bar", classes="hidden"):
            yield Static("Ready", id="op-label")
            yield ProgressBar(total=100, show_eta=False, id="op-progress")

        with TabbedContent(id="main-tabs", initial="tab-providers"):
            # 1. Providers Tab (Primary Quick-Switch View)
            with TabPane("1 Providers", id="tab-providers"):
                with Horizontal(classes="toolbar"):
                    yield Input(
                        placeholder="Search name, IP, tag — or enter IPv4/IPv6 to apply (/ to focus)",
                        id="search-input",
                    )
                    yield Select(
                        CATEGORY_OPTIONS,
                        value=self.active_filter if any(v == self.active_filter for _, v in CATEGORY_OPTIONS) else "all",
                        allow_blank=False,
                        id="category-select",
                    )
                    yield Button("Quick IP", id="btn-quick-ip", variant="default")
                    yield Button("Auto-Best", id="btn-auto-best", variant="primary")
                with Horizontal(id="providers-split"):
                    yield DataTable(id="providers-table", cursor_type="row", zebra_stripes=True)
                    with Vertical(id="provider-detail"):
                        yield Label("Select a provider", id="detail-title")
                        yield Static("Use arrow keys to browse and Enter to apply DNS.", id="detail-body")
                        with Grid(classes="detail-actions"):
                            yield Button("Apply [Enter]", id="btn-detail-apply", variant="primary")
                            yield Button("IPv6 Only", id="btn-detail-v6", variant="default")
                            yield Button("Pin Fav [P]", id="btn-detail-pin", variant="default")
                            yield Button("DHCP [0]", id="btn-detail-dhcp", variant="warning")
                            yield Button("Undo [U]", id="btn-detail-undo", variant="default")
                            yield Button("Bench [B]", id="btn-detail-bench", variant="default")
                            yield Button("Flush [F]", id="btn-detail-flush", variant="default")
                            yield Button("Adapter [S]", id="btn-detail-adapter", variant="default")

            # 2. IPv6 Management Tab
            with TabPane("2 IPv6", id="tab-ipv6"):
                with Vertical(classes="section-card"):
                    yield Static("IPv6 status loading...", id="ipv6-status-summary")
                    with Horizontal(classes="inline-form"):
                        yield Select(
                            IPV6_MODE_OPTIONS,
                            value=self._settings.ipv6_mode,
                            allow_blank=False,
                            id="ipv6-policy-select",
                        )
                        yield Button("Reset IPv6 (DHCPv6)", id="btn-v6-clear", variant="warning")
                        yield Button("Apply IPv6 Only", id="btn-v6-apply-only", variant="primary")
                        yield Button("Apply Dual-Stack", id="btn-v6-apply-dual", variant="default")
                yield DataTable(id="ipv6-table", cursor_type="row", zebra_stripes=True, classes="view-table")
                with Vertical(classes="section-card"):
                    yield Label("Custom IPv6 DNS (preserves current IPv4)", classes="section-title")
                    with Horizontal(classes="inline-form"):
                        yield Input(placeholder="Primary IPv6 (e.g. 2606:4700:4700::1111)", id="ipv6-custom-1")
                        yield Input(placeholder="Secondary IPv6 (optional)", id="ipv6-custom-2")
                        yield Button("Apply Custom IPv6", id="btn-v6-custom-apply", variant="primary")

            # 3. Custom Profiles Tab
            with TabPane("3 Profiles", id="tab-profiles"):
                with Horizontal(classes="toolbar"):
                    yield Button("Add Profile", id="btn-prof-add", variant="primary")
                    yield Button("Edit", id="btn-prof-edit", variant="default")
                    yield Button("Delete", id="btn-prof-delete", variant="error")
                    yield Button("Apply", id="btn-prof-apply", variant="success")
                    yield Button("Export JSON", id="btn-prof-export", variant="default")
                    yield Button("Import JSON", id="btn-prof-import", variant="default")
                yield DataTable(id="profiles-table", cursor_type="row", zebra_stripes=True, classes="view-table")

            # 4. Diagnostics Tab (Leak Audit + Live Health Watch)
            with TabPane("4 Diagnostics", id="tab-diagnostics"):
                with Horizontal(classes="toolbar"):
                    yield Button("Run Leak Audit [L]", id="btn-diag-leak", variant="primary")
                    yield Button("Start Watch [W]", id="btn-diag-watch", variant="default")
                    with Horizontal(classes="switch-row"):
                        yield Static("Auto-Failover:", classes="switch-label")
                        yield Switch(value=False, id="switch-failover", disabled=self.dry_run)
                    yield Button("Check Health", id="btn-diag-check", variant="default")
                    yield Button("Flush Cache [F]", id="btn-diag-flush", variant="default")
                yield Static(
                    "Press 'Run Leak Audit' [L] to audit egress IP, IPv6 leak risk, NXDOMAIN hijacking, and tampering.",
                    id="leak-report",
                )
                yield DataTable(id="watch-table", cursor_type="row", zebra_stripes=True, classes="view-table")

            # 5. History & Undo Tab
            with TabPane("5 History", id="tab-history"):
                with Horizontal(classes="toolbar"):
                    yield Button("Undo Latest [U]", id="btn-hist-undo", variant="warning")
                    yield Button("Restore Selected", id="btn-hist-restore", variant="primary")
                    yield Button("Apply Recent", id="btn-hist-recent", variant="default")
                    yield Button("Refresh [R]", id="btn-hist-refresh", variant="default")
                with Horizontal(id="history-split"):
                    with Vertical(id="history-pane"):
                        yield Label("Adapter Undo Stack (newest first)", classes="section-title")
                        yield DataTable(id="history-table", cursor_type="row", zebra_stripes=True, classes="view-table")
                    with Vertical(id="recents-pane"):
                        yield Label("Recently Used Providers", classes="section-title")
                        yield DataTable(id="recents-table", cursor_type="row", zebra_stripes=True, classes="view-table")

            # 6. Settings & Multi-Adapter Tab
            with TabPane("6 Settings", id="tab-settings"):
                with VerticalScroll(id="settings-scroll"):
                    with Vertical(classes="section-card"):
                        yield Label("Application Preferences", classes="section-title")
                        with Horizontal(classes="setting-row"):
                            yield Label("Safe Rollback (Dead-Man's Switch):", classes="setting-label")
                            yield Switch(value=self._settings.safe_rollback, id="set-safe-rollback")
                        with Horizontal(classes="setting-row"):
                            yield Label("Auto-Exit After Apply:", classes="setting-label")
                            yield Switch(value=self._settings.auto_exit_after_apply, id="set-auto-exit")
                        with Horizontal(classes="setting-row"):
                            yield Label("Encrypted DNS (DoH / DoT):", classes="setting-label")
                            yield Switch(value=self.enable_encrypted, id="set-encrypted")
                        with Horizontal(classes="setting-row"):
                            yield Label("IPv6 Policy:", classes="setting-label")
                            yield Select(
                                IPV6_MODE_OPTIONS,
                                value=self._settings.ipv6_mode,
                                allow_blank=False,
                                id="set-ipv6-mode",
                                classes="setting-control",
                            )
                        with Horizontal(classes="setting-row"):
                            yield Label("TUI Theme:", classes="setting-label")
                            yield Select(
                                THEME_OPTIONS,
                                value=self.theme,
                                allow_blank=False,
                                id="set-theme",
                                classes="setting-control",
                            )
                        with Horizontal(classes="setting-row"):
                            yield Label("Benchmark Domain:", classes="setting-label")
                            yield Input(
                                value=self._settings.benchmark_domain,
                                id="set-bench-domain",
                                classes="setting-control",
                            )
                        with Horizontal(classes="setting-row"):
                            yield Label("Watch Interval (seconds):", classes="setting-label")
                            yield Input(
                                value=str(self._settings.watch_interval_sec),
                                id="set-watch-interval",
                                classes="setting-control",
                            )
                        with Horizontal(classes="setting-row"):
                            yield Label("Failover Threshold (ms):", classes="setting-label")
                            yield Input(
                                value=str(self._settings.watch_failover_threshold_ms),
                                id="set-watch-threshold",
                                classes="setting-control",
                            )
                        with Horizontal(classes="inline-form"):
                            yield Button("Save Settings", id="btn-save-settings", variant="primary")
                            yield Button("Toggle Theme [T]", id="btn-toggle-theme", variant="default")
                    with Vertical(classes="section-card"):
                        yield Label("Multi-Adapter Batch Apply", classes="section-title")
                        with Horizontal(classes="setting-row"):
                            yield Label("Exclude VPN / Tunnel Adapters:", classes="setting-label")
                            yield Switch(value=True, id="set-exclude-vpn")
                        with Horizontal(classes="inline-form"):
                            yield Button(
                                "Apply Highlighted Provider to All Connected Adapters",
                                id="btn-batch-apply",
                                variant="warning",
                            )

        yield Footer()

    # ------------------------------------------------------------------
    # Lifecycle & Responsive Sizing
    # ------------------------------------------------------------------

    def on_mount(self) -> None:
        self._init_tables()
        self._update_compact_mode()
        self._reload_data_sync()
        self._render_all()
        self.query_one("#providers-table", DataTable).focus()

    def on_resize(self) -> None:
        self._update_compact_mode()

    def on_unmount(self) -> None:
        self._stop_watch_thread()

    def _update_compact_mode(self) -> None:
        is_compact = self.size.width < 105 or self.size.height < 28
        self.set_class(is_compact, "compact")

    def _init_tables(self) -> None:
        prov_table = self.query_one("#providers-table", DataTable)
        prov_table.add_columns("#", "★", "Provider", "Category", "IPv4", "IPv6", "Latency", "Status")

        v6_table = self.query_one("#ipv6-table", DataTable)
        v6_table.add_columns("Provider", "Primary IPv6", "Secondary IPv6", "IPv4 Pair", "Category")

        prof_table = self.query_one("#profiles-table", DataTable)
        prof_table.add_columns("Name", "IPv4", "IPv6", "DoH", "Description")

        watch_table = self.query_one("#watch-table", DataTable)
        watch_table.add_columns("Time", "Status", "Latency", "Active DNS", "Notes")

        hist_table = self.query_one("#history-table", DataTable)
        hist_table.add_columns("#", "Time", "Mode", "IPv4", "IPv6")

        rec_table = self.query_one("#recents-table", DataTable)
        rec_table.add_columns("#", "Provider", "Primary DNS")

    # ------------------------------------------------------------------
    # Data Loading & Rendering
    # ------------------------------------------------------------------

    def _current_dns(self) -> Dict[str, Any]:
        if not self.active_adapter:
            return {
                "servers": [],
                "static_servers": [],
                "ipv6_servers": [],
                "static_ipv6_servers": [],
                "is_dhcp": True,
                "is_static": False,
                "is_v6_static": False,
                "is_router_default": False,
                "ipv6_enabled": False,
                "ips": [],
                "gateways": [],
            }
        return self.dns_configs.get(self.active_adapter) or {
            "servers": [],
            "static_servers": [],
            "ipv6_servers": [],
            "static_ipv6_servers": [],
            "is_dhcp": True,
            "is_static": False,
            "is_v6_static": False,
            "is_router_default": False,
            "ipv6_enabled": True,
            "ips": [],
            "gateways": [],
        }

    def _reload_data_sync(self) -> None:
        self._settings = storage.load_settings()
        try:
            adapters, primary, dns_configs = network.get_all_adapters_and_config()
        except Exception as exc:
            adapters, primary, dns_configs = [], None, {}
            self._status_note = f"Adapter discovery error: {exc}"

        self.adapters = adapters
        self.dns_configs = dns_configs

        if not adapters:
            self.active_adapter = None
            if not self._status_note:
                self._status_note = (
                    "No network adapters found. DNS switching is disabled until an interface is available."
                )
        elif self._initial_adapter and any(a["name"].lower() == self._initial_adapter.lower() for a in adapters):
            self.active_adapter = next(
                a["name"] for a in adapters if a["name"].lower() == self._initial_adapter.lower()
            )
            self._initial_adapter = None
        elif self.active_adapter and any(a["name"].lower() == self.active_adapter.lower() for a in adapters):
            self.active_adapter = next(
                a["name"] for a in adapters if a["name"].lower() == self.active_adapter.lower()
            )
        else:
            self.active_adapter = primary or adapters[0]["name"]

        self._all_providers = storage.get_all_providers()

    def _render_all(self) -> None:
        self._render_dashboard()
        self._render_providers_table()
        self._render_ipv6_view()
        self._render_profiles_table()
        self._render_history_views()

    def _render_dashboard(self) -> None:
        cur = self._current_dns()
        servers = cur.get("servers", [])
        v6_servers = cur.get("ipv6_servers", [])
        ipv6_enabled = cur.get("ipv6_enabled", True)
        is_v6_static = cur.get("is_v6_static", bool(cur.get("static_ipv6_servers")))
        is_router_default = cur.get("is_router_default", False)
        active_ip = cur.get("ips", [None])[0] if cur.get("ips") else None

        if self.active_adapter:
            ip_part = f" ({escape(str(active_ip))})" if active_ip else ""
            adapter_text = f"[b]Adapter:[/b] [cyan]{escape(self.active_adapter)}[/cyan]{ip_part}"
        else:
            adapter_text = "[b]Adapter:[/b] [red]None detected[/red]"

        if self.dry_run:
            priv_text = "[b]Mode:[/b] [yellow]DRY RUN (no changes)[/yellow]"
        elif network.is_admin():
            priv_text = "[b]Priv:[/b] [green]Admin / Root[/green]"
        elif sys.platform.startswith("linux"):
            priv_text = "[b]Priv:[/b] [cyan]User (Polkit)[/cyan]"
        else:
            priv_text = "[b]Priv:[/b] [yellow]Standard User[/yellow]"

        health_color = "green" if self._health_status.startswith("OK") else (
            "red" if self._health_status in ("Down", "Unreachable") else "dim"
        )
        health_text = f"[b]Health:[/b] [{health_color}]{escape(self._health_status)}[/{health_color}]"

        if not servers or (is_router_default and not storage.identify_dns_provider(servers, ipv6_ips=v6_servers)):
            v4_text = "[b]IPv4:[/b] [italic yellow]Automatic (DHCP)[/italic yellow]"
        else:
            v4_text = f"[b]IPv4:[/b] [green]{escape(' | '.join(servers[:2]))}[/green]"

        if not ipv6_enabled:
            v6_text = "[b]IPv6:[/b] [yellow]Disabled on adapter[/yellow]"
        elif v6_servers:
            kind = "Static" if is_v6_static else "Auto"
            v6_text = f"[b]IPv6:[/b] [green]{escape(' | '.join(v6_servers[:2]))}[/green] [dim]({kind})[/dim]"
        else:
            v6_text = "[b]IPv6:[/b] [italic yellow]Automatic (DHCPv6/RA)[/italic yellow]"

        matched = storage.identify_dns_provider(servers, ipv6_ips=v6_servers) if self.active_adapter else None
        if matched:
            profile_text = f"[b]Profile:[/b] [magenta]● {escape(matched)}[/magenta]"
        elif is_router_default and not v6_servers:
            profile_text = "[b]Profile:[/b] [dim]Router Default[/dim]"
        elif not self.active_adapter:
            profile_text = "[b]Profile:[/b] [dim]—[/dim]"
        else:
            profile_text = "[b]Profile:[/b] [dim]Custom / Unmatched[/dim]"

        depth = len(storage.get_history_stack(self.active_adapter)) if self.active_adapter else 0
        undo_text = f"[b]Undo:[/b] {depth} saved [dim]([U])[/dim]"

        self.query_one("#dash-adapter", Static).update(adapter_text)
        self.query_one("#dash-priv", Static).update(priv_text)
        self.query_one("#dash-health", Static).update(health_text)
        self.query_one("#dash-v4", Static).update(v4_text)
        self.query_one("#dash-v6", Static).update(v6_text)
        self.query_one("#dash-profile", Static).update(profile_text)
        self.query_one("#dash-undo", Static).update(undo_text)

        note_widget = self.query_one("#dash-note", Static)
        if self._status_note:
            note_widget.update(escape(self._status_note))
            note_widget.remove_class("hidden")
        else:
            note_widget.add_class("hidden")

    def _filtered_providers(self) -> List[Dict[str, Any]]:
        if self.active_filter == "all":
            items = storage.get_all_providers(pin_favorites=True)
        elif self.active_filter == "ipv6":
            items = [p for p in storage.get_all_providers(pin_favorites=True) if p.get("ipv6_1")]
        else:
            items = storage.get_all_providers(category=self.active_filter, pin_favorites=True)

        q = self.search_query.strip().lower()
        if not q:
            return items

        def matches(p: Dict[str, Any]) -> bool:
            haystack = " ".join([
                str(p.get("name", "")),
                str(p.get("dns1", "")),
                str(p.get("dns2", "")),
                str(p.get("ipv6_1", "")),
                str(p.get("ipv6_2", "")),
                str(p.get("category", "")),
                str(p.get("desc", "")),
                " ".join(str(t) for t in p.get("tags", [])),
            ]).lower()
            return q in haystack

        return [p for p in items if matches(p)]

    def _render_providers_table(self) -> None:
        table = self.query_one("#providers-table", DataTable)
        prev_row = table.cursor_row
        table.clear()
        self._provider_row_map.clear()

        favorites = set(storage.get_favorites())
        cur = self._current_dns()
        active_name = (
            storage.identify_dns_provider(cur.get("servers", []), ipv6_ips=cur.get("ipv6_servers", []))
            if self.active_adapter
            else None
        )
        self._visible_providers = self._filtered_providers()

        for idx, prov in enumerate(self._visible_providers, 1):
            name = prov["name"]
            is_fav = name in favorites
            is_act = bool(active_name and name.lower() == active_name.lower())
            v4 = prov.get("dns1") or "IPv6-only"
            v6 = _short_v6(prov.get("ipv6_1", ""), prov.get("ipv6_2", ""))
            bench = self._benchmark_results.get(name) or self._benchmark_results.get(_provider_key(prov))
            lat_str = _format_latency(bench)
            status_str = "● Active" if is_act else ""
            row_key = f"prov-{idx}"
            self._provider_row_map[row_key] = prov
            table.add_row(
                str(idx),
                "★" if is_fav else "",
                name,
                prov.get("category", "General"),
                v4,
                v6,
                lat_str,
                status_str,
                key=row_key,
            )

        if self._visible_providers:
            target_row = min(prev_row, len(self._visible_providers) - 1) if prev_row >= 0 else 0
            table.move_cursor(row=target_row)
            self._update_provider_detail(self._visible_providers[target_row])
        else:
            self._update_provider_detail(None)

    def _update_provider_detail(self, provider: Optional[Dict[str, Any]]) -> None:
        if not self.is_running:
            return
        try:
            title = self.query_one("#detail-title", Label)
            body = self.query_one("#detail-body", Static)
        except NoMatches:
            return
        if not provider:
            title.update("No matching providers")
            body.update("Clear the search filter or enter a valid IPv4/IPv6 address and press Enter.")
            return

        favorites = set(storage.get_favorites())
        is_fav = provider["name"] in favorites
        fav_label = "★ Pinned Favorite" if is_fav else "Not pinned"
        v4_pair = ", ".join(x for x in (provider.get("dns1", ""), provider.get("dns2", "")) if x) or "None (IPv6-only)"
        v6_pair = ", ".join(x for x in (provider.get("ipv6_1", ""), provider.get("ipv6_2", "")) if x) or "None"
        doh = provider.get("doh_url") or "—"
        dot = provider.get("dot_host") or "—"
        bench = self._benchmark_results.get(provider["name"])
        bench_text = _format_latency(bench) if bench else "Not tested yet"

        title.update(provider["name"])
        lines = [
            f"[b]Category:[/b] {escape(provider.get('category', 'General'))}  •  {fav_label}",
            f"[b]IPv4:[/b] {escape(v4_pair)}",
            f"[b]IPv6:[/b] {escape(v6_pair)}",
            f"[b]DoH:[/b] {escape(doh)}",
            f"[b]DoT:[/b] {escape(dot)}",
            f"[b]Latency:[/b] {escape(bench_text)}",
        ]
        if provider.get("desc"):
            lines.append(f"\n[dim]{escape(provider['desc'])}[/dim]")
        body.update("\n".join(lines))

    def _render_ipv6_view(self) -> None:
        cur = self._current_dns()
        v6_enabled = cur.get("ipv6_enabled", True)
        v6_servers = cur.get("ipv6_servers", [])
        if not self.active_adapter:
            summary = "[red]No active adapter detected.[/red]"
        elif not v6_enabled:
            summary = (
                f"[b]Adapter:[/b] {escape(self.active_adapter)}  |  "
                "[yellow]IPv6 appears disabled/unavailable on this adapter. IPv4 remains unaffected.[/yellow]"
            )
        else:
            active_v6 = ", ".join(v6_servers) if v6_servers else "Automatic (DHCPv6 / RA)"
            kind = "Static" if cur.get("is_v6_static") else "Auto"
            summary = (
                f"[b]Adapter:[/b] {escape(self.active_adapter)}  |  "
                f"[b]Active IPv6:[/b] [green]{escape(active_v6)}[/green] ({kind})  |  "
                f"[b]Policy:[/b] [cyan]{escape(self._settings.ipv6_mode)}[/cyan]"
            )
        self.query_one("#ipv6-status-summary", Static).update(summary)

        policy_select = self.query_one("#ipv6-policy-select", Select)
        if policy_select.value != self._settings.ipv6_mode:
            policy_select.value = self._settings.ipv6_mode

        table = self.query_one("#ipv6-table", DataTable)
        table.clear()
        self._ipv6_row_map.clear()
        v6_providers = [p for p in storage.get_all_providers(pin_favorites=True) if p.get("ipv6_1")]
        for idx, prov in enumerate(v6_providers, 1):
            row_key = f"v6-{idx}"
            self._ipv6_row_map[row_key] = prov
            v4_pair = ", ".join(x for x in (prov.get("dns1", ""), prov.get("dns2", "")) if x) or "IPv6-only"
            table.add_row(
                prov["name"],
                prov.get("ipv6_1", ""),
                prov.get("ipv6_2", "") or "—",
                v4_pair,
                prov.get("category", "General"),
                key=row_key,
            )

    def _render_profiles_table(self) -> None:
        table = self.query_one("#profiles-table", DataTable)
        table.clear()
        self._profile_row_map.clear()
        customs = storage.load_custom_dns()
        for idx, prof in enumerate(customs, 1):
            row_key = f"cust-{idx}"
            self._profile_row_map[row_key] = prof
            v4 = ", ".join(x for x in (prof.get("dns1", ""), prof.get("dns2", "")) if x) or "—"
            v6 = ", ".join(x for x in (prof.get("ipv6_1", ""), prof.get("ipv6_2", "")) if x) or "—"
            table.add_row(
                prof.get("name", ""),
                v4,
                v6,
                "Yes" if prof.get("doh_url") else "—",
                prof.get("desc", ""),
                key=row_key,
            )

    def _render_history_views(self) -> None:
        hist_table = self.query_one("#history-table", DataTable)
        hist_table.clear()
        self._history_row_map.clear()
        stack = list(reversed(storage.get_history_stack(self.active_adapter))) if self.active_adapter else []
        for idx, entry in enumerate(stack, 1):
            row_key = f"hist-{idx}"
            self._history_row_map[row_key] = entry
            ts = entry.get("timestamp")
            time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "—"
            mode = "DHCP" if entry.get("is_dhcp") and not entry.get("is_v6_static") else "Static"
            v4 = ", ".join(entry.get("servers", [])) or "Auto"
            v6 = ", ".join(entry.get("ipv6_servers", [])) or "Auto"
            hist_table.add_row(str(idx), time_str, mode, v4, v6, key=row_key)

        rec_table = self.query_one("#recents-table", DataTable)
        rec_table.clear()
        self._recent_row_map.clear()
        all_by_name = {p["name"].lower(): p for p in storage.get_all_providers(pin_favorites=False)}
        for idx, name in enumerate(storage.get_recent_providers(), 1):
            row_key = f"rec-{idx}"
            prov = all_by_name.get(name.lower())
            if prov:
                self._recent_row_map[row_key] = prov
                primary = prov.get("dns1") or prov.get("ipv6_1") or "—"
            else:
                primary = "—"
            rec_table.add_row(str(idx), name, primary, key=row_key)

    def _render_watch_table(self) -> None:
        table = self.query_one("#watch-table", DataTable)
        table.clear()
        for t in reversed(self._watch_ticks[-20:]):
            ts = t.get("timestamp") or time.time()
            time_str = time.strftime("%H:%M:%S", time.localtime(ts))
            status_val = str(t.get("status", "unknown")).upper()
            lat = f"{t['latency_ms']:.1f}ms" if t.get("latency_ms") is not None else "TIMEOUT"
            servers = ", ".join(t.get("servers", [])) or "None"
            note = t.get("failover_event") or ""
            table.add_row(time_str, status_val, lat, servers, note)

    def _render_leak_report(self, report: Dict[str, Any]) -> None:
        score = report.get("security_score", "UNKNOWN")
        color_map = {
            "SECURE": "green",
            "WARNING": "yellow",
            "LEAK_RISK": "yellow",
            "UNREACHABLE": "yellow",
            "COMPROMISED": "red",
        }
        sc_color = color_map.get(score, "cyan")
        lines = [
            f"[b]Security Posture:[/b] [{sc_color}][b]{escape(score)}[/b][/{sc_color}]  |  "
            f"[b]Adapter:[/b] {escape(str(report.get('adapter', '—')))}",
            f"[b]Configured IPv4:[/b] {escape(', '.join(report.get('configured_dns', [])) or 'DHCP / None')}  |  "
            f"[b]IPv6:[/b] {escape(', '.join(report.get('ipv6_dns', [])) or 'None')}",
            f"[b]Resolver Health:[/b] {'Responsive' if report.get('resolver_responsive') else 'No Response'}  |  "
            f"[b]Configured Egress:[/b] {escape(str(report.get('configured_resolver_egress') or 'Unresolved'))}  |  "
            f"[b]OS Egress:[/b] {escape(str(report.get('system_resolver_egress') or 'Unresolved'))}",
            f"[b]NXDOMAIN:[/b] {escape(str(report.get('nxdomain_status', '—')))}  |  "
            f"[b]Tampering:[/b] {escape(str(report.get('tampering_status', '—')))}",
        ]
        warnings = report.get("warnings") or []
        if warnings:
            lines.append("[b][yellow]Warnings:[/yellow][/b]")
            for w in warnings:
                lines.append(f"  • {escape(str(w))}")
        self.query_one("#leak-report", Static).update("\n".join(lines))

    # ------------------------------------------------------------------
    # Operation Bar Helpers
    # ------------------------------------------------------------------

    def _set_op_status(self, message: str, progress: Optional[float] = None, total: float = 100.0) -> None:
        bar = self.query_one("#op-bar", Horizontal)
        label = self.query_one("#op-label", Static)
        pbar = self.query_one("#op-progress", ProgressBar)
        bar.remove_class("hidden")
        label.update(escape(message))
        if progress is None:
            pbar.update(total=None)
        else:
            pbar.update(total=total, progress=progress)

    def _clear_op_status(self) -> None:
        self.query_one("#op-bar", Horizontal).add_class("hidden")

    # ------------------------------------------------------------------
    # Highlighted Row Helpers
    # ------------------------------------------------------------------

    def _get_selected_provider(self) -> Optional[Dict[str, Any]]:
        table = self.query_one("#providers-table", DataTable)
        if not self._visible_providers:
            return None
        row = table.cursor_row
        if 0 <= row < len(self._visible_providers):
            return self._visible_providers[row]
        return None

    def _get_selected_ipv6_provider(self) -> Optional[Dict[str, Any]]:
        table = self.query_one("#ipv6-table", DataTable)
        keys = list(self._ipv6_row_map.keys())
        row = table.cursor_row
        if 0 <= row < len(keys):
            return self._ipv6_row_map[keys[row]]
        return None

    def _get_selected_custom_profile(self) -> Optional[Dict[str, Any]]:
        table = self.query_one("#profiles-table", DataTable)
        keys = list(self._profile_row_map.keys())
        row = table.cursor_row
        if 0 <= row < len(keys):
            return self._profile_row_map[keys[row]]
        return None

    def _get_selected_history_entry(self) -> Optional[Dict[str, Any]]:
        table = self.query_one("#history-table", DataTable)
        keys = list(self._history_row_map.keys())
        row = table.cursor_row
        if 0 <= row < len(keys):
            return self._history_row_map[keys[row]]
        return None

    def _get_selected_recent_provider(self) -> Optional[Dict[str, Any]]:
        table = self.query_one("#recents-table", DataTable)
        keys = list(self._recent_row_map.keys())
        row = table.cursor_row
        if 0 <= row < len(keys):
            return self._recent_row_map[keys[row]]
        return None

    # ------------------------------------------------------------------
    # Background Workers (Non-blocking UI)
    # ------------------------------------------------------------------

    @work(thread=True)
    def _worker_refresh(self) -> None:
        if self.is_running:
            self.call_from_thread(self._set_op_status, "Refreshing adapters and live DNS configuration...")
        try:
            adapters, primary, dns_configs = network.get_all_adapters_and_config()
            if not self.is_running:
                return
            self.call_from_thread(self._on_refresh_complete, adapters, primary, dns_configs, None)
        except Exception as exc:
            if self.is_running:
                self.call_from_thread(self._on_refresh_complete, [], None, {}, str(exc))

    def _on_refresh_complete(
        self,
        adapters: List[Dict[str, Any]],
        primary: Optional[str],
        dns_configs: Dict[str, Dict[str, Any]],
        error: Optional[str],
    ) -> None:
        self._clear_op_status()
        if error:
            self._status_note = f"Refresh failed: {error}"
            self.notify(f"Refresh failed: {error}", severity="error")
            self._render_dashboard()
            return
        self.adapters = adapters
        self.dns_configs = dns_configs
        if not adapters:
            self.active_adapter = None
            self._status_note = "No network adapters found."
        elif self.active_adapter and any(a["name"].lower() == self.active_adapter.lower() for a in adapters):
            self.active_adapter = next(
                a["name"] for a in adapters if a["name"].lower() == self.active_adapter.lower()
            )
            self._status_note = ""
        else:
            self.active_adapter = primary or adapters[0]["name"]
            self._status_note = ""
        self._all_providers = storage.get_all_providers()
        self._render_all()

    @work(thread=True)
    def _worker_apply_provider(self, provider: Dict[str, Any], ipv6_only: bool = False) -> None:
        if not self.active_adapter:
            if self.is_running:
                self.call_from_thread(self.notify, "No active network adapter available.", severity="error")
            return

        adapter = self.active_adapter
        current_dns = dict(self._current_dns())
        settings = self._settings
        dns1 = None if ipv6_only else (provider.get("dns1") or None)
        dns2 = None if ipv6_only else (provider.get("dns2") or None)
        ipv6_1 = provider.get("ipv6_1") or None
        ipv6_2 = provider.get("ipv6_2") or None
        effective_v6_mode = "dual_stack" if ipv6_only else settings.ipv6_mode

        label = f"Applying {provider['name']} ({'IPv6-only' if ipv6_only else 'DNS'}) on {adapter}..."
        if self.is_running:
            self.call_from_thread(self._set_op_status, label)

        if not self.dry_run:
            storage.push_dns_history(adapter, current_dns)
            storage.record_recent_provider(provider["name"])

        try:
            ok, msg, rolled_back = network.apply_dns_safe(
                adapter_name=adapter,
                dns1=dns1,
                dns2=dns2,
                ipv6_1=ipv6_1,
                ipv6_2=ipv6_2,
                ipv6_mode=effective_v6_mode,
                previous_dns=current_dns,
                verify=settings.safe_rollback and not self.dry_run,
                dry_run=self.dry_run,
                enable_encrypted=self.enable_encrypted,
                doh_url=provider.get("doh_url"),
                dot_host=provider.get("dot_host"),
            )
            adapters, primary, dns_configs = network.get_all_adapters_and_config()
        except Exception as exc:
            if self.is_running:
                self.call_from_thread(self._on_apply_complete, provider["name"], False, str(exc), False, None, None, None)
            return

        if self.is_running:
            self.call_from_thread(
                self._on_apply_complete,
                provider["name"],
                ok,
                msg,
                rolled_back,
                adapters,
                primary,
                dns_configs,
            )

    def _on_apply_complete(
        self,
        provider_name: str,
        ok: bool,
        msg: str,
        rolled_back: bool,
        adapters: Optional[List[Dict[str, Any]]],
        primary: Optional[str],
        dns_configs: Optional[Dict[str, Dict[str, Any]]],
    ) -> None:
        self._clear_op_status()
        if adapters is not None and dns_configs is not None:
            self.adapters = adapters
            self.dns_configs = dns_configs
            if self.active_adapter and not any(a["name"].lower() == self.active_adapter.lower() for a in adapters):
                self.active_adapter = primary or (adapters[0]["name"] if adapters else None)

        if ok:
            prefix = "[DRY RUN] " if self.dry_run else ""
            self._status_note = ""
            self._health_status = "OK" if not self.dry_run else self._health_status
            self.notify(f"{prefix}Applied {provider_name}: {msg}", severity="information")
            self._render_all()
            if self._settings.auto_exit_after_apply and not self.dry_run:
                self.exit()
        elif rolled_back:
            self._status_note = f"Auto-rollback triggered: {msg}"
            self.notify(msg, severity="warning", timeout=8)
            self._render_all()
        else:
            self._status_note = f"Apply failed: {msg}"
            self.notify(f"Failed to apply {provider_name}: {msg}", severity="error", timeout=6)
            self._render_all()

    @work(thread=True)
    def _worker_clear_dns(self, ipv6_only: bool = False) -> None:
        if not self.active_adapter:
            if self.is_running:
                self.call_from_thread(self.notify, "No active network adapter available.", severity="error")
            return
        adapter = self.active_adapter
        current_dns = dict(self._current_dns())
        action_label = "Resetting IPv6 DNS to DHCPv6..." if ipv6_only else "Resetting DNS to Automatic (DHCP)..."
        if self.is_running:
            self.call_from_thread(self._set_op_status, action_label)

        if not self.dry_run:
            storage.push_dns_history(adapter, current_dns)

        try:
            if ipv6_only:
                ok, msg = network.clear_dns_v6(adapter, dry_run=self.dry_run)
            else:
                ok, msg = network.clear_dns(adapter, dry_run=self.dry_run)
            adapters, primary, dns_configs = network.get_all_adapters_and_config()
        except Exception as exc:
            if self.is_running:
                self.call_from_thread(self._on_apply_complete, "DHCP Reset", False, str(exc), False, None, None, None)
            return

        label = "IPv6 DHCPv6 Reset" if ipv6_only else "DHCP Reset"
        if self.is_running:
            self.call_from_thread(self._on_apply_complete, label, ok, msg, False, adapters, primary, dns_configs)

    @work(thread=True)
    def _worker_restore_dns(self, entry: Dict[str, Any], from_stack: bool = False) -> None:
        if not self.active_adapter:
            if self.is_running:
                self.call_from_thread(self.notify, "No active network adapter available.", severity="error")
            return
        adapter = self.active_adapter
        if self.is_running:
            self.call_from_thread(self._set_op_status, f"Restoring previous DNS on {adapter}...")

        target_state = entry
        if from_stack and not self.dry_run:
            popped = storage.pop_dns_history(adapter)
            if not popped:
                if self.is_running:
                    self.call_from_thread(self._clear_op_status)
                    self.call_from_thread(self.notify, f"No undo history saved for '{adapter}'.", severity="warning")
                return
            target_state = popped

        try:
            ok, msg = network.restore_dns_state(adapter, target_state, dry_run=self.dry_run)
            adapters, primary, dns_configs = network.get_all_adapters_and_config()
        except Exception as exc:
            if self.is_running:
                self.call_from_thread(self._on_apply_complete, "Undo/Restore", False, str(exc), False, None, None, None)
            return

        if self.is_running:
            self.call_from_thread(self._on_apply_complete, "Undo/Restore", ok, msg, False, adapters, primary, dns_configs)

    @work(thread=True)
    def _worker_flush_cache(self) -> None:
        if self.is_running:
            self.call_from_thread(self._set_op_status, "Flushing OS DNS resolver cache...")
        try:
            ok, msg = network.flush_dns_cache(dry_run=self.dry_run)
        except Exception as exc:
            ok, msg = False, str(exc)

        def _finish() -> None:
            self._clear_op_status()
            self.notify(msg, severity="information" if ok else "error")

        if self.is_running:
            self.call_from_thread(_finish)

    @work(thread=True)
    def _worker_benchmark(self, auto_apply: bool = False) -> None:
        if self._op_busy:
            return
        self._op_busy = True
        providers = list(self._visible_providers or storage.get_all_providers())
        domain = self._settings.benchmark_domain
        total = max(1, len(providers))

        if self.is_running:
            self.call_from_thread(self._set_op_status, f"Benchmarking {len(providers)} DNS servers ({domain})...", 0, total)

        def on_progress(done: int, count: int, item: Dict[str, Any]) -> None:
            if self.is_running:
                name = item.get("name", "DNS")
                lat = _format_latency(item)
                self.call_from_thread(
                    self._set_op_status,
                    f"Benchmark [{done}/{count}] {name}: {lat}",
                    float(done),
                    float(max(1, count)),
                )

        try:
            results = benchmark.run_benchmark(
                providers,
                domain=domain,
                progress_callback=on_progress,
                max_workers=32,
            )
        except Exception as exc:
            self._op_busy = False
            if self.is_running:
                self.call_from_thread(self._clear_op_status)
                self.call_from_thread(self.notify, f"Benchmark failed: {exc}", severity="error")
            return

        self._op_busy = False
        if self.is_running:
            self.call_from_thread(self._on_benchmark_complete, results, auto_apply)

    def _on_benchmark_complete(self, results: List[Dict[str, Any]], auto_apply: bool) -> None:
        self._clear_op_status()
        for res in results:
            self._benchmark_results[res["name"]] = res
            prov = res.get("provider")
            if isinstance(prov, dict):
                self._benchmark_results[_provider_key(prov)] = res

        self._render_providers_table()
        valid = [r for r in results if r.get("status") == "ok" and r.get("latency") is not None]
        if not valid:
            self.notify("Benchmark finished: no DNS servers responded.", severity="warning")
            return

        fastest = valid[0]
        self._health_status = f"OK ({fastest['latency']:.1f}ms)"
        self._render_dashboard()
        self.notify(
            f"Fastest DNS: {fastest['name']} ({fastest['latency']:.1f}ms, {int(fastest.get('packet_loss_pct', 0))}% loss)",
            severity="information",
        )
        if auto_apply and isinstance(fastest.get("provider"), dict):
            self._worker_apply_provider(fastest["provider"], ipv6_only=False)

    @work(thread=True)
    def _worker_leak_test(self) -> None:
        if not self.active_adapter:
            if self.is_running:
                self.call_from_thread(self.notify, "No active network adapter available.", severity="error")
            return
        adapter = self.active_adapter
        cur = self._current_dns()
        if self.is_running:
            self.call_from_thread(self._set_op_status, f"Running DNS leak & hijacking audit on {adapter}...")

        try:
            report = leak_test.run_dns_leak_audit(
                adapter,
                cur.get("servers", []),
                ipv6_dns=cur.get("ipv6_servers", []),
            )
        except Exception as exc:
            if self.is_running:
                self.call_from_thread(self._clear_op_status)
                self.call_from_thread(self.notify, f"Leak audit failed: {exc}", severity="error")
            return

        def _finish() -> None:
            self._clear_op_status()
            self._last_leak_report = report
            self._render_leak_report(report)
            score = report.get("security_score", "UNKNOWN")
            self._health_status = "OK" if report.get("resolver_responsive") else "Unreachable"
            self._render_dashboard()
            sev = "information" if score == "SECURE" else ("error" if score == "COMPROMISED" else "warning")
            self.notify(f"Leak audit complete: {score}", severity=sev)

        if self.is_running:
            self.call_from_thread(_finish)

    @work(thread=True)
    def _worker_check_health(self) -> None:
        cur = self._current_dns()
        targets = list(cur.get("servers", [])) or list(cur.get("ipv6_servers", []))
        if not targets:
            if self.is_running:
                self.call_from_thread(self.notify, "No DNS servers configured to test.", severity="warning")
            return
        if self.is_running:
            self.call_from_thread(self._set_op_status, "Checking active DNS connectivity...")
        ok, latency, detail = network.verify_dns_connectivity(targets, test_domain=self._settings.benchmark_domain)

        def _finish() -> None:
            self._clear_op_status()
            self._health_status = f"OK ({latency:.1f}ms)" if (ok and latency is not None) else "Down"
            self._render_dashboard()
            self.notify(detail, severity="information" if ok else "warning")

        if self.is_running:
            self.call_from_thread(_finish)

    @work(thread=True)
    def _worker_watch(self, adapter: str, stop_event: threading.Event, auto_failover: bool) -> None:
        def on_tick(data: Dict[str, Any]) -> None:
            if not self.is_running or stop_event.is_set():
                return

            def _apply_tick() -> None:
                self._watch_ticks.append(data)
                if len(self._watch_ticks) > 50:
                    self._watch_ticks = self._watch_ticks[-50:]
                lat = data.get("latency_ms")
                if data.get("status") == "ok" and lat is not None:
                    self._health_status = f"OK ({lat:.1f}ms)"
                elif data.get("status") == "ok":
                    self._health_status = "OK"
                else:
                    self._health_status = "Down"
                self._render_dashboard()
                self._render_watch_table()
                if data.get("failover_event"):
                    self.notify(str(data["failover_event"]), severity="warning", timeout=6)

            self.call_from_thread(_apply_tick)

        try:
            watcher.watch_dns(
                adapter_name=adapter,
                interval=float(max(1, self._settings.watch_interval_sec)),
                threshold_ms=float(self._settings.watch_failover_threshold_ms),
                auto_failover=auto_failover and not self.dry_run,
                on_tick=on_tick,
                stop_event=stop_event,
            )
        finally:
            if self.is_running:
                self.call_from_thread(self._on_watch_stopped)

    def _stop_watch_thread(self) -> None:
        if self._watch_stop_event is not None:
            self._watch_stop_event.set()
            self._watch_stop_event = None
        self._watch_active = False

    def _on_watch_stopped(self) -> None:
        self._watch_active = False
        try:
            self.query_one("#btn-diag-watch", Button).label = "Start Watch [W]"
        except Exception:
            pass

    @work(thread=True)
    def _worker_batch_apply(self, provider: Dict[str, Any], exclude_vpn: bool) -> None:
        targets = [
            a["name"]
            for a in self.adapters
            if a.get("state", "").lower() == "connected" and not (exclude_vpn and a.get("type") == "VPN")
        ]
        if not targets:
            if self.is_running:
                self.call_from_thread(self.notify, "No matching connected adapters found.", severity="warning")
            return

        if self.is_running:
            self.call_from_thread(self._set_op_status, f"Applying {provider['name']} to {len(targets)} adapters...", 0, len(targets))

        results: List[Tuple[str, bool, str]] = []
        for idx, name in enumerate(targets, 1):
            cur = self.dns_configs.get(name) or {}
            if not self.dry_run:
                storage.push_dns_history(name, cur)
            ok, msg, _ = network.apply_dns_safe(
                adapter_name=name,
                dns1=provider.get("dns1") or None,
                dns2=provider.get("dns2") or None,
                ipv6_1=provider.get("ipv6_1") or None,
                ipv6_2=provider.get("ipv6_2") or None,
                ipv6_mode=self._settings.ipv6_mode,
                previous_dns=cur,
                verify=self._settings.safe_rollback and not self.dry_run,
                dry_run=self.dry_run,
                enable_encrypted=self.enable_encrypted,
                doh_url=provider.get("doh_url"),
                dot_host=provider.get("dot_host"),
            )
            results.append((name, ok, msg))
            if self.is_running:
                self.call_from_thread(
                    self._set_op_status,
                    f"Batch apply [{idx}/{len(targets)}] {name}",
                    float(idx),
                    float(len(targets)),
                )

        if not self.dry_run:
            storage.record_recent_provider(provider["name"])
        adapters, primary, dns_configs = network.get_all_adapters_and_config()

        def _finish() -> None:
            self._clear_op_status()
            self.adapters = adapters
            self.dns_configs = dns_configs
            ok_count = sum(1 for _, ok_flag, _ in results if ok_flag)
            self._render_all()
            sev = "information" if ok_count == len(results) else "warning"
            self.notify(f"Batch apply complete: {ok_count}/{len(results)} adapters updated.", severity=sev)

        if self.is_running:
            self.call_from_thread(_finish)

    # ------------------------------------------------------------------
    # Actions (Keybindings)
    # ------------------------------------------------------------------

    def action_quit_app(self) -> None:
        self._stop_watch_thread()
        self.exit()

    def action_switch_tab(self, tab_id: str) -> None:
        tabs = self.query_one("#main-tabs", TabbedContent)
        tabs.active = tab_id
        if tab_id == "tab-providers":
            self.query_one("#providers-table", DataTable).focus()
        elif tab_id == "tab-ipv6":
            self.query_one("#ipv6-table", DataTable).focus()
        elif tab_id == "tab-profiles":
            self.query_one("#profiles-table", DataTable).focus()
        elif tab_id == "tab-diagnostics":
            self.query_one("#btn-diag-leak", Button).focus()
        elif tab_id == "tab-history":
            self.query_one("#history-table", DataTable).focus()
        elif tab_id == "tab-settings":
            self.query_one("#btn-save-settings", Button).focus()

    def action_focus_search(self) -> None:
        self.query_one("#main-tabs", TabbedContent).active = "tab-providers"
        self.query_one("#search-input", Input).focus()

    def action_escape_context(self) -> None:
        search = self.query_one("#search-input", Input)
        if self.focused is search:
            if search.value:
                search.value = ""
                self.search_query = ""
                self._render_providers_table()
            self.query_one("#providers-table", DataTable).focus()
            return
        active = self.query_one("#main-tabs", TabbedContent).active
        if active == "tab-providers":
            self.query_one("#providers-table", DataTable).focus()

    def action_run_benchmark(self) -> None:
        self._worker_benchmark(auto_apply=False)

    def action_auto_best(self) -> None:
        self._worker_benchmark(auto_apply=True)

    def action_undo_dns(self) -> None:
        if not self.active_adapter:
            self.notify("No active network adapter available.", severity="error")
            return
        prev = storage.get_previous_dns(self.active_adapter)
        if not prev:
            self.notify(f"No undo history saved for '{self.active_adapter}'.", severity="warning")
            return
        self._worker_restore_dns(prev, from_stack=True)

    def action_reset_dhcp(self) -> None:
        self._worker_clear_dns(ipv6_only=False)

    def action_toggle_favorite(self) -> None:
        prov = self._get_selected_provider()
        if not prov:
            return
        storage.toggle_favorite(prov["name"])
        is_now_fav = prov["name"] in set(storage.get_favorites())
        self._render_providers_table()
        self.notify(
            f"{'Pinned' if is_now_fav else 'Unpinned'} favorite: {prov['name']}",
            severity="information",
        )

    def action_switch_adapter(self) -> None:
        if not self.adapters:
            self.notify("No network adapters detected.", severity="warning")
            return

        def _on_picked(name: Optional[str]) -> None:
            if name and name != self.active_adapter:
                self.active_adapter = name
                self._status_note = ""
                self._render_all()
                self.notify(f"Switched active adapter to {name}", severity="information")

        self.push_screen(AdapterModal(self.adapters, self.dns_configs, self.active_adapter), _on_picked)

    def action_flush_cache(self) -> None:
        self._worker_flush_cache()

    def action_run_leak_test(self) -> None:
        self.query_one("#main-tabs", TabbedContent).active = "tab-diagnostics"
        self._worker_leak_test()

    def action_toggle_watch(self) -> None:
        self.query_one("#main-tabs", TabbedContent).active = "tab-diagnostics"
        btn = self.query_one("#btn-diag-watch", Button)
        if self._watch_active:
            self._stop_watch_thread()
            btn.label = "Start Watch [W]"
            self.notify("Stopped live DNS health watch.", severity="information")
            return
        if not self.active_adapter:
            self.notify("No active adapter to monitor.", severity="error")
            return
        auto_failover = self.query_one("#switch-failover", Switch).value and not self.dry_run
        self._watch_stop_event = threading.Event()
        self._watch_active = True
        btn.label = "Stop Watch [W]"
        self._worker_watch(self.active_adapter, self._watch_stop_event, auto_failover)
        self.notify(f"Started live health watch on {self.active_adapter}", severity="information")

    def action_refresh_state(self) -> None:
        self._worker_refresh()

    def action_toggle_theme(self) -> None:
        new_theme = "textual-light" if self.theme == "textual-dark" else "textual-dark"
        self.theme = new_theme
        self._settings.tui_theme = new_theme
        storage.save_settings(self._settings)
        theme_sel = self.query_one("#set-theme", Select)
        if theme_sel.value != new_theme:
            theme_sel.value = new_theme
        self.notify(f"Theme switched to {'Light' if new_theme == 'textual-light' else 'Dark'}", severity="information")

    def action_show_help(self) -> None:
        self.push_screen(HelpModal())

    # ------------------------------------------------------------------
    # Quick IP / Search / Profile Handlers
    # ------------------------------------------------------------------

    def _submit_quick_query(self) -> None:
        raw = self.query_one("#search-input", Input).value.strip()
        if not raw:
            self.query_one("#providers-table", DataTable).focus()
            return

        # If input looks like IP address(es), validate and apply directly
        if any(ch in raw for ch in (".", ":")):
            target = storage.find_provider_by_query(raw, self._all_providers)
            if target:
                self._worker_apply_provider(target, ipv6_only=bool(target.get("ipv6_1") and not target.get("dns1")))
            else:
                self.notify(f"Invalid IP address or DNS pair: '{raw}'", severity="error")
            return

        # Exact match or single filtered result applies immediately; otherwise focus table
        exact = next((p for p in self._visible_providers if p["name"].lower() == raw.lower()), None)
        if exact:
            self._worker_apply_provider(exact, ipv6_only=False)
        elif len(self._visible_providers) == 1:
            self._worker_apply_provider(self._visible_providers[0], ipv6_only=False)
        else:
            self.query_one("#providers-table", DataTable).focus()

    def _apply_custom_ipv6(self) -> None:
        v6_1 = self.query_one("#ipv6-custom-1", Input).value.strip()
        v6_2 = self.query_one("#ipv6-custom-2", Input).value.strip()
        if not is_valid_ipv6(v6_1):
            self.notify(f"Invalid primary IPv6 address: '{v6_1}'", severity="error")
            return
        if v6_2 and not is_valid_ipv6(v6_2):
            self.notify(f"Invalid secondary IPv6 address: '{v6_2}'", severity="error")
            return
        prov = {
            "name": f"Custom IPv6 ({v6_1})",
            "dns1": "",
            "dns2": "",
            "ipv6_1": v6_1,
            "ipv6_2": v6_2,
        }
        self._worker_apply_provider(prov, ipv6_only=True)

    def _open_profile_editor(self, profile: Optional[Dict[str, Any]] = None) -> None:
        def _on_saved(data: Optional[Dict[str, Any]]) -> None:
            if not data:
                return
            if data.get("old_name"):
                ok = storage.update_custom_dns(
                    old_name=data["old_name"],
                    name=data["name"],
                    dns1=data["dns1"],
                    dns2=data["dns2"] or None,
                    desc=data["desc"],
                    ipv6_1=data["ipv6_1"] or None,
                    ipv6_2=data["ipv6_2"] or None,
                    doh_url=data["doh_url"] or None,
                )
                msg = f"Updated profile '{data['name']}'"
            else:
                ok = storage.add_custom_dns(
                    name=data["name"],
                    dns1=data["dns1"],
                    dns2=data["dns2"] or None,
                    desc=data["desc"],
                    ipv6_1=data["ipv6_1"] or None,
                    ipv6_2=data["ipv6_2"] or None,
                    doh_url=data["doh_url"] or None,
                )
                msg = f"Added profile '{data['name']}'"
            if ok:
                self._all_providers = storage.get_all_providers()
                self._render_all()
                self.notify(msg, severity="information")
            else:
                self.notify("Failed to save custom profile. Check IP addresses.", severity="error")

        self.push_screen(ProfileEditorModal(profile), _on_saved)

    def _delete_selected_profile(self) -> None:
        prof = self._get_selected_custom_profile()
        if not prof:
            self.notify("Select a custom profile to delete.", severity="warning")
            return

        def _on_confirm(confirmed: Optional[bool]) -> None:
            if not confirmed:
                return
            if storage.remove_custom_dns(prof["name"]):
                self._all_providers = storage.get_all_providers()
                self._render_all()
                self.notify(f"Deleted profile '{prof['name']}'", severity="information")
            else:
                self.notify(f"Could not delete profile '{prof['name']}'", severity="error")

        self.push_screen(
            ConfirmModal(
                "Delete Custom Profile",
                f"Remove custom DNS profile '{prof['name']}'?",
                confirm_label="Delete",
            ),
            _on_confirm,
        )

    def _export_profiles_modal(self) -> None:
        def _on_path(path: Optional[str]) -> None:
            if not path:
                return
            ok, msg = storage.export_profiles(path)
            self.notify(msg, severity="information" if ok else "error")

        self.push_screen(ExportImportModal(mode="export"), _on_path)

    def _import_profiles_modal(self) -> None:
        def _on_path(path: Optional[str]) -> None:
            if not path:
                return
            ok, msg = storage.import_profiles(path)
            if ok:
                self._all_providers = storage.get_all_providers()
                self._render_all()
            self.notify(msg, severity="information" if ok else "error")

        self.push_screen(ExportImportModal(mode="import"), _on_path)

    def _save_settings_form(self) -> None:
        domain = self.query_one("#set-bench-domain", Input).value.strip() or "cloudflare.com"
        raw_interval = self.query_one("#set-watch-interval", Input).value.strip()
        raw_threshold = self.query_one("#set-watch-threshold", Input).value.strip()

        try:
            interval = int(raw_interval)
            if interval < 1:
                raise ValueError
        except ValueError:
            self.notify("Watch interval must be a positive integer (seconds).", severity="error")
            return

        try:
            threshold = float(raw_threshold)
            if threshold <= 0:
                raise ValueError
        except ValueError:
            self.notify("Failover threshold must be a positive number (ms).", severity="error")
            return

        v6_sel = self.query_one("#set-ipv6-mode", Select).value
        theme_sel = self.query_one("#set-theme", Select).value
        self._settings.safe_rollback = self.query_one("#set-safe-rollback", Switch).value
        self._settings.auto_exit_after_apply = self.query_one("#set-auto-exit", Switch).value
        self.enable_encrypted = self.query_one("#set-encrypted", Switch).value
        if isinstance(v6_sel, str):
            self._settings.ipv6_mode = v6_sel
        if isinstance(theme_sel, str):
            self._settings.tui_theme = _normalize_theme_name(theme_sel)
            self.theme = self._settings.tui_theme
        self._settings.benchmark_domain = domain
        self._settings.watch_interval_sec = interval
        self._settings.watch_failover_threshold_ms = threshold

        if storage.save_settings(self._settings):
            self._render_dashboard()
            self._render_ipv6_view()
            self.notify("Settings saved.", severity="information")
        else:
            self.notify("Failed to save settings.", severity="error")

    # ------------------------------------------------------------------
    # Event Handlers
    # ------------------------------------------------------------------

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self.search_query = event.value
            self._render_providers_table()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "search-input":
            self._submit_quick_query()
        elif event.input.id in ("ipv6-custom-1", "ipv6-custom-2"):
            self._apply_custom_ipv6()

    def on_select_changed(self, event: Select.Changed) -> None:
        if not isinstance(event.value, str):
            return
        if event.select.id == "category-select":
            self.active_filter = event.value
            self._render_providers_table()
        elif event.select.id == "ipv6-policy-select":
            if event.value != self._settings.ipv6_mode:
                self._settings.ipv6_mode = event.value
                storage.save_settings(self._settings)
                self._render_ipv6_view()
                self._render_dashboard()
                self.notify(f"IPv6 policy updated to {event.value}", severity="information")

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "providers-table":
            row_key = str(event.row_key.value)
            prov = self._provider_row_map.get(row_key)
            self._update_provider_detail(prov)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        table_id = event.data_table.id
        row_key = str(event.row_key.value)
        if table_id == "providers-table":
            prov = self._provider_row_map.get(row_key)
            if prov:
                self._worker_apply_provider(prov, ipv6_only=bool(prov.get("ipv6_1") and not prov.get("dns1")))
        elif table_id == "ipv6-table":
            prov = self._ipv6_row_map.get(row_key)
            if prov:
                self._worker_apply_provider(prov, ipv6_only=True)
        elif table_id == "profiles-table":
            prof = self._profile_row_map.get(row_key)
            if prof:
                self._worker_apply_provider(prof, ipv6_only=bool(prof.get("ipv6_1") and not prof.get("dns1")))
        elif table_id == "history-table":
            entry = self._history_row_map.get(row_key)
            if entry:
                self._worker_restore_dns(entry, from_stack=False)
        elif table_id == "recents-table":
            prov = self._recent_row_map.get(row_key)
            if prov:
                self._worker_apply_provider(prov, ipv6_only=bool(prov.get("ipv6_1") and not prov.get("dns1")))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        # Providers toolbar & detail actions
        if bid == "btn-quick-ip":
            self._submit_quick_query()
        elif bid == "btn-auto-best":
            self.action_auto_best()
        elif bid == "btn-detail-apply":
            prov = self._get_selected_provider()
            if prov:
                self._worker_apply_provider(prov, ipv6_only=bool(prov.get("ipv6_1") and not prov.get("dns1")))
        elif bid == "btn-detail-v6":
            prov = self._get_selected_provider()
            if prov and prov.get("ipv6_1"):
                self._worker_apply_provider(prov, ipv6_only=True)
            else:
                self.notify("Selected provider has no IPv6 DNS addresses.", severity="warning")
        elif bid == "btn-detail-pin":
            self.action_toggle_favorite()
        elif bid == "btn-detail-dhcp":
            self.action_reset_dhcp()
        elif bid == "btn-detail-undo":
            self.action_undo_dns()
        elif bid == "btn-detail-bench":
            self.action_run_benchmark()
        elif bid == "btn-detail-flush":
            self.action_flush_cache()
        elif bid == "btn-detail-adapter":
            self.action_switch_adapter()
        # IPv6 tab
        elif bid == "btn-v6-clear":
            self._worker_clear_dns(ipv6_only=True)
        elif bid == "btn-v6-apply-only":
            prov = self._get_selected_ipv6_provider()
            if prov:
                self._worker_apply_provider(prov, ipv6_only=True)
        elif bid == "btn-v6-apply-dual":
            prov = self._get_selected_ipv6_provider()
            if prov:
                self._worker_apply_provider(prov, ipv6_only=False)
        elif bid == "btn-v6-custom-apply":
            self._apply_custom_ipv6()
        # Profiles tab
        elif bid == "btn-prof-add":
            self._open_profile_editor(None)
        elif bid == "btn-prof-edit":
            prof = self._get_selected_custom_profile()
            if prof:
                self._open_profile_editor(prof)
            else:
                self.notify("Select a custom profile to edit.", severity="warning")
        elif bid == "btn-prof-delete":
            self._delete_selected_profile()
        elif bid == "btn-prof-apply":
            prof = self._get_selected_custom_profile()
            if prof:
                self._worker_apply_provider(prof, ipv6_only=bool(prof.get("ipv6_1") and not prof.get("dns1")))
        elif bid == "btn-prof-export":
            self._export_profiles_modal()
        elif bid == "btn-prof-import":
            self._import_profiles_modal()
        # Diagnostics tab
        elif bid == "btn-diag-leak":
            self._worker_leak_test()
        elif bid == "btn-diag-watch":
            self.action_toggle_watch()
        elif bid == "btn-diag-check":
            self._worker_check_health()
        elif bid == "btn-diag-flush":
            self._worker_flush_cache()
        # History tab
        elif bid == "btn-hist-undo":
            self.action_undo_dns()
        elif bid == "btn-hist-restore":
            entry = self._get_selected_history_entry()
            if entry:
                self._worker_restore_dns(entry, from_stack=False)
            else:
                self.notify("No history snapshot selected.", severity="warning")
        elif bid == "btn-hist-recent":
            prov = self._get_selected_recent_provider()
            if prov:
                self._worker_apply_provider(prov, ipv6_only=bool(prov.get("ipv6_1") and not prov.get("dns1")))
            else:
                self.notify("No recent provider selected.", severity="warning")
        elif bid == "btn-hist-refresh":
            self.action_refresh_state()
        # Settings tab
        elif bid == "btn-save-settings":
            self._save_settings_form()
        elif bid == "btn-toggle-theme":
            self.action_toggle_theme()
        elif bid == "btn-batch-apply":
            prov = self._get_selected_provider()
            if not prov:
                self.notify("Select a provider on the Providers tab first.", severity="warning")
                return
            exclude_vpn = self.query_one("#set-exclude-vpn", Switch).value

            def _on_confirm(confirmed: Optional[bool]) -> None:
                if confirmed:
                    self._worker_batch_apply(prov, exclude_vpn=exclude_vpn)

            self.push_screen(
                ConfirmModal(
                    "Batch Apply DNS",
                    f"Apply '{prov['name']}' to all connected adapters"
                    f"{' (excluding VPN)' if exclude_vpn else ''}?",
                    confirm_label="Apply All",
                ),
                _on_confirm,
            )
