from __future__ import annotations

from journatron.config import AppConfig
from journatron.db import Database
from journatron.ingestion import IngestionService, default_registry
from journatron.privacy import PrivacyService, Redactor
from journatron.services import AnalysisService, ArtifactService, CaseService, ChatService, ProviderService
from journatron.storage import ArtifactStorage


class JournatronApp:
    def __init__(self, config: AppConfig):
        self.config = config
        self.config.ensure_dirs()
        self.db = Database(config.database_path)
        self.db.init_schema()
        self.storage = ArtifactStorage(config.cases_dir)
        self.ingestion = IngestionService(self.db, default_registry())
        self.privacy = PrivacyService(self.db, Redactor(config.redaction_policy))
        self.providers = ProviderService(self.db, config)
        self.providers.ensure_defaults()
        self.cases = CaseService(self.db, self.storage)
        self.artifacts = ArtifactService(self.db, self.storage, self.ingestion)
        self.analysis = AnalysisService(self.db, config, self.privacy, self.providers)
        self.chat = ChatService(self.db, config, self.privacy, self.providers)
