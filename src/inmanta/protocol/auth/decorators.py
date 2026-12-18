"""
Copyright 2025 Inmanta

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

import inspect
from typing import TYPE_CHECKING, Callable

from inmanta import const

if TYPE_CHECKING:
    from inmanta.protocol.common import MethodProperties


def auth[F: Callable](
    auth_label: const.AuthorizationLabel, *, read_only: bool, environment_param: str | tuple[str, ...] | None = None
) -> Callable[[F], F]:
    """
    A decorator used to add authorization-related metadata to an API endpoint.
    This metadata can be used when writing an access policy. The @auth
    decorator always needs to be defined above the @method or @typedmethod
    decorator.

    :param auth_label: A label used to group together endpoints that act on
                       conceptually related data. This makes it easier to
                       write a short and well structured access policy.
    :param read_only: True iff the API endpoint performs a read-only operation.
    :param environment_param: The parameter in the API endpoint that indicates
                              the environment on which the endpoint is acting.
                              A tuple of parameters if the environment can be
                              provided using any of these parameters (e.g. a
                              header and a query parameter). Or None if it's an
                              environment-agnostic endpoint.
    """

    def wrapper(fnc: F) -> F:
        if not hasattr(fnc, "__method_properties__"):
            raise Exception(
                f"@method/@typedmethod decorator not found on method {fnc.__name__}."
                " Make sure the @auth decorator is always set above the @method/@typedmethod decorator."
            )
        for method_properties in fnc.__method_properties__:
            method_properties.authorization_metadata = AuthorizationMetadata(
                method_properties, auth_label, read_only=read_only, environment_param=environment_param
            )
        return fnc

    return wrapper


class AuthorizationMetadata:
    """
    A class that contains authorization-related metadata about an API endpoint.
    """

    def __init__(
        self,
        method_properties: "MethodProperties",
        auth_label: const.AuthorizationLabel,
        *,
        read_only: bool,
        environment_param: str | tuple[str, ...] | None,
    ) -> None:
        self.method_properties = method_properties
        self.auth_label = auth_label
        self.read_only = read_only
        self.environment_param = environment_param
        self._validate_environment_param()

    def _validate_environment_param(self) -> None:
        """
        Raise an exception if the environment_param doesn't refer to parameters of the API endpoint.
        """
        function = self.method_properties.function
        if self.environment_param == ():
            raise Exception(f"environment_param of the API endpoint {function.__name__} must not be an empty tuple")
        signature = inspect.signature(function)
        for param in self.get_environment_params():
            if param not in signature.parameters:
                raise Exception(f"environment_param {param} is not a parameter of the API endpoint {function.__name__}")

    def get_environment_params(self) -> tuple[str, ...]:
        """
        Return the names of the parameters of the API endpoint that indicate the environment on which
        the endpoint is acting, as mentioned in the method annotated with @method or @typedmethod.
        Returns an empty tuple for an environment-agnostic endpoint.
        """
        if self.environment_param is None:
            return ()
        if isinstance(self.environment_param, str):
            return (self.environment_param,)
        return self.environment_param
