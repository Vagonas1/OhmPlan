from pathlib import Path

from PySide6.QtCore import QDateTime, QEvent, QLocale, QPointF, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QCursor,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
)
from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QDialog,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QTabBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ohmplan.gui import clipboard
from ohmplan.gui.about import AboutDialog
from ohmplan.gui.autosave import Autosave, SafetyCopy
from ohmplan.gui.button_order import use_yes_first
from ohmplan.gui.commands import FillShapesCommand
from ohmplan.gui.hints import HintBar
from ohmplan.gui.icons import make_icon
from ohmplan.gui.items import fillable
from ohmplan.gui.mirror import mirror_items
from ohmplan.gui.options_dialog import OptionsDialog
from ohmplan.gui.parts_list import PartsDialog, parts_list, save_csv
from ohmplan.gui.printing import print_pages, save_pdf, save_picture, setup_printer
from ohmplan.gui.project import Project
from ohmplan.gui.side_panel import SHAPE_TOOLS, SidePanel
from ohmplan.gui.symbol_panel import SymbolPanel
from ohmplan.gui.title_block import TitleBlockDialog, date_locale
from ohmplan.gui.view import CircuitView
from ohmplan.io.options import Options, read_options, write_options
from ohmplan.io.project_file import EXTENSION, ProjectError
from ohmplan.io.symbol_library import (
    BUILTIN_DIR,
    SymbolError,
    SymbolLibrary,
    builtin_is_editable,
)
from ohmplan.language import tr

APP_NAME = "OhmPlan"
FILE_FILTER = tr("OhmPlan projects (*{extension})", extension=EXTENSION)


EXAMPLE_DIR = Path(__file__).parents[1] / "resources" / "examples"
EXAMPLES = (
    (tr("Distribution board (single-line)"), "unterverteilung.cep"),
    (tr("Contactor with self-holding"), "schuetzschaltung.cep"),
    (tr("Twilight switch (electronics)"), "daemmerungsschalter.cep"),
)


def default_library_dir() -> Path:
    """Folder with the user's symbol libraries (e.g. ~/.local/share/OhmPlan/libraries)."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / "libraries"


class _CloseButton(QToolButton):
    """The × on a page tab. Drawn in the text color (black in light mode, white in dark
    mode); on hover a red circle with a white × shows that it deletes something."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Delete this page"))
        self.setAttribute(Qt.WA_Hover, True)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        if self.underMouse():
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#d93025"))
            painter.drawEllipse(rect)
            ink = QColor("#ffffff")
        else:
            ink = self.palette().color(QPalette.WindowText)
        pen = QPen(ink, 2.4)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        c, d = rect.center(), 4.5
        painter.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
        painter.drawLine(QPointF(c.x() - d, c.y() + d), QPointF(c.x() + d, c.y() - d))
        painter.end()


class _TabBar(QTabBar):
    """Page tabs: bigger than Qt's default, and the current page has a bar under it
    (in the text color: black in light mode, white in dark mode)."""

    BAR = 4  # thickness of the bar under the current page, in pixels

    def __init__(self):
        super().__init__()
        font = self.font()
        font.setPointSizeF(font.pointSizeF() * 1.25)
        self.setFont(font)

    def tabSizeHint(self, index):
        hint = super().tabSizeHint(index)
        return QSize(max(hint.width() + 48, 150), hint.height() + 14)

    def minimumTabSizeHint(self, index):
        return self.tabSizeHint(index)

    def paintEvent(self, event):
        super().paintEvent(event)
        index = self.currentIndex()
        if index < 0:
            return
        rect = self.tabRect(index)
        bottom = min(rect.bottom(), self.height() - 1)  # the tab may reach past the bar's edge
        painter = QPainter(self)
        painter.fillRect(
            rect.left() + 2,
            bottom - self.BAR + 1,
            rect.width() - 4,
            self.BAR,
            self.palette().color(QPalette.WindowText),
        )
        painter.end()

    def minimumSizeHint(self):
        # Qt always keeps room for the scroll arrows, which leaves a gap after a single tab.
        # Never ask for more than the tabs need; with many tabs the arrows still appear.
        hint = super().minimumSizeHint()
        hint.setWidth(min(hint.width(), self.sizeHint().width()))
        return hint


