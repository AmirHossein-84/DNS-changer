"""
DNS Changer Pro - Textual TUI Modal Dialogs
Keyboard-first modal screens for help, adapter selection, custom profile CRUD,
JSON export/import paths, and action confirmation.
"""

from typing import Any, Dict, List, Optional

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Label, Static

from core.models import is_valid_ipv4, is_valid_ipv6

HELP_SHORTCUTS = [
    ("1 – 6", "Switch tabs (Providers, IPv6, Profiles, Diagnostics, History, Settings)"),
    ("/  or  Ctrl+F", "Focus search / quick IP input"),
    ("Enter", "Apply highlighted DNS (or submit search/IP)"),
    ("Esc", "Clear search / return focus to table / close modal"),
    ("b", "Run concurrent UDP latency benchmark"),
    ("a", "Auto-Best: benchmark and connect to fastest DNS"),
    ("u", "Undo previous DNS from history stack"),
    ("0", "Reset active adapter DNS to Automatic (DHCP)"),
    ("p", "Toggle favorite pin on highlighted provider"),
    ("s", "Switch active network adapter"),
    ("f", "Flush OS DNS resolver cache"),
    ("l", "Run DNS leak, hijack & tampering audit"),
    ("w", "Toggle live DNS health watch"),
    ("r", "Refresh adapters and live DNS configuration"),
    ("t", "Toggle dark / light theme"),
    ("?  or  F1", "Open this keyboard shortcut reference"),
    ("q  or  Ctrl+Q", "Quit DNS Changer TUI"),
]


