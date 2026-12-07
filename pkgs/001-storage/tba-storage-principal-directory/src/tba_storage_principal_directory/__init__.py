"""Standalone TBA storage component."""

from importlib.resources import as_file, files

from tigrbl_migrations import StorageManifest

from .tables import TABLE_MODELS, PrincipalDirectoryRecord, DirectoryMembershipRecord, DirectoryClientBinding


def load_manifest() -> StorageManifest:
    with as_file(files(__package__).joinpath("component.toml")) as source:
        return StorageManifest.from_toml(source)


MANIFEST = load_manifest()
