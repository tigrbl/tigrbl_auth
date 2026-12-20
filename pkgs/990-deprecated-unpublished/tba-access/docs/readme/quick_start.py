from types import SimpleNamespace
from tba_access import AccessAuthority

storage = SimpleNamespace(platform="example")
access = AccessAuthority(storage=storage, profile="personal", platform="example")
print(access.profile)
