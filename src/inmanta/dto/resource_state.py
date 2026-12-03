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

import dataclasses
import datetime
import enum
import typing
from dataclasses import dataclass
from enum import StrEnum
from typing import Self

from inmanta import const


class Compliance(StrEnum):
    """
    Status of a resource's operational status with respect to its latest desired state, to the best of our knowledge.
    COMPLIANT: The operational state complies to latest resource intent as far as we know.
    HAS_UPDATE: The resource intent has been updated since latest deploy attempt (if any),
        meaning we are not yet managing the new intent.
    NON_COMPLIANT: The resource intent has not been updated since latest deploy attempt (if any)
        but we have reason to believe operational state might not comply with latest resource intent,
        based on a deploy attempt / compliance check for that intent.
    UNDEFINED: The resource status is undefined, because it has an unknown attribute. i.e. undefined status <=> undefined
        intent.
    """

    COMPLIANT = enum.auto()
    HAS_UPDATE = enum.auto()
    NON_COMPLIANT = enum.auto()
    UNDEFINED = enum.auto()

    def is_dirty(self) -> bool:
        """
        Return True iff the status indicates the resource is not up-to-date and is ready to be deployed.
        """
        return self in [Compliance.HAS_UPDATE, Compliance.NON_COMPLIANT]


class HandlerResult(StrEnum):
    """
    The result that the handler reported when processing a given resource.
    This result may be for an older version than the latest desired state.
    See Compliance for a resource's operational status with respect to its latest desired state.

    NEW: Resource has never been processed by the handler before.
    SUCCESSFUL: Handler processed the resource successfully.
    FAILED: Handler failed when processing the resource.
    SKIPPED: Handler skipped processing this resource.
    """

    NEW = enum.auto()
    SUCCESSFUL = enum.auto()
    FAILED = enum.auto()
    SKIPPED = enum.auto()

    @classmethod
    def from_handler_resource_state(cls, handler_resource_state: const.HandlerResourceState) -> "HandlerResult":
        match handler_resource_state:
            case const.HandlerResourceState.deployed | const.HandlerResourceState.non_compliant:
                return HandlerResult.SUCCESSFUL
            case const.HandlerResourceState.skipped | const.HandlerResourceState.skipped_for_dependency:
                return HandlerResult.SKIPPED
            case const.HandlerResourceState.failed | const.HandlerResourceState.unavailable:
                return HandlerResult.FAILED
            case _ as resource_state:
                raise Exception(f"Unexpected handler_resource_state {resource_state.name}")


@typing.overload
def get_compliance_status(
    orphaned_after: None,
    is_undefined: bool,
    last_deployed_attribute_hash: str | None,
    current_intent_attribute_hash: str | None,
    last_handler_run_compliant: bool | None,
) -> Compliance: ...


@typing.overload
def get_compliance_status(
    orphaned_after: int,
    is_undefined: bool,
    last_deployed_attribute_hash: str | None,
    current_intent_attribute_hash: str | None,
    last_handler_run_compliant: bool | None,
) -> None: ...


@typing.overload
def get_compliance_status(
    orphaned_after: int | None,
    is_undefined: bool,
    last_deployed_attribute_hash: str | None,
    current_intent_attribute_hash: str | None,
    last_handler_run_compliant: bool | None,
) -> Compliance | None: ...


def get_compliance_status(
    orphaned_after: int | None,
    is_undefined: bool,
    last_deployed_attribute_hash: str | None,
    current_intent_attribute_hash: str | None,
    last_handler_run_compliant: bool | None,
) -> Compliance | None:
    if orphaned_after is not None:
        return None
    elif is_undefined:
        return Compliance.UNDEFINED
    elif last_deployed_attribute_hash is None or current_intent_attribute_hash != last_deployed_attribute_hash:
        return Compliance.HAS_UPDATE
    elif last_handler_run_compliant:
        return Compliance.COMPLIANT
    return Compliance.NON_COMPLIANT


class AgentStatus(StrEnum):
    """
    The status of the agent responsible of a given resource.

    STARTED: Agent has been started.
    STOPPING: Agent is stopping.
    STOPPED: Agent has been stopped (previously called PAUSED).
    """

    STARTED = enum.auto()
    STOPPING = enum.auto()
    STOPPED = enum.auto()


class Blocked(StrEnum):
    """
    BLOCKED: The resource will retain its blocked status within this model version. For example: A resource that has unknowns
         or depends on a resource with unknowns.
    NOT_BLOCKED: The resource is not blocked
    TEMPORARILY_BLOCKED: The resource is blocked but may recover within the same version.
        Concretely it is waiting for its dependencies to deploy successfully.
    """

    BLOCKED = enum.auto()
    NOT_BLOCKED = enum.auto()
    TEMPORARILY_BLOCKED = enum.auto()

    def db_value(self: "Blocked") -> "Blocked":
        """
        Convert this blocked status to one appropriate for writing to the database.

        This method exists to work around #8541 until a proper solution can be devised.
        """
        # TODO[#8541]: also persist TEMPORARILY_BLOCKED in database
        if self is Blocked.TEMPORARILY_BLOCKED:
            return Blocked.NOT_BLOCKED
        return self


@dataclass
class ResourceState:
    """
    State of a resource. Consists of multiple independent (mostly) state vectors that make up the final state.

    :param last_deployed: when was this resource last deployed
    :param last_handler_run_compliant: Was the last deploy for this resource compliant.
        None for resources that have yet to be deployed
    """

    compliance: Compliance
    last_handler_run: HandlerResult
    blocked: Blocked
    last_deployed: datetime.datetime | None
    last_handler_run_compliant: bool | None

    def is_dirty(self) -> bool:
        """
        Return True iff the status indicates the resource is not up-to-date and is ready to be deployed.
        """
        return self.compliance.is_dirty()

    def copy(self: Self) -> Self:
        """
        Returns a copy of this resource state object.
        """
        return dataclasses.replace(self)

    def to_handler_state(self) -> const.ResourceState:
        match self:
            case ResourceState(compliance=Compliance.UNDEFINED):
                return const.ResourceState.undefined
            case ResourceState(blocked=Blocked.BLOCKED):
                return const.ResourceState.skipped_for_undefined
            case ResourceState(compliance=Compliance.HAS_UPDATE):
                return const.ResourceState.available
            case ResourceState(last_handler_run=HandlerResult.SKIPPED):
                return const.ResourceState.skipped
            case ResourceState(last_handler_run=HandlerResult.FAILED):
                return const.ResourceState.failed
            case ResourceState(compliance=Compliance.NON_COMPLIANT):
                return const.ResourceState.non_compliant
            case ResourceState(last_handler_run=HandlerResult.SUCCESSFUL):
                return const.ResourceState.deployed
            case _:
                raise Exception(f"Unable to deduce handler state: {self}")
