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

import datetime
import json
import uuid

from inmanta import const, util
from inmanta.execute.util import Unknown


def test_to_jsonable() -> None:
    """
    Test that to_jsonable keeps the encoding of json.dumps, which the attribute hash depends on
    """
    value = {
        "timestamp": datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.timezone.utc),
        "id": uuid.UUID("2d6f1d2e-5a3c-4c41-9d36-0d7e3c1f8a10"),
        "state": const.ResourceState.deployed,
        "unknown": Unknown(source=None),
    }

    assert json.dumps(value, default=util.to_jsonable) == (
        '{"timestamp": "2026-01-01T12:00:00.000000+00:00", "id": "2d6f1d2e-5a3c-4c41-9d36-0d7e3c1f8a10", "state": "deployed",'
        ' "unknown": "<<undefined>>"}'
    )
