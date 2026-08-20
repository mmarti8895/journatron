from __future__ import annotations

from tempfile import TemporaryDirectory
from journatron.app import JournatronApp
from journatron.config import AppConfig


class TempApp:
    def __init__(self) -> None:
        self.tmp = TemporaryDirectory()
        self.app = JournatronApp(AppConfig.from_env({"JOURNATRON_DATA_DIR": self.tmp.name}))

    def __enter__(self) -> JournatronApp:
        return self.app

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.tmp.cleanup()

JOURNAL_TEXT = (
    "Aug 19 12:00:01 host-a sshd[101]: Accepted publickey for user=alice from 10.0.0.5\n"
    "Aug 19 12:00:05 host-a app[202]: Failed to connect to https://db.internal\n"
    " Traceback line one\n"
    "Aug 19 12:00:07 host-a app[202]: Failed to connect to https://db.internal\n"
)


JOURNAL_JSON = (
    '{"__REALTIME_TIMESTAMP":"1724078401000000","PRIORITY":"3","_SYSTEMD_UNIT":"app.service",'
    '"_COMM":"app","_PID":"202","_HOSTNAME":"host-a","MESSAGE":"Database connection failed"}\n'
    '{"MESSAGE":"Partial record"}\n'
)
