"""
DNS Changer Pro - Optional Advanced Interactive Textual TUI Package
Always imported lazily so ordinary CLI commands never pay Textual import cost.
"""

import asyncio
import os
from typing import Optional

from ui.tui.app import DNSChangerApp


async def _run_smoke_test(
    initial_adapter: Optional[str] = None,
    initial_theme: Optional[str] = None,
    initial_category: Optional[str] = None,
) -> None:
    """Headless non-mutating smoke check used to validate frozen executables."""
    app = DNSChangerApp(
        initial_adapter=initial_adapter,
        dry_run=True,
        initial_theme=initial_theme,
        initial_category=initial_category,
    )
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause()
        app.query_one("#dashboard")
        app.query_one("#main-tabs")
        app.query_one("#providers-table")
        orig_theme = app.theme
        app.theme = "textual-light"
        await pilot.pause()
        assert app.theme == "textual-light", f"Theme did not switch: {app.theme}"
        app.theme = orig_theme
        await pilot.pause()
    print("TUI_SMOKE_OK")


def launch_tui(
    initial_adapter: Optional[str] = None,
    dry_run: bool = False,
    initial_theme: Optional[str] = None,
    initial_category: Optional[str] = None,
) -> None:
    """Launches the optional Textual interactive interface (or headless smoke check)."""
    if os.environ.get("DNS_CHANGER_TUI_SMOKE") == "1":
        asyncio.run(
            _run_smoke_test(
                initial_adapter=initial_adapter,
                initial_theme=initial_theme,
                initial_category=initial_category,
            )
        )
        return

    app = DNSChangerApp(
        initial_adapter=initial_adapter,
        dry_run=dry_run,
        initial_theme=initial_theme,
        initial_category=initial_category,
    )
    app.run()


__all__ = ["DNSChangerApp", "launch_tui"]