class HelpModal(ModalScreen[None]):
    """Displays keyboard shortcuts and navigation help."""

    BINDINGS = [
        Binding("escape", "close", "Close", show=False),
        Binding("q", "close", "Close", show=False),
        Binding("question_mark", "close", "Close", show=False),
        Binding("f1", "close", "Close", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-box-wide"):
            yield Label("Keyboard Shortcuts & Navigation", classes="modal-title")
            yield DataTable(id="help-table", cursor_type="row", zebra_stripes=True)
            with Horizontal(classes="modal-buttons"):
                yield Button("Close [Esc]", id="help-close", variant="primary")

    def on_mount(self) -> None:
        table = self.query_one("#help-table", DataTable)
        table.add_columns("Shortcut", "Action")
        for key, desc in HELP_SHORTCUTS:
            table.add_row(key, desc)
        table.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "help-close":
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


class ConfirmModal(ModalScreen[bool]):
    """Reusable confirmation modal for destructive or batch actions."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
        Binding("y", "confirm", "Confirm", show=False),
        Binding("n", "cancel", "Cancel", show=False),
    ]

    def __init__(self, title: str, message: str, confirm_label: str = "Confirm") -> None:
        super().__init__()
        self._title = title
        self._message = message
        self._confirm_label = confirm_label

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-box"):
            yield Label(self._title, classes="modal-title")
            yield Static(self._message)
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel [Esc]", id="confirm-cancel", variant="default")
                yield Button(self._confirm_label, id="confirm-ok", variant="warning")

    def on_mount(self) -> None:
        self.query_one("#confirm-ok", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "confirm-ok":
            self.dismiss(True)
        else:
            self.dismiss(False)

    def action_confirm(self) -> None:
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)


class AdapterModal(ModalScreen[Optional[str]]):
    """Select active network adapter from discovered interfaces."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(
        self,
        adapters: List[Dict[str, Any]],
        dns_configs: Dict[str, Dict[str, Any]],
        active_adapter: Optional[str],
    ) -> None:
        super().__init__()
        self._adapters = adapters
        self._dns_configs = dns_configs
        self._active_adapter = active_adapter
        self._row_names: Dict[str, str] = {}

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-box-wide"):
            yield Label("Select Network Adapter", classes="modal-title")
            yield DataTable(id="adapter-table", cursor_type="row", zebra_stripes=True, classes="modal-table")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel [Esc]", id="adapter-cancel", variant="default")
                yield Button("Select [Enter]", id="adapter-select", variant="primary")

    def on_mount(self) -> None:
        table = self.query_one("#adapter-table", DataTable)
        table.add_columns("Status", "Adapter Name", "Type", "IP Address", "Active")
        active_idx = 0
        for idx, adapter in enumerate(self._adapters):
            name = adapter["name"]
            cfg = self._dns_configs.get(name, {})
            state = adapter.get("state", "Unknown")
            ip_val = cfg.get("ips", [""])[0] if cfg.get("ips") else "—"
            is_cur = bool(self._active_adapter and name.lower() == self._active_adapter.lower())
            if is_cur:
                active_idx = idx
            row_key = f"adapter-{idx}"
            self._row_names[row_key] = name
            table.add_row(
                "● Up" if state.lower() == "connected" else f"○ {state}",
                name,
                adapter.get("type", "Dedicated"),
                ip_val,
                "Active" if is_cur else "",
                key=row_key,
            )
        if self._adapters:
            table.move_cursor(row=active_idx)
        table.focus()

    def _dismiss_current(self) -> None:
        table = self.query_one("#adapter-table", DataTable)
        if not self._adapters:
            self.dismiss(None)
            return
        row_idx = table.cursor_row
        if 0 <= row_idx < len(self._adapters):
            self.dismiss(self._adapters[row_idx]["name"])
        else:
            self.dismiss(None)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key.value in self._row_names:
            self.dismiss(self._row_names[str(event.row_key.value)])
        else:
            self._dismiss_current()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "adapter-select":
            self._dismiss_current()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ProfileEditorModal(ModalScreen[Optional[Dict[str, Any]]]):
    """Add or edit a custom DNS profile (IPv4-only, IPv6-only, or dual-stack)."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, profile: Optional[Dict[str, Any]] = None) -> None:
        super().__init__()
        self._profile = profile

    def compose(self) -> ComposeResult:
        p = self._profile or {}
        title = f"Edit Custom Profile: {p.get('name', '')}" if self._profile else "Add Custom DNS Profile"
        with Vertical(classes="modal-box"):
            yield Label(title, classes="modal-title")
            with VerticalScroll(id="profile-form-scroll"):
                yield Label("Profile Name (required)", classes="modal-field-label")
                yield Input(value=str(p.get("name", "")), placeholder="e.g. My NextDNS", id="prof-name")
                yield Label("Primary IPv4 (optional if IPv6 provided)", classes="modal-field-label")
                yield Input(value=str(p.get("dns1", "")), placeholder="e.g. 1.1.1.1", id="prof-dns1")
                yield Label("Secondary IPv4 (optional)", classes="modal-field-label")
                yield Input(value=str(p.get("dns2", "")), placeholder="e.g. 1.0.0.1", id="prof-dns2")
                yield Label("Primary IPv6 (optional if IPv4 provided)", classes="modal-field-label")
                yield Input(value=str(p.get("ipv6_1", "")), placeholder="e.g. 2606:4700:4700::1111", id="prof-v6-1")
                yield Label("Secondary IPv6 (optional)", classes="modal-field-label")
                yield Input(value=str(p.get("ipv6_2", "")), placeholder="e.g. 2606:4700:4700::1001", id="prof-v6-2")
                yield Label("DoH URL (optional)", classes="modal-field-label")
                yield Input(value=str(p.get("doh_url", "")), placeholder="https://dns.example.com/dns-query", id="prof-doh")
                yield Label("Description (optional)", classes="modal-field-label")
                yield Input(value=str(p.get("desc", "")), placeholder="Custom DNS profile", id="prof-desc")
            yield Static("", id="prof-error", classes="modal-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel [Esc]", id="prof-cancel", variant="default")
                yield Button("Save Profile", id="prof-save", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#prof-name", Input).focus()

    def _validate_and_submit(self) -> None:
        name = self.query_one("#prof-name", Input).value.strip()
        dns1 = self.query_one("#prof-dns1", Input).value.strip()
        dns2 = self.query_one("#prof-dns2", Input).value.strip()
        ipv6_1 = self.query_one("#prof-v6-1", Input).value.strip()
        ipv6_2 = self.query_one("#prof-v6-2", Input).value.strip()
        doh_url = self.query_one("#prof-doh", Input).value.strip()
        desc = self.query_one("#prof-desc", Input).value.strip() or "Custom DNS"
        err = self.query_one("#prof-error", Static)

        if not name:
            err.update("Error: Profile name is required.")
            return
        if dns1 and not is_valid_ipv4(dns1):
            err.update(f"Error: Invalid primary IPv4 address '{dns1}'.")
            return
        if dns2 and not is_valid_ipv4(dns2):
            err.update(f"Error: Invalid secondary IPv4 address '{dns2}'.")
            return
        if dns2 and not dns1:
            err.update("Error: Enter a primary IPv4 address before secondary IPv4.")
            return
        if ipv6_1 and not is_valid_ipv6(ipv6_1):
            err.update(f"Error: Invalid primary IPv6 address '{ipv6_1}'.")
            return
        if ipv6_2 and not is_valid_ipv6(ipv6_2):
            err.update(f"Error: Invalid secondary IPv6 address '{ipv6_2}'.")
            return
        if ipv6_2 and not ipv6_1:
            err.update("Error: Enter a primary IPv6 address before secondary IPv6.")
            return
        if not dns1 and not ipv6_1:
            err.update("Error: Provide at least one valid IPv4 or IPv6 DNS address.")
            return

        self.dismiss({
            "old_name": self._profile.get("name") if self._profile else None,
            "name": name,
            "dns1": dns1,
            "dns2": dns2,
            "ipv6_1": ipv6_1,
            "ipv6_2": ipv6_2,
            "doh_url": doh_url,
            "desc": desc,
        })

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prof-save":
            self._validate_and_submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ExportImportModal(ModalScreen[Optional[str]]):
    """Prompts for JSON filepath when exporting or importing custom DNS profiles."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, mode: str = "export", default_path: str = "dns_profiles.json") -> None:
        super().__init__()
        self._mode = mode
        self._default_path = default_path

    def compose(self) -> ComposeResult:
        is_export = self._mode == "export"
        title = "Export Profiles to JSON" if is_export else "Import Profiles from JSON"
        btn_label = "Export" if is_export else "Import"
        with Vertical(classes="modal-box"):
            yield Label(title, classes="modal-title")
            yield Label("JSON File Path:", classes="modal-field-label")
            yield Input(value=self._default_path, placeholder="dns_profiles.json", id="path-input")
            yield Static("", id="path-error", classes="modal-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel [Esc]", id="path-cancel", variant="default")
                yield Button(btn_label, id="path-ok", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#path-input", Input).focus()

    def _submit(self) -> None:
        path = self.query_one("#path-input", Input).value.strip()
        if not path:
            self.query_one("#path-error", Static).update("Error: Please enter a file path.")
            return
        self.dismiss(path)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "path-input":
            self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "path-ok":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)
