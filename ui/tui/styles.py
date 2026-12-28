"""
DNS Changer Pro - Textual TUI Stylesheet
Inline CSS using Textual theme variables so both dark and light themes render
cleanly and PyInstaller never depends on external .tcss file paths.
"""

APP_CSS = """
Screen {
    background: $surface;
    color: $text;
}

.hidden {
    display: none;
}

/* Dashboard Summary Bar */
#dashboard {
    height: auto;
    margin: 0 1;
    padding: 0 1;
    background: $panel;
    border: round $primary;
}

.dash-row {
    height: auto;
    width: 100%;
    layout: horizontal;
}

.dash-cell {
    height: auto;
    width: 1fr;
    padding: 0 1;
    content-align: left middle;
}

.dash-cell-wide {
    width: 2fr;
}

.dash-cell-right {
    width: 1fr;
    text-align: right;
    content-align: right middle;
}

.dash-status-note {
    height: auto;
    padding: 0 1;
    color: $warning;
}

/* Slim Operation Progress / Status Strip */
#op-bar {
    height: auto;
    margin: 0 1;
    padding: 0 1;
    background: $boost;
    border: solid $accent;
    layout: horizontal;
    align: left middle;
}

#op-label {
    width: 1fr;
    color: $text;
    padding-right: 1;
}

#op-progress {
    width: 30;
}

/* Main Tabbed Content */
#main-tabs {
    height: 1fr;
    margin: 0 1;
}

ContentSwitcher {
    height: 1fr;
}

TabPane {
    height: 1fr;
    padding: 0;
}

/* Filter & Action Toolbars */
.toolbar {
    height: auto;
    width: 100%;
    layout: horizontal;
    align: left middle;
    padding: 0 0 1 0;
}

.toolbar > Input {
    width: 2fr;
    margin-right: 1;
}

.toolbar > Select {
    width: 28;
    margin-right: 1;
}

.toolbar > Button {
    margin-right: 1;
    min-width: 10;
}

/* Providers Split Layout */
#providers-split {
    height: 1fr;
    layout: horizontal;
}

#providers-table {
    width: 2fr;
    height: 1fr;
    border: round $primary-muted;
}

#provider-detail {
    width: 1fr;
    min-width: 32;
    max-width: 48;
    height: 1fr;
    margin-left: 1;
    padding: 1;
    background: $panel;
    border: round $accent;
    overflow-y: auto;
}

#detail-title {
    text-style: bold;
    color: $accent;
    margin-bottom: 1;
}

#detail-body {
    height: auto;
    margin-bottom: 1;
}

.detail-actions {
    height: auto;
    layout: grid;
    grid-size: 2;
    grid-gutter: 1;
    margin-top: 1;
}

.detail-actions Button {
    width: 100%;
    min-width: 8;
}

/* Tables across tabs */
.view-table {
    height: 1fr;
    border: round $primary-muted;
}

.section-card {
    height: auto;
    margin-bottom: 1;
    padding: 1;
    background: $panel;
    border: round $primary-muted;
}

.section-title {
    text-style: bold;
    color: $accent;
    margin-bottom: 1;
}

.inline-form {
    height: auto;
    layout: horizontal;
    align: left middle;
    margin-top: 1;
}

.inline-form Input {
    width: 1fr;
    margin-right: 1;
}

.inline-form Select {
    width: 26;
    margin-right: 1;
}

.inline-form Button {
    margin-right: 1;
}

/* Diagnostics Tab */
#leak-report {
    height: auto;
    max-height: 12;
    margin-bottom: 1;
    padding: 0 1;
    background: $panel;
    border: round $accent;
    overflow-y: auto;
}

.switch-row {
    height: auto;
    layout: horizontal;
    align: left middle;
    padding: 0 1;
    margin-right: 1;
}

.switch-label {
    margin-right: 1;
    color: $text;
}

/* History Tab */
#history-split {
    height: 1fr;
    layout: horizontal;
}

#history-pane {
    width: 3fr;
    height: 1fr;
    margin-right: 1;
}

#recents-pane {
    width: 2fr;
    height: 1fr;
}

/* Settings Tab */
#settings-scroll {
    height: 1fr;
    padding: 0 1;
}

.setting-row {
    height: auto;
    layout: horizontal;
    align: left middle;
    margin-bottom: 1;
}

.setting-label {
    width: 32;
    color: $text;
}

.setting-control {
    width: 36;
}

/* Compact Responsive Mode (width < 105 or height < 28) */
.compact #dashboard {
    padding: 0;
    margin: 0;
}

.compact #main-tabs {
    margin: 0;
}

.compact #op-bar {
    margin: 0;
}

.compact #providers-split {
    layout: vertical;
}

.compact #providers-table {
    width: 100%;
    height: 2fr;
}

.compact #provider-detail {
    width: 100%;
    min-width: 0;
    max-width: 100%;
    height: auto;
    max-height: 10;
    margin-left: 0;
    margin-top: 1;
    padding: 0 1;
}

.compact .detail-actions {
    grid-size: 4;
    margin-top: 0;
}

.compact #history-split {
    layout: vertical;
}

.compact #history-pane {
    width: 100%;
    margin-right: 0;
    margin-bottom: 1;
}

.compact #recents-pane {
    width: 100%;
}

.compact .setting-label {
    width: 24;
}

.compact .setting-control {
    width: 1fr;
}

/* Modal Dialogs */
ModalScreen {
    align: center middle;
    background: $background 60%;
}

.modal-box {
    width: 72;
    max-width: 94%;
    height: auto;
    max-height: 90%;
    padding: 1 2;
    background: $panel;
    border: thick $primary;
}

.modal-box-wide {
    width: 86;
    max-width: 96%;
    height: auto;
    max-height: 90%;
    padding: 1 2;
    background: $panel;
    border: thick $primary;
}

.modal-title {
    text-style: bold;
    color: $accent;
    margin-bottom: 1;
}

.modal-error {
    color: $error;
    height: auto;
    margin: 0 0 1 0;
}

.modal-buttons {
    height: auto;
    layout: horizontal;
    align: right middle;
    margin-top: 1;
}

.modal-buttons Button {
    margin-left: 1;
}

.modal-table {
    height: auto;
    max-height: 16;
    margin-bottom: 1;
}

.modal-field-label {
    margin-top: 0;
    color: $text-muted;
}

#help-table {
    height: auto;
    max-height: 20;
    margin-bottom: 1;
}

#profile-form-scroll {
    height: auto;
    max-height: 22;
}
"""
