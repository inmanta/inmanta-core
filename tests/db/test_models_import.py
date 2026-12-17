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

import subprocess
import sys


def test_sqlalchemy_models_do_not_load_the_asyncpg_data_layer() -> None:
    """
    The SQLAlchemy models must stay importable without inmanta.data, the asyncpg based database access layer.

    Run in a subprocess, because the pytest process has already imported inmanta.data.
    """
    result = subprocess.run(
        [sys.executable, "-c", "import sys; import inmanta.db.models; print('inmanta.data' in sys.modules)"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "False", "importing inmanta.db.models loads inmanta.data"
