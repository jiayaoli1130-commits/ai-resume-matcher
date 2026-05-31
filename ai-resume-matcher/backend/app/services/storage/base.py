from abc import ABC, abstractmethod


class Storage(ABC):
    @abstractmethod
    def save_file(
        self, file_bytes: bytes, filename: str, content_type: str
    ) -> str:
        """Persist bytes and return an opaque storage path."""

    @abstractmethod
    def read_file(self, stored_path: str) -> bytes:
        """Read bytes for a previously returned storage path."""

    @abstractmethod
    def delete_file(self, stored_path: str) -> None:
        """Delete bytes for a previously returned storage path."""
