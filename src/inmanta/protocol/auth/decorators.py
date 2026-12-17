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
from typing import TYPE_CHECKING, Callable, Mapping

from inmanta import const

if TYPE_CHECKING:
    from inmanta.protocol.common import MethodProperties


def validate_usage_auth_decorator(fnc: Callable[..., object], decorator_name: str, environment_param: str | None) -> None:
    """
    Validate whether an authorization decorator is correctly applied to the given API endpoint.

    :param fnc: The method that defines the API endpoint.
    :param decorator_name: The name of the authorization decorator, used in the error messages.
    :param environment_param: The environment_param passed to the authorization decorator.
    """
    if not hasattr(fnc, "__method_properties__"):
        raise Exception(
            f"@method/@typedmethod decorator not found on method {fnc.__name__}."
            f" Make sure the @{decorator_name} decorator is always set above the @method/@typedmethod decorator."
        )
    if environment_param is not None:
        signature = inspect.signature(fnc)
        if environment_param not in signature.parameters:
            raise Exception(f"environment_param {environment_param} is not a parameter of the API endpoint {fnc.__name__}")


def auth[F: Callable](
    auth_label: const.AuthorizationLabel, *, read_only: bool, environment_param: str | None = None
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
                              Or None if it's an environment-agnostic endpoint.
    """

    def wrapper(fnc: F) -> F:
        validate_usage_auth_decorator(fnc, "auth", environment_param)
        # Make mypy happy. Holds because validate_usage_auth_decorator() raises an exception otherwise.
        assert hasattr(fnc, "__method_properties__")
        for method_properties in fnc.__method_properties__:
            method_properties.authorization_metadata = AuthorizationMetadata(
                method_properties, auth_label, read_only=read_only, environment_param=environment_param
            )
        return fnc

    return wrapper


def internal_auth[F: Callable[..., object]](*, environment_param: str | None = None) -> Callable[[F], F]:
    """
    A decorator used to add authorization-related metadata to an API endpoint that is exclusively
    used by other software components (agent, compiler, etc.). These endpoints are not evaluated
    by the access policy, so they only need to define the environment they are acting on. The
    @internal_auth decorator always needs to be defined above the @method or @typedmethod decorator.

    :param environment_param: The parameter in the API endpoint that indicates
                              the environment on which the endpoint is acting.
                              Or None if it's an environment-agnostic endpoint.
    """

    def wrapper(fnc: F) -> F:
        validate_usage_auth_decorator(fnc, "internal_auth", environment_param)
        # Make mypy happy. Holds because validate_usage_auth_decorator() raises an exception otherwise.
        assert hasattr(fnc, "__method_properties__")
        for method_properties in fnc.__method_properties__:
            if method_properties.is_external_interface():
                raise Exception(
                    f"The @internal_auth decorator cannot be used on API endpoint {fnc.__name__}, because it's used by"
                    " end-users. Use the @auth decorator instead."
                )
            method_properties.authorization_metadata = BaseAuthorizationMetadata(
                method_properties, environment_param=environment_param
            )
        return fnc

    return wrapper


class BaseAuthorizationMetadata:
    """
    A class that contains the authorization-related metadata that every API endpoint served by the server defines.
    """

    def __init__(self, method_properties: "MethodProperties", *, environment_param: str | None) -> None:
        self.method_properties = method_properties
        self.environment_param = environment_param

    def get_environment_id(self, call_args: Mapping[str, object]) -> str | None:
        """
        Return the id of the environment on which the API call is acting or None if the API call
        is not acting on a specific environment.

        :param call_args: The arguments of the API call, where every argument set using a header
                          is named after that header.
        """
        if self.environment_param is None:
            return None
        environment_id = call_args.get(self.method_properties.get_argument_name_on_api(self.environment_param))
        return str(environment_id) if environment_id is not None else None


class AuthorizationMetadata(BaseAuthorizationMetadata):
    """
    A class that contains the authorization-related metadata about an API endpoint used by end-users.
    """

    def __init__(
        self,
        method_properties: "MethodProperties",
        auth_label: const.AuthorizationLabel,
        *,
        read_only: bool,
        environment_param: str | None,
    ) -> None:
        super().__init__(method_properties, environment_param=environment_param)
        self.auth_label = auth_label
        self.read_only = read_only
