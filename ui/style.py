STYLESHEET = """
QWidget {
    color: #e9f1fa; font-family: "Segoe UI"; font-size: 13px;
}
QMainWindow, QDialog { background: #0d131e; }
QFrame[panel="true"] { background: #151f2d; border: 1px solid #29384b; border-radius: 13px; }
QFrame[panel="toolbar"] { background: #131c29; border: 1px solid #263448; border-radius: 11px; }
QLabel[role="title"] { color: #f3f7fe; font-size: 27px; font-weight: 700; }
QLabel[role="section"] { color: #eef4fc; font-size: 16px; font-weight: 700; }
QLabel[role="videoTitle"] { color: #eef4fc; font-size: 14px; font-weight: 700; }
QLabel[role="muted"] { color: #9eafc4; }
QLabel[role="hint"] { color: #9eafc4; font-size: 12px; }
QLabel[role="timecode"] { color: #e6f4fe; font-family: "Consolas"; font-size: 14px; font-weight: 700; }
QLabel[role="accent"] { color: #8ff1d4; font-weight: 600; }
QLabel[role="error"] { color: #ffb1bd; }
QLabel[role="warning"] { color: #ffdb9c; }
QLabel[role="sourceBadge"], QLabel[role="modeBadge"] {
    color: #c0d1e3; background: #192638; border: 1px solid #32445a;
    border-radius: 7px; padding: 4px 9px; font-size: 12px; font-weight: 600;
}
QLabel[role="sourceBadge"][tone="sample"], QLabel[role="modeBadge"][tone="warning"] {
    color: #f5d092; background: #2a251f; border-color: #594630;
}
QLabel[role="sourceBadge"][tone="ready"], QLabel[role="modeBadge"][tone="ready"] {
    color: #90efda; background: #142e30; border-color: #28534f;
}
QLabel[role="modeBadge"][tone="error"] { color: #ffb1bd; background: #32222e; border-color: #67404e; }
QLabel[role="cameraDot"] {
    color: #83e9d4; background: #193737; border-radius: 7px; font-weight: 700; font-size: 15px;
}
QLabel[role="cameraDot"][side="rear"] { color: #b2bcff; background: #2a3152; }
QPushButton {
    color: #dce8f5; background: #1d2a3b; border: 1px solid #34465c;
    border-radius: 8px; padding: 7px 12px; font-weight: 600;
}
QPushButton:hover { background: #26394d; border-color: #577188; color: #f6f9ff; }
QPushButton:pressed { background: #31485c; }
QPushButton:focus { border: 1px solid #85e8d5; }
QPushButton:disabled { color: #8595ab; background: #171f2d; border-color: #293547; }
QPushButton[variant="primary"] {
    color: #102624; background: #85e9cf; border-color: #85e9cf; padding: 7px 14px;
}
QPushButton[variant="primary"]:hover { background: #a6f3df; border-color: #a6f3df; }
QPushButton[variant="primary"]:focus { border-color: #e3fff6; }
QPushButton[variant="primary"]:disabled { color: #8595ab; background: #171f2d; border-color: #293547; }
QPushButton[variant="quiet"] { background: transparent; border-color: #2f4054; }
QPushButton[variant="quiet"]:hover { background: #26394d; border-color: #577188; }
QPushButton[variant="quiet"]:disabled { background: transparent; border-color: #293547; color: #8595ab; }
QPushButton[variant="filter"] {
    color: #aebfd4; background: #182435; border-color: #2b3b51;
    border-radius: 7px; padding: 4px 8px; font-size: 12px;
}
QPushButton[variant="filter"]:checked {
    color: #9bf0dd; background: #1a3539; border-color: #3c716e;
}
QPushButton[variant="filter"]:hover { border-color: #638196; color: #dcf4fd; }
QPushButton[variant="filter"]:disabled { color: #8595ab; border-color: #293547; background: #171f2d; }
QPushButton[compact="true"] { padding: 4px 7px; min-width: 63px; }
QGraphicsView { background: #0a111b; border: 0; }
QSlider::groove:horizontal { height: 4px; background: #3a4b61; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #67dfc8; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; margin: -4px 0; border-radius: 6px; background: #b1f6e7; }
QSlider::groove:horizontal:disabled { background: #2a384a; }
QSlider::handle:horizontal:disabled { background: #526278; }
QSlider#rearSeek::sub-page:horizontal { background: #9ca9ff; }
QSlider#rearSeek::handle:horizontal { background: #c5ceff; }
QSlider#rearSeek::handle:horizontal:disabled { background: #526278; }
QSlider:focus { border: 1px solid #6acdbf; border-radius: 4px; }
QComboBox, QLineEdit, QPlainTextEdit {
    border: 1px solid #34465c; border-radius: 7px; background: #101a28;
    padding: 6px 8px; color: #e4eff8; selection-background-color: #2b5a65;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #72cbbb; }
QLineEdit { placeholder-text-color: #92a7bd; }
QLineEdit:disabled { color: #92a7bd; background: #141e2c; border-color: #29384b; }
QComboBox QAbstractItemView { background: #192637; color: #e4eff8; }
QTableView {
    background: #111b29; alternate-background-color: #152131;
    border: 1px solid #29394e; border-radius: 8px; gridline-color: #27364a;
    selection-background-color: #203e49; selection-color: #ecfffb;
}
QTableView::item { padding: 0 9px; }
QHeaderView::section {
    background: #1c2a3b; color: #b8cbe0; font-weight: 650;
    border: 0; border-bottom: 1px solid #34465e; padding: 7px 9px;
}
QSplitter::handle:vertical { height: 9px; background: #0d131e; }
QSplitter::handle:vertical:hover { background: #365262; }
QProgressBar { background: #293a4d; border-radius: 3px; min-height: 5px; max-height: 5px; }
QProgressBar::chunk { background: #7ce7cf; border-radius: 3px; }
QToolTip { background: #26374a; color: #eff7fd; border: 1px solid #536981; padding: 4px; }
QScrollBar:vertical { width: 12px; background: #142031; }
QScrollBar::handle:vertical { background: #475c73; border-radius: 5px; min-height: 22px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""
