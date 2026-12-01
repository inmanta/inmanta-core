"""
Copyright 2019 Inmanta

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
import uuid
from typing import Optional

from inmanta.dto.diff import ResourceDiff
from inmanta.types import BaseModel as BaseModel


class DryRunIdentity(BaseModel):
    """
    :param id: The id of the dryrun.
    :param model: The version of the configuration model the dryrun runs on.
    """

    id: uuid.UUID
    model: int


class DryRun(DryRunIdentity):
    """
    :param environment: The environment the dryrun belongs to.
    :param date: The date the dryrun was requested.
    :param total: The number of resources in the dryrun.
    :param todo: The number of resources left to do.
    :param resource_filter: The resource filter the dryrun was triggered with, as sent to `POST /api/v2/dryrun_filtered`.
        None when the dryrun was triggered without a filter.
    :param context: The context the caller attached to the dryrun, as sent to `POST /api/v2/dryrun_filtered`.
        None when the dryrun was triggered without one.
    """

    environment: uuid.UUID
    date: Optional[datetime.datetime] = None
    total: int = 0
    todo: int = 0
    resource_filter: Optional[dict[str, object]] = None
    context: Optional[dict[str, object]] = None


class DryRunReport(BaseModel):
    summary: DryRun
    diff: list[ResourceDiff]
