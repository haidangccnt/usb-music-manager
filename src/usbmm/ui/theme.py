QSS = """
* { font-family: "Segoe UI", sans-serif; font-size: 10pt; }
QWidget { background: #14161c; color: #e6e8ee; }
QMainWindow, QDialog { background: #14161c; }
QLabel, QCheckBox, QRadioButton { background: transparent; }
QLabel#title { font-size: 12pt; font-weight: 600; color: #ffffff; }
QLabel#hint, QLabel#muted { color: #8b93a7; }
QLabel#ok { color: #5fd38d; }
QLabel#warn { color: #f0b429; }
QLabel#err { color: #ff6b6b; }
QFrame#panel { background: #1b1e27; border: 1px solid #262a36; border-radius: 10px; }
QFrame#playerbar { background: #1b1e27; border-top: 1px solid #262a36; }
QLineEdit, QComboBox, QSpinBox {
  background: #232735; border: 1px solid #2f3446; border-radius: 6px; padding: 6px 8px; selection-background-color: #4c7dff; }
QLineEdit:focus, QComboBox:focus { border-color: #4c7dff; }
QComboBox QAbstractItemView { background: #232735; selection-background-color: #4c7dff; border: 1px solid #2f3446; }
QPushButton { background: #2a2f40; border: 1px solid #353b50; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background: #343a50; }
QPushButton:pressed { background: #3d4460; }
QPushButton:disabled { color: #5d6478; background: #20232f; border-color: #292d3b; }
QPushButton#primary { background: #4c7dff; border-color: #4c7dff; color: white; font-weight: 600; padding: 8px 18px; }
QPushButton#primary:hover { background: #6490ff; }
QPushButton#primary:disabled { background: #2b3556; border-color: #2b3556; color: #7886b0; }
QPushButton#icon { padding: 4px 8px; min-width: 28px; }
QTableView, QListWidget, QTreeWidget {
  background: #181b23; alternate-background-color: #1c1f28; border: 1px solid #262a36; border-radius: 8px;
  gridline-color: transparent; selection-background-color: #34508f; selection-color: white; outline: 0; }
QTreeWidget::item { padding: 3px 2px; }
QTreeWidget::item:selected, QTreeWidget::item:selected:!active { background: #3d63c9; color: white; }
QTableView::item:selected, QTableView::item:selected:!active { background: #3d63c9; color: white; }
QListWidget::item { padding: 5px 8px; border-bottom: 1px solid #20242e; border-left: 4px solid transparent; }
QListWidget::item:hover { background: #242a3a; }
QListWidget::item:selected, QListWidget::item:selected:active, QListWidget::item:selected:!active {
  background: #3d63c9; color: #ffffff; border-left: 4px solid #ffd166; font-weight: 600; }
QHeaderView::section { background: #1b1e27; color: #8b93a7; border: none; border-bottom: 1px solid #262a36; padding: 6px 8px; }
QScrollBar:vertical { background: transparent; width: 12px; }
QScrollBar::handle:vertical { background: #353b50; border-radius: 5px; min-height: 30px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 12px; }
QScrollBar::handle:horizontal { background: #353b50; border-radius: 5px; min-width: 30px; margin: 2px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QProgressBar { background: #232735; border: none; border-radius: 6px; height: 14px; text-align: center; color: white; }
QProgressBar::chunk { background: #4c7dff; border-radius: 6px; }
QSlider::groove:horizontal { height: 4px; background: #2f3446; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4c7dff; border-radius: 2px; }
QSlider::handle:horizontal { background: #ffffff; width: 12px; margin: -5px 0; border-radius: 6px; }
QToolTip { background: #232735; color: #e6e8ee; border: 1px solid #353b50; padding: 4px; }
QMenu { background: #232735; border: 1px solid #353b50; }
QMenu::item { padding: 6px 22px; }
QMenu::item:selected { background: #34508f; }
QCheckBox::indicator { width: 16px; height: 16px; }
QRadioButton { background: transparent; spacing: 8px; }
QRadioButton::indicator { width: 12px; height: 12px; border: 2px solid #8b93a7; border-radius: 8px; background: #14161c; }
QRadioButton::indicator:checked { background: #4c7dff; border: 2px solid #ffffff; }
QStatusBar { background: #101218; color: #8b93a7; }
QSplitter::handle { background: #14161c; }
"""
