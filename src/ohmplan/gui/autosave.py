"""Safety copies of unsaved work, offered again after a crash.

Every running OhmPlan has a copy of its own, held by a lock file: a copy whose lock is free
belongs to a program that crashed. The user's own file is never touched. Saving, or closing the
program normally, removes the copy.
"""

import contextlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QTimer, Signal

from ohmplan.io.project_file import EXTENSION, ProjectError
from ohmplan.language import tr


@dataclass(frozen=True)
class SafetyCopy:
    file: Path
    original: Path | None  # the project's own file; None = never saved
    time: float  # when it was made (seconds, as in a file's date)

    @property
    def title(self) -> str:
        return self.original.stem if self.original else tr("Untitled")

    def delete(self):
        """A file that cannot be deleted now (Windows: another program reads it) stays, and is
        offered again at the next start: no reason to stop the user from closing OhmPlan."""
        for suffix in (EXTENSION, ".json", ".lock"):
            with contextlib.suppress(OSError):
                self.file.with_suffix(suffix).unlink(missing_ok=True)


class Autosave(QObject):
    failed = Signal(str)

    def __init__(self, project, folder: Path):
        super().__init__(project)
        self.project = project
        self.folder = Path(folder)
        self._file = self.folder / f"{uuid.uuid4().hex}{EXTENSION}"
        self._lock: QLockFile | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.save_copy)

    def set_minutes(self, minutes: int):
        """0 = off."""
        self._timer.stop()
        if minutes:
            self._timer.start(minutes * 60_000)

    def save_copy(self) -> bool:
        """Makes the safety copy now, if there is unsaved work."""
        if not self.project.is_modified():
            self.clear()
            return False
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if self._lock is None:
                lock = QLockFile(str(self._file.with_suffix(".lock")))
                lock.setStaleLockTime(0)  # only free when its program is gone, however old
                if not lock.tryLock(0):
                    raise OSError(tr("the folder cannot be written"))
                self._lock = lock
            path = self.project.path
            about = {"original": str(path.resolve()) if path else None}
            self._file.with_suffix(".json").write_text(json.dumps(about), encoding="utf-8")
            self.project.save_copy(self._file)
        except (OSError, ProjectError) as e:
            self.failed.emit(str(e))
            return False
        return True

    def clear(self):
        """The work is saved (or thrown away on purpose): no copy needed."""
        if self._lock is not None:
            SafetyCopy(self._file, None, 0).delete()
            self._lock.unlock()  # removes the lock file: Windows deletes no file that is in use
            self._lock = None

    def left_behind(self) -> list[SafetyCopy]:
        """Copies of programs that crashed, newest first."""
        found = []
        for file in self.folder.glob(f"*{EXTENSION}"):
            lock = QLockFile(str(file.with_suffix(".lock")))
            lock.setStaleLockTime(0)
            if file == self._file or not lock.tryLock(0):
                continue  # still in use
            lock.unlock()
            original = None
            try:
                about = json.loads(file.with_suffix(".json").read_text(encoding="utf-8"))
                original = Path(about["original"]) if about["original"] else None
            except (OSError, ValueError, KeyError, TypeError):
                pass  # its own file is not known: it opens as "Untitled"
            found.append(SafetyCopy(file, original, file.stat().st_mtime))
        return sorted(found, key=lambda c: c.time, reverse=True)
