"""Conjunto de datos activo, en memoria.

El disco gratuito de Render es efímero: al reiniciar se vuelve a leer DATA_DIR,
por eso los datos que deben sobrevivir van en el repositorio, no en una carga web.
"""

from .cases.detect import Case, find_cases
from .config import Settings
from .core.analytics import Analyzer
from .core.ingest import RawData, load_directory, load_files
from .core.quality import clean
from .domain.profile import choose_profile


class Store:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.analyzer: Analyzer | None = None
        self.error: str | None = None
        self.source = ""
        self._cases: list[Case] | None = None
        self.reports: dict[tuple[str, bool], list[dict]] = {}  # investigaciones ya hechas
        self.decisions: dict[str, dict] = {}

    def cases(self) -> list[Case]:
        if self._cases is None:
            self._cases = find_cases(self.analyzer)
        return self._cases

    def load_default(self) -> None:
        self._use(load_directory(self.settings.data_dir, self._limit()), "Datos incluidos")

    def load_upload(self, files: list[tuple[str, bytes]]) -> None:
        name = files[0][0] if len(files) == 1 else f"{len(files)} archivos"
        self._use(load_files(files, self._limit()), name)

    def _limit(self) -> int:
        return self.settings.max_unzipped_mb * 1024**2

    def _use(self, raw: RawData, source: str) -> None:
        profile = choose_profile(raw.frame)
        self.analyzer = Analyzer(clean(raw, profile))  # si falla, se conserva el anterior
        self.source, self.error = source, None
        self._cases, self.reports, self.decisions = None, {}, {}
