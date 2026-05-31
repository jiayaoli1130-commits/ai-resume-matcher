from functools import lru_cache

from app.core.config import Settings, get_settings
from app.services.storage.base import Storage
from app.services.storage.local import LocalStorage


def create_storage(settings: Settings) -> Storage:
    return LocalStorage(settings.local_storage_dir)


@lru_cache
def get_storage() -> Storage:
    return create_storage(get_settings())
