"""
Copyright 2026 Inmanta

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Contact: code@inmanta.com
"""

# The SQLAlchemy models moved to inmanta.db.models.

from typing import TYPE_CHECKING

from inmanta.warnings import deprecated_import_location

if TYPE_CHECKING:
    from inmanta.db.models import *  # noqa: F401, F403
else:
    __getattr__ = deprecated_import_location(
        __name__,
        {},
        moved_module="inmanta.db.models",
    )