class PageTabs(QWidget):
    """Tabs under the drawing, one per page, plus a button to add a page.
    Double-click a tab to rename it, drag tabs to reorder, right-click for more."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.bar = _TabBar()
        self.bar.setMovable(True)
        self.bar.setExpanding(False)
        self.bar.setDocumentMode(True)
        self.bar.setShape(QTabBar.RoundedSouth)
        self.bar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.bar.customContextMenuRequested.connect(self._context_menu)
        self.bar.tabBarDoubleClicked.connect(self._double_clicked)
        self.bar.currentChanged.connect(self._current_changed)
        self.bar.tabMoved.connect(self._moved)
        self.add_btn = QToolButton()
        self.add_btn.setText("+")
        self.add_btn.setToolTip(tr("Add a new page"))
        self.add_btn.setAutoRaise(True)
        font = self.add_btn.font()
        font.setPointSizeF(font.pointSizeF() * 1.8)
        font.setBold(True)
        self.add_btn.setFont(font)
        self.add_btn.setFixedSize(42, 40)
        self.add_btn.clicked.connect(lambda: window.add_page())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(2)
        layout.addStretch(1)  # on both sides: the tabs sit in the middle
        layout.addWidget(self.bar)
        layout.addWidget(self.add_btn)
        layout.addStretch(1)
        self._updating = False

    @property
    def project(self):
        return self.window_.project

    def refresh(self):
        """Tabs again from the project's pages."""
        if self._updating:
            return  # a tab is being dragged: the tabs already show the new order
        self._updating = True
        try:
            while self.bar.count():
                self.bar.removeTab(0)
            for page in self.project.pages:
                index = self.bar.addTab(page.name)
                if len(self.project.pages) > 1:  # the last page cannot be deleted
                    close = _CloseButton()
                    close.clicked.connect(lambda _=False, b=close: self._close_clicked(b))
                    self.bar.setTabButton(index, QTabBar.RightSide, close)
            self.bar.setCurrentIndex(self.project.current)
        finally:
            self._updating = False

    def show_current(self, index):
        self._updating = True
        try:
            self.bar.setCurrentIndex(index)
        finally:
            self._updating = False

    def _current_changed(self, index):
        if not self._updating and index >= 0:
            self.project.set_current(index)

    def _moved(self, old, new):
        if not self._updating:
            self._updating = True  # (the project then sends pages_changed)
            try:
                self.project.move_page(old, new)
            finally:
                self._updating = False

    def _close_clicked(self, button):
        """The × of a tab: find its tab now (tabs may have been dragged) and ask first."""
        for index in range(self.bar.count()):
            if self.bar.tabButton(index, QTabBar.RightSide) is button:
                self.window_.delete_page(index, always_ask=True)
                return

    def _double_clicked(self, index):
        if index >= 0:
            self.window_.rename_page_dialog(index)

    def _context_menu(self, pos):
        index = self.bar.tabAt(pos)
        if index < 0:
            return
        menu = QMenu(self)
        menu.addAction(tr("Rename…")).triggered.connect(
            lambda: self.window_.rename_page_dialog(index)
        )
        delete = menu.addAction(tr("Delete page"))
        delete.setEnabled(len(self.project.pages) > 1)
        delete.triggered.connect(lambda: self.window_.delete_page(index))
        menu.addSeparator()
        menu.addAction(tr("Add page")).triggered.connect(lambda: self.window_.add_page())
        menu.exec(self.bar.mapToGlobal(pos))


class MainWindow(QMainWindow):
    def __init__(self, library_dir=None, builtin_dir=None, builtin_editable=None):
        """`library_dir`: the user's libraries (default: the app data folder).
        `builtin_dir`: libraries that come with OhmPlan (default: in the program, but none when
        a `library_dir` is given, as in tests); `builtin_editable` (default: only when running
        from the project folder)."""
        super().__init__()
        use_yes_first()  # dialogs: Yes on the left, No on the right
        self.resize(1200, 800)
        self.ask_to_save = True  # False: never ask "Save changes?" (used by tests)

        data_dir = Path(library_dir or default_library_dir()).parent
        self._options_file = data_dir / "options.json"
        self.project = Project(self, read_options(self._options_file))
        self.autosave = Autosave(self.project, data_dir / "autosave")
        self.autosave.set_minutes(self.project.options.autosave_minutes)
        self.view = CircuitView(self.project.current_page.scene)
        self.page_tabs = PageTabs(self)
        # floats over the right edge of the drawing, so the drawing never moves when it opens
        self.side_panel = SidePanel(self.scene, self.view)
        self.side_panel.hide()
        self.view.viewport().installEventFilter(self)  # the panel follows its size
        self.style_controls = self.side_panel.style
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.page_tabs)
        self.setCentralWidget(central)
        self._tool_key = "select"
        self._panel_closed = False  # closed by clicking the tool's button again
        self._last_shape = "rect"  # the Shapes button picks this one

        if builtin_dir is None and library_dir is None:
            builtin_dir = BUILTIN_DIR
        if builtin_editable is None:
            builtin_editable = builtin_dir is not None and builtin_is_editable(Path(builtin_dir))
        self.library = SymbolLibrary(
            library_dir or default_library_dir(), builtin_dir, builtin_editable
        )
        self.symbol_panel = SymbolPanel(self.library, self.view)
        self.symbol_panel.message.connect(lambda text: self.statusBar().showMessage(text, 8000))
        self.symbol_dock = QDockWidget(tr("Symbols"), self)
        self.symbol_dock.setWidget(self.symbol_panel)
        self.symbol_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.symbol_dock)
        self.symbol_dock.hide()  # opens with the Symbols button (S)
        self.resizeDocks([self.symbol_dock], [300], Qt.Horizontal)

        # which keys work now; a short message ("Saved") takes its place for a moment
        self.hint_bar = HintBar(self.view)
        self.statusBar().addWidget(self.hint_bar, 1)
        self.statusBar().setSizeGripEnabled(False)

        self._build_menus()
        self._build_toolbar()
        self.view.tool_changed.connect(self._on_tool_changed)
        self.style_controls.changed.connect(self._update_side_panel)
        self.side_panel.symbol.changed.connect(self._update_side_panel)
        self.side_panel.explode_btn.clicked.connect(lambda: self.symbol_panel.explode_selected())
        self.style_controls.text_size_changed.connect(self.view.set_editor_text_size)
        self.style_controls.editing_text_size = self.view.editing_text_size
        self.view.text_editing.connect(self.style_controls.refresh)
        self.view.message.connect(lambda text: self.statusBar().showMessage(text, 6000))
        self.view.title_block_clicked.connect(self.title_block_dialog)
        self.project.pages_changed.connect(self.page_tabs.refresh)
        self.project.current_changed.connect(self._on_page_shown)
        self.project.modified_changed.connect(lambda _m: self._update_title())
        self.autosave.failed.connect(
            lambda text: self.statusBar().showMessage(
                tr("No safety copy could be made: {text}", text=text), 8000
            )
        )
        self.page_tabs.refresh()
        self._update_title()
        self._update_side_panel()
        self._shown_once = False

    # ------------------------------------------------------------ basics
    @property
    def scene(self):
        """The page shown now."""
        return self.project.current_page.scene

    def _on_tool_changed(self, key):
        for k, action in self._tool_actions.items():
            action.setChecked(k == key)  # the Symbol tool has no button: then none is checked
        self._shapes_action.setChecked(key in SHAPE_TOOLS)
        if key != self._tool_key:
            self._panel_closed = False  # another tool: its panel opens again
        self._tool_key = key
        if key in SHAPE_TOOLS:
            self._last_shape = key
        self._update_side_panel()

    def show_shapes(self):
        """The Shapes button: opens the shape list and takes the last used shape.
        Clicked again while a shape is in use: closes or reopens the panel."""
        if self._tool_key in SHAPE_TOOLS:
            self._shapes_action.setChecked(True)
            self.toggle_side_panel()
            return
        self.view.set_tool(self._last_shape)
        self._shapes_action.setChecked(True)

    def _tool_clicked(self, key):
        """A tool button: picks the tool; clicked again while it is in use, it closes the
        panel (or opens it again) and the tool stays."""
        if key == self._tool_key:
            self._tool_actions[key].setChecked(True)  # the button stays pressed
            self.toggle_side_panel()
            return
        self.view.set_tool(key)

    def toggle_side_panel(self):
        if self.side_panel.isVisible():
            self._panel_closed = True
        elif self._panel_closed:
            self._panel_closed = False
        self._update_side_panel()

    def _update_side_panel(self):
        """Shows the panel on the right with what fits the tool in use and the selection,
        and hides it when nothing fits."""
        show = self.side_panel.update_for(self._tool_key) and not self._panel_closed
        self.side_panel.setVisible(show)
        if show:
            self._place_side_panel()

    def _place_side_panel(self):
        """Along the right edge of the drawing, its full height (left of the scroll bar)."""
        panel = self.side_panel
        area = self.view.viewport().geometry()
        panel.setGeometry(
            area.right() + 1 - panel.width(), area.top(), panel.width(), area.height()
        )
        panel.raise_()

    def eventFilter(self, obj, event):
        if (
            obj is self.view.viewport()
            and event.type() == QEvent.Resize
            and self.side_panel.isVisible()
        ):
            self._place_side_panel()
        return super().eventFilter(obj, event)

    def _on_page_shown(self, index):
        self.view.set_page_scene(self.project.pages[index].scene)
        self.style_controls.set_scene(self.scene)
        self.side_panel.symbol.set_scene(self.scene)
        self._update_side_panel()
        self.page_tabs.show_current(index)

    def _update_title(self):
        self.setWindowTitle(f"{self.project.title}[*] — {APP_NAME}")
        self.setWindowModified(self.project.is_modified())

    def showEvent(self, event):
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            QTimer.singleShot(0, self.view.fit_page)

    # ------------------------------------------------------------ menus and toolbar
    def _action(self, menu, text, slot, shortcut=None):
        action = menu.addAction(text)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(lambda _=False: slot())
        return action

    def _build_menus(self):
        file = self.menuBar().addMenu(tr("&File"))
        self._action(file, tr("&New project"), self.new_project, QKeySequence.New)
        self._action(file, tr("&Open…"), self.open_dialog, QKeySequence.Open)
        file.addSeparator()
        save = self._action(file, tr("&Save"), self.save, QKeySequence.Save)
        self._action(file, tr("Save &as…"), self.save_as_dialog, QKeySequence.SaveAs)
        file.addSeparator()
        self._action(file, tr("Save as P&DF…"), self.pdf_dialog, "Ctrl+E")
        self._action(file, tr("Save page as p&icture…"), self.picture_dialog, "Ctrl+Shift+E")
        printing = self._action(file, tr("&Print…"), self.print_dialog, QKeySequence.Print)
        parts = self._action(file, tr("Parts &list…"), self.parts_dialog)
        # these three are also buttons on the left of the toolbar
        self._file_buttons = [save, printing, parts]
        for action, icon, tip in (
            (save, "save", tr("Save (Ctrl+S)")),
            (printing, "print", tr("Print (Ctrl+P)")),
            (parts, "parts", tr("Parts list: what is needed to build the drawing")),
        ):
            action.setIcon(make_icon(icon))
            action.setIconVisibleInMenu(False)
            action.setToolTip(tip)
        file.addSeparator()
        self._action(file, tr("&Quit"), self.close, QKeySequence.Quit)

        page = self.menuBar().addMenu(tr("&Page"))
        self._page_menu = page
        self._action(page, tr("&New page"), self.add_page, "Ctrl+T")
        self._action(
            page, tr("&Rename page…"), lambda: self.rename_page_dialog(self.project.current)
        )
        self._action(page, tr("&Delete page"), lambda: self.delete_page(self.project.current))
        page.addSeparator()
        self._action(page, tr("Ne&xt page"), lambda: self._step_page(1), "Ctrl+PgDown")
        self._action(page, tr("Pre&vious page"), lambda: self._step_page(-1), "Ctrl+PgUp")
        # A button of its own in the menu bar, right after Page: one click opens the editor
        self.title_block_action = self.menuBar().addAction(tr("&Title block"))
        self.title_block_action.setToolTip(tr("Company, project, drawn by, date, page numbers"))
        self.title_block_action.triggered.connect(lambda _=False: self.title_block_dialog())

        # Also a button of its own, not hidden inside a menu
        self._action(self.menuBar(), tr("&Options"), self.options_dialog, "Ctrl+,")

        help_menu = self.menuBar().addMenu(tr("&Help"))
        examples = help_menu.addMenu(tr("Open &example"))
        for name, file in EXAMPLES:
            self._action(examples, name, lambda f=file: self.open_example(f))
        help_menu.addSeparator()
        self._action(help_menu, tr("&About OhmPlan"), lambda: AboutDialog(self).exec())

    def _build_toolbar(self):
        bar = QToolBar("Tools")
        bar.setMovable(False)
        bar.setIconSize(QSize(34, 34))
        bar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        bar.setStyleSheet("QToolBar { padding: 5px; spacing: 4px; }")
        self.addToolBar(bar)

        symbols = self.symbol_dock.toggleViewAction()  # show/hide the Symbols panel
        symbols.setIcon(make_icon("symbols"))
        symbols.setToolTip(tr("Symbol libraries (S)"))
        symbols.setShortcut("S")

        group = QActionGroup(self)
        group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self._tool_actions = {}
        for key, tool in self.view.tools.items():
            if not tool.toolbar:
                continue
            action = QAction(make_icon(key), tool.name, self)
            action.setToolTip(f"{tool.name} ({tool.shortcut})" if tool.shortcut else tool.name)
            action.setCheckable(True)
            if tool.shortcut:
                action.setShortcut(tool.shortcut)
            action.setChecked(key == "select")
            action.triggered.connect(lambda _=False, k=key: self._tool_clicked(k))
            group.addAction(action)
            self._tool_actions[key] = action
            if key in SHAPE_TOOLS:
                self.addAction(action)  # its key works; its button is in the Shapes list
                continue
            if key == "text":  # the Symbol libraries button comes just before the Text one
                bar.addAction(symbols)
            bar.addAction(action)
            if key == "dot":  # the Shapes button comes after the pen and the dot
                self._shapes_action = QAction(make_icon("shapes"), tr("Shapes"), self)
                self._shapes_action.setToolTip(tr("Shapes: circle, rectangle, triangle, arrow…"))
                self._shapes_action.setCheckable(True)
                self._shapes_action.triggered.connect(lambda _=False: self.show_shapes())
                bar.addAction(self._shapes_action)
        for key in SHAPE_TOOLS:
            self.side_panel.add_shape(key, self._tool_actions[key])

        bar.addSeparator()

        undo = self.project.undo_group.createUndoAction(self, tr("Undo"))
        undo.setShortcut(QKeySequence.Undo)
        undo.setIcon(make_icon("undo"))
        redo = self.project.undo_group.createRedoAction(self, tr("Redo"))
        redo.setShortcut(QKeySequence.Redo)
        redo.setIcon(make_icon("redo"))
        for a in (undo, redo):
            bar.addAction(a)
            self.addAction(a)

        # stretchy space on both ends: the tools sit in the middle of the toolbar
        for at_start in (True, False):
            spacer = QWidget()
            spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            if at_start:
                bar.insertWidget(bar.actions()[0], spacer)
            else:
                bar.addWidget(spacer)
        # Save, print and parts list at the left end; as much room at the right end keeps the
        # tools in the middle
        first = bar.actions()[0]
        for action in self._file_buttons:
            bar.insertAction(first, action)
        room = QWidget()
        buttons = [bar.widgetForAction(a).sizeHint().width() for a in self._file_buttons]
        room.setFixedWidth(sum(buttons) + 4 * (len(buttons) - 1))
        bar.addWidget(room)
        self.toolbar = bar
        # Delete: the Del or Backspace key, no button
        delete = QAction(tr("Delete"), self)
        delete.setShortcuts([QKeySequence(Qt.Key_Delete), QKeySequence(Qt.Key_Backspace)])
        delete.triggered.connect(lambda: self.scene.delete_selected())
        self.addAction(delete)
        self._build_edit_menu(undo, redo, delete)

    def _build_edit_menu(self, undo, redo, delete):
        edit = QMenu(tr("&Edit"), self)
        self.menuBar().insertMenu(self._page_menu.menuAction(), edit)
        edit.addAction(undo)
        edit.addAction(redo)
        edit.addSeparator()
        self._action(edit, tr("Cu&t"), self.cut, QKeySequence.Cut)
        self._action(edit, tr("&Copy"), self.copy, QKeySequence.Copy)
        self._action(edit, tr("&Paste"), self.paste, QKeySequence.Paste)
        edit.addAction(delete)
        edit.addSeparator()
        self._action(edit, tr("Select &all"), self.select_all, QKeySequence.SelectAll)
        edit.addSeparator()
        self._action(edit, tr("&Fill shape"), self.fill_shapes, "F")
        self._action(edit, tr("&Remove fill"), lambda: self.fill_shapes(None), "Shift+F")
        edit.addSeparator()
        self._action(edit, tr("E&xplode into lines"), self.symbol_panel.explode_selected, "X")
        edit.addSeparator()
        self._action(edit, tr("&Mirror horizontally"), lambda: self.mirror(True), "M")
        self._action(edit, tr("Mirror &vertically"), lambda: self.mirror(False), "Shift+M")

    # ------------------------------------------------------------ options
    def options_dialog(self):
        dialog = OptionsDialog(self, self.project.options)
        if dialog.exec() == QDialog.Accepted:
            self.set_options(dialog.value())

    def set_options(self, options: Options):
        """Uses the options from now on and keeps them for the next start."""
        if options.language != self.project.options.language:
            self.statusBar().showMessage(
                tr("The new language is used after OhmPlan is started again."), 10000
            )
        self.project.set_options(options)
        self.autosave.set_minutes(options.autosave_minutes)
        if not options.crosshair:
            self.view.set_crosshair(None)
        self.view.resetCachedContent()  # the grid
        self.view.viewport().update()
        self.style_controls.refresh()
        self.hint_bar.refresh()
        try:
            write_options(self._options_file, options)
        except OSError as e:
            QMessageBox.warning(
                self, tr("Options not saved"), tr("They cannot be saved ({e}).", e=e)
            )

    # ------------------------------------------------------------ mirror (M)
    def mirror(self, horizontal: bool) -> bool:
        """M: left and right swap, Shift+M: top and bottom swap. While a symbol or a copy is
        being placed it is mirrored before it goes down; otherwise the selection is."""
        tool = self.view.tool
        if getattr(tool, "symbol", None) is not None or getattr(tool, "records", None):
            tool.flip(self.view, horizontal)
            return True
        if mirror_items(self.scene, self.scene.selectedItems(), horizontal):
            return True
        self.statusBar().showMessage(tr("Select what you want to mirror."), 6000)
        return False

    # ------------------------------------------------------------ fill (F)
    def shapes_to_fill(self) -> list:
        """The selected closed shapes; with none selected, the last one drawn on this page."""
        chosen = [i for i in self.scene.selectedItems() if fillable(i)]
        if chosen or self.scene.selectedItems():
            return chosen
        last = self.scene.last_shape
        if last is not None and last.scene() is self.scene and fillable(last):
            return [last]
        return []

    def fill_shapes(self, color="pen") -> int:
        """Fills the shapes (see shapes_to_fill) with the color shown in the toolbar;
        None removes the fill."""
        if color == "pen":
            color = self.style_controls.current().color  # the color the toolbar button shows
        shapes = [i for i in self.shapes_to_fill() if i.fill_color != color]
        if not shapes:
            if not self.shapes_to_fill():
                self.statusBar().showMessage(
                    tr("Select a closed shape (circle, oval or rectangle) to fill."), 6000
                )
            return 0
        text = tr("Fill shape") if color is not None else tr("Remove fill")
        self.scene.undo_stack.push(FillShapesCommand(shapes, color, text))
        return len(shapes)

    # ------------------------------------------------------------ clipboard
    def copy(self) -> int:
        count = clipboard.copy_selection(self.scene)
        if count:
            self.statusBar().showMessage(tr("Copied: {count}", count=count), 3000)
        return count

    def cut(self) -> int:
        self.view.finish_text(True)
        return clipboard.cut_selection(self.scene)

    def _mouse_on_drawing(self):
        """The mouse position on the drawing, or None if the mouse is not over it."""
        pos = self.view.viewport().mapFromGlobal(QCursor.pos())
        if not self.view.viewport().rect().contains(pos):
            return None
        return self.view.mapToScene(pos)

    def paste(self, at=None):
        """Ctrl+V: a see-through copy of what was copied follows the mouse; every click
        places a copy, right click or Esc stops. `at`: where the mouse is (default: the
        real mouse, if it is over the drawing)."""
        self.view.finish_text(True)
        records = clipboard.clipboard_records()
        if not records:
            return
        tool = self.view.tools["paste"]
        tool.start(records, at if at is not None else self._mouse_on_drawing())
        self.view.set_tool("paste")
        self.view.setFocus()

    def select_all(self):
        self.view.finish_text(True)
        if self.view.tool is not self.view.tools["select"]:
            self.view.set_tool("select")
        for item in clipboard.drawing_items(self.scene):
            item.setSelected(True)

    # ------------------------------------------------------------ pages
    def add_page(self, name=None):
        self.project.add_page(name, self.project.current + 1)
        self.view.fit_page()

    def title_block_dialog(self):
        """Edits the title block (company, project, drawn by, date) of every page."""
        dialog = TitleBlockDialog(self, self.project.title_block, self.project.title)
        if dialog.exec() == QDialog.Accepted:
            self.project.set_title_block(dialog.value())

    def rename_page_dialog(self, index):
        old = self.project.pages[index].name
        name, ok = QInputDialog.getText(
            self, tr("Rename page"), tr("Page name:"), QLineEdit.Normal, old
        )
        if not ok or not name.strip():
            return
        try:
            self.project.rename_page(index, name)
        except SymbolError as e:
            QMessageBox.warning(self, tr("Page not renamed"), str(e))

    def delete_page(self, index, confirm=True, always_ask=False):
        """Deletes a page. With `confirm` it asks first if something is drawn on it;
        with `always_ask` (the × on its tab) it asks even for an empty page."""
        if len(self.project.pages) <= 1:
            self.statusBar().showMessage(tr("A project needs at least one page."), 6000)
            return
        page = self.project.pages[index]
        if always_ask and not page.scene.items():
            answer = QMessageBox.question(
                self, tr("Delete page"), tr('Delete the page "{name}"?', name=page.name)
            )
            if answer != QMessageBox.Yes:
                return
        elif (confirm or always_ask) and page.scene.items():
            answer = QMessageBox.question(
                self,
                tr("Delete page"),
                tr(
                    'Delete the page "{name}" and everything drawn on it? This cannot be undone.',
                    name=page.name,
                ),
            )
            if answer != QMessageBox.Yes:
                return
        self.project.remove_page(index)

    def _step_page(self, delta):
        self.project.set_current((self.project.current + delta) % len(self.project.pages))

    # ------------------------------------------------------------ files
    def _finish_editing(self):
        """What is being typed, on the drawing or in the panel, belongs to it from now on."""
        self.view.finish_text(True)
        self.side_panel.symbol.finish()

    def maybe_save(self) -> bool:
        """Before the project is closed: True if it may go (saved, discarded or unchanged)."""
        self._finish_editing()
        if not self.ask_to_save or not self.project.is_modified():
            return True
        answer = QMessageBox.question(
            self,
            tr("Save changes?"),
            tr('The project "{title}" has unsaved changes. Save them?', title=self.project.title),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def new_project(self):
        if not self.maybe_save():
            return
        self.project.reset()
        self.autosave.clear()
        self.page_tabs.refresh()
        self._update_title()
        self.view.fit_page()

    def open_project(self, path) -> bool:
        try:
            self.project.load(path)
        except ProjectError as e:
            QMessageBox.warning(self, tr("Project not opened"), str(e))
            return False
        self.autosave.clear()
        self.page_tabs.refresh()
        self._update_title()
        self.view.fit_page()
        return True

    def open_example(self, file: str) -> bool:
        """Opens a drawing that comes with OhmPlan, as a new project: the example itself is
        never changed."""
        if not self.maybe_save():
            return False
        try:
            self.project.load_example(EXAMPLE_DIR / file)
        except ProjectError as e:
            QMessageBox.warning(self, tr("Project not opened"), str(e))
            return False
        self.autosave.clear()
        self.page_tabs.refresh()
        self._update_title()
        self.view.fit_page()
        return True

    def offer_recovery(self):
        """After a crash: asks what to do with each safety copy that was left behind."""
        for copy in self.autosave.left_behind():
            when = date_locale().toString(
                QDateTime.fromSecsSinceEpoch(int(copy.time)), QLocale.ShortFormat
            )
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Question)
            box.setWindowTitle(tr("Unsaved work found"))
            box.setText(
                tr(
                    'OhmPlan was not closed normally. Open the unsaved work on "{title}"?',
                    title=copy.title,
                )
            )
            box.setInformativeText(tr("The safety copy was made at {when}.", when=when))
            open_it = box.addButton(tr("Open it"), QMessageBox.AcceptRole)
            delete = box.addButton(tr("Delete it"), QMessageBox.DestructiveRole)
            later = box.addButton(tr("Ask me later"), QMessageBox.RejectRole)
            box.setDefaultButton(open_it)
            box.setEscapeButton(later)
            box.exec()
            if box.clickedButton() is delete:
                copy.delete()
            elif box.clickedButton() is open_it:
                self.recover(copy)
                return  # (another copy is offered at the next start)

    def recover(self, copy: SafetyCopy) -> bool:
        try:
            self.project.recover(copy.file, copy.original)
        except ProjectError as e:
            QMessageBox.warning(self, tr("Safety copy not opened"), str(e))
            return False
        self.page_tabs.refresh()
        self._update_title()
        self.view.fit_page()
        if self.autosave.save_copy():  # it is this program's work now
            copy.delete()
        return True

    def open_dialog(self):
        if not self.maybe_save():
            return
        start = str(self.project.path.parent) if self.project.path else ""
        path, _ = QFileDialog.getOpenFileName(self, tr("Open project"), start, FILE_FILTER)
        if path:
            self.open_project(path)

    def save_to(self, path) -> bool:
        self._finish_editing()
        path = Path(path)
        if path.suffix.lower() != EXTENSION:
            path = path.with_name(path.name + EXTENSION)
        try:
            self.project.save(path)
        except ProjectError as e:
            QMessageBox.warning(self, tr("Project not saved"), str(e))
            return False
        self.autosave.clear()
        self._update_title()
        self.statusBar().showMessage(tr("Saved: {path}", path=path), 6000)
        return True

    def save(self) -> bool:
        if self.project.path is None:
            return self.save_as_dialog()
        return self.save_to(self.project.path)

    def save_as_dialog(self) -> bool:
        start = (
            str(self.project.path)
            if self.project.path
            else tr("Untitled{extension}", extension=EXTENSION)
        )
        path, _ = QFileDialog.getSaveFileName(self, tr("Save project"), start, FILE_FILTER)
        return self.save_to(path) if path else False

    def closeEvent(self, event):
        if self.maybe_save():
            self.autosave.set_minutes(0)
            self.autosave.clear()
            event.accept()
        else:
            event.ignore()

    # ------------------------------------------------------------ PDF and pictures
    def _ask_for_file(self, title: str, name: str, kinds: str, suffixes) -> Path | None:
        """Where to save: next to the project, with a fitting ending."""
        folder = self.project.path.parent if self.project.path else Path()
        name = "".join("-" if c in '/\\:*?"<>|' else c for c in name)
        path, _ = QFileDialog.getSaveFileName(
            self, title, str(folder / f"{name}{suffixes[0]}"), kinds
        )
        if not path:
            return None
        path = Path(path)
        if path.suffix.lower() in suffixes:
            return path
        path = path.with_name(path.name + suffixes[0])  # (not asked about by the dialog)
        if path.exists():
            answer = QMessageBox.question(
                self, title, tr('"{name}" already exists. Replace it?', name=path.name)
            )
            if answer != QMessageBox.Yes:
                return None
        return path

    def _save_output(self, path, save) -> bool:
        try:
            save()
        except OSError as e:
            QMessageBox.warning(
                self,
                tr("Not saved"),
                tr("The file cannot be saved ({e}).", e=e),
            )
            return False
        self.statusBar().showMessage(tr("Saved: {path}", path=path), 6000)
        return True

    def pdf_dialog(self) -> bool:
        """All pages as one PDF file."""
        self._finish_editing()
        path = self._ask_for_file(
            tr("Save as PDF"), self.project.title, tr("PDF files (*.pdf)"), (".pdf",)
        )
        scenes = [p.scene for p in self.project.pages]
        return path is not None and self._save_output(
            path, lambda: save_pdf(path, scenes, self.project.title)
        )

    def picture_dialog(self) -> bool:
        """The page shown now as a picture."""
        self._finish_editing()
        page, name = self.project.current_page, self.project.title
        if len(self.project.pages) > 1:
            name = f"{name} - {page.name}"
        path = self._ask_for_file(
            tr("Save page as picture"),
            name,
            tr("Pictures (*.png *.jpg)"),
            (".png", ".jpg", ".jpeg"),
        )
        return path is not None and self._save_output(path, lambda: save_picture(path, page.scene))

    def parts_dialog(self):
        """What is needed to build the drawing, counted on all pages."""
        self._finish_editing()
        parts, left_out = parts_list([p.scene for p in self.project.pages])
        PartsDialog(self, parts, left_out, lambda: self.save_parts(parts)).exec()

    def save_parts(self, parts) -> bool:
        path = self._ask_for_file(
            tr("Save parts list"),
            tr("{title} - parts list", title=self.project.title),
            tr("Tables (*.csv)"),
            (".csv",),
        )
        return path is not None and self._save_output(path, lambda: save_csv(path, parts))

    # ------------------------------------------------------------ printing
    def pages_to_print(self, printer) -> list:
        """Pages chosen in the print dialog: all, the current one, or a range."""
        pages = self.project.pages
        mode = printer.printRange()
        if mode == QPrinter.CurrentPage:
            return [self.project.current_page]
        if mode == QPrinter.PageRange:
            first, last = max(1, printer.fromPage()), min(len(pages), printer.toPage())
            return pages[first - 1 : last]
        return list(pages)

    def print_dialog(self):
        self._finish_editing()
        printer = QPrinter(QPrinter.HighResolution)
        setup_printer(printer)
        printer.setDocName(self.project.title)
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle(tr("Print"))
        dialog.setOption(QAbstractPrintDialog.PrintCurrentPage, True)
        dialog.setOption(QAbstractPrintDialog.PrintPageRange, True)
        dialog.setMinMax(1, len(self.project.pages))
        if dialog.exec() != QPrintDialog.Accepted:
            return
        pages = self.pages_to_print(printer)
        if not pages:
            return
        if not print_pages(printer, [p.scene for p in pages]):
            QMessageBox.warning(self, tr("Not printed"), tr("Printing could not be started."))
            return
        self.statusBar().showMessage(tr("Printed pages: {count}.", count=len(pages)), 6000)
