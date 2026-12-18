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

import abc
import inspect
import json
import logging
import re
import typing
from collections.abc import Mapping, Sequence, Set
from typing import Any, Dict, List, Optional, Tuple, Type, cast, get_type_hints  # noqa: F401
from urllib import parse

import pydantic
import typing_inspect
from tornado import escape

from inmanta import const, tracing, util
from inmanta.protocol import common, exceptions
from inmanta.protocol.auth import auth, providers
from inmanta.protocol.common import ReturnValue
from inmanta.server import config as server_config
from inmanta.stable_api import stable_api
from inmanta.types import Apireturn, BaseModel, JsonType

LOGGER: logging.Logger = logging.getLogger(__name__)

# The deprecation notices this process already logged as a warning, each with the actor that made the call
_reported_deprecations: set[tuple[str, str]] = set()

"""

RestServer  => manages tornado/handlers, marshalling, dispatching, and endpoints

ServerSlice => contributes handlers and methods

ServerSlice.server [1] -- RestServer.endpoints [1:]

"""


def strip_optional_and_annotated(arg_type: Type[object]) -> Type[object]:
    """
    Return the given type with its typing.Optional and typing.Annotated wrappers removed.
    If the given type is a true optional union, i.e. an optional union of more than one
    not-none type, then that type is returned as is without the optional part being removed.
    """
    while True:
        if typing.get_origin(arg_type) is typing.Annotated:
            # typing_inspect.get_args() returns the annotated type, without the metadata, for an annotated type.
            arg_type = typing_inspect.get_args(arg_type, evaluate=True)[0]
        elif typing_inspect.is_optional_type(arg_type):
            # An optional type is a union that has NoneType as one of its members. Drop NoneType from that union.
            # What remains is the wrapped type, unless the union holds more than one other type. In that case the
            # type is a true union and not just a wrapped type, so it's returned as is.
            non_none_arg_types = [arg for arg in typing_inspect.get_args(arg_type) if arg is not type(None)]
            if len(non_none_arg_types) != 1:
                return arg_type
            arg_type = non_none_arg_types[0]
        else:
            return arg_type


def is_dict_or_optional_dict(arg_type: type[object]) -> bool:
    """
    Return True iff the given type is a dictionary or an optional dictionary.
    """
    if typing_inspect.is_optional_type(arg_type):
        arg_type = typing_inspect.get_args(arg_type, evaluate=True)[0]
    # Strip the type parameters to obtain the class the type is based on. This takes more than one step for
    # typing.Annotated, because the origin of an annotated type is the subscripted type that it annotates.
    while (unsubscripted_arg_type := typing_inspect.get_origin(arg_type)) is not None:
        arg_type = unsubscripted_arg_type
    if typing_inspect.is_new_type(arg_type):
        arg_type = type(arg_type)
    return inspect.isclass(arg_type) and issubclass(arg_type, Mapping)


class CallArguments:
    """
    This class represents the call arguments for a method call.
    """

    def __init__(
        self,
        config: common.UrlMethod,
        message: dict[str, Optional[object]],
        request_headers: Mapping[str, str],
        remote_ip: Optional[str] = None,
        query_string_arguments: Set[str] = frozenset(),
    ) -> None:
        """
        :param config: The method configuration that contains the metadata and functions to call
        :param message: The message received by the RPC call
        :param request_headers: The headers received by the RPC call
        :param remote_ip: The peer IP of the connection, or None when it could not be determined
        :param handler: The handler for the call
        :param query_string_arguments: The names of the keys in the given message that were obtained by parsing the
                                       query string of the request.
        """
        self._config = config
        self._properties = self._config.properties
        self._message = message
        self._request_headers = request_headers
        self._query_string_arguments = query_string_arguments
        self._remote_ip = remote_ip
        self._argspec: inspect.FullArgSpec = inspect.getfullargspec(self._properties.function)

        self._call_args: JsonType = {}
        self._policy_engine_call_args: JsonType = {}
        self._headers: dict[str, str] = {}
        self._metadata: dict[str, object] = {}
        self._auth_token: Optional[auth.claim_type] = None
        self._auth_username: Optional[str] = None

        self._processed: bool = False

    @property
    def method_properties(self) -> common.MethodProperties:
        return self._properties

    @property
    def config(self) -> common.UrlMethod:
        return self._config

    @property
    def auth_token(self) -> auth.claim_type | None:
        return self._auth_token

    @property
    def call_args(self) -> dict[str, object]:
        """
        The arguments formatted according to the signature of the @handle method of the API endpoint.
        """
        if not self._processed:
            raise Exception("Process call first before accessing property")

        return self._call_args

    @property
    def policy_engine_call_args(self) -> dict[str, object]:
        """
        The call arguments formatted according to what the policy engine needs as input,
        i.e. the name of every parameter is the name of the parameter or header on the API.
        """
        if not self._processed:
            raise Exception("Process call first before accessing property")

        return self._policy_engine_call_args

    @property
    def auth_username(self) -> Optional[str]:
        if not self._processed:
            raise Exception("Process call first before accessing property")

        return self._auth_username

    @property
    def headers(self) -> dict[str, str]:
        if not self._processed:
            raise Exception("Process call first before accessing property")

        return self._headers

    @property
    def metadata(self) -> dict[str, object]:
        if not self._processed:
            raise Exception("Process call first before accessing property")

        return self._metadata

    def _is_header_param(self, arg: str) -> bool:
        """
        Return True if the given call argument can be provided using a header parameter.
        """
        if arg not in self._properties.arg_options:
            return False

        opts = self._properties.arg_options[arg]
        return opts.header is not None

    def _is_header_param_provided(self, arg: str) -> bool:
        """
        Return True iff a value for the given call argument was provided using a header parameter.

        :raise Exception: The given call argument is not a header parameter.
        """
        value = self._get_header_value_for(arg)
        return value is not None

    def _get_header_value_for(self, arg: str) -> Optional[str]:
        """
        Return the header value that belongs to the given call argument or None when the header was not set.

        :raise Exception: The given call argument is not a header parameter.
        """
        if not self._is_header_param(arg):
            raise Exception(f"Parameter {arg} is not a header parameter")
        opts = self._properties.arg_options[arg]
        return self._request_headers.get(opts.header)

    def _map_headers(self, arg: str) -> Optional[object]:
        if not self._is_header_param(arg):
            return None

        opts = self._properties.arg_options[arg]
        assert opts.header is not None

        value = self._request_headers.get(opts.header)
        if opts.reply_header and value is not None:
            self._headers[opts.header] = value

        return value

    def get_default_value(self, arg_name: str, arg_position: int, default_start: int) -> Optional[object]:
        """
        Get a default value for an argument
        """
        if self._argspec.defaults and default_start >= 0 and 0 <= (arg_position - default_start) < len(self._argspec.defaults):
            return self._argspec.defaults[arg_position - default_start]
        else:
            raise exceptions.BadRequest("Field '%s' is required." % arg_name)

    async def _run_getters(self, arg: str, value: Optional[object]) -> Optional[object]:
        """
        Run any available getters on value
        """
        if arg not in self._properties.arg_options or self._properties.arg_options[arg].getter is None:
            return value

        try:
            value = await self._properties.arg_options[arg].getter(value, self._metadata)
            return value
        except Exception as e:
            LOGGER.exception("Failed to use getter for arg %s", arg)
            raise e

    def _get_dict_arg_from_query_string(self, dict_name: str) -> dict[str, Optional[object]]:
        """
        Return the query string parameters that encode the elements of the given dictionary-based call argument.
        Such a dictionary is encoded as one query parameter per key, named `<dict_name>.<key>`.

        :param dict_name: The name of the dictionary-based call argument.
        """
        prefix = f"{dict_name}."
        return {
            param_name: param_value
            for param_name, param_value in self._message.items()
            if param_name in self._query_string_arguments and param_name.startswith(prefix) and len(param_name) > len(prefix)
        }

    @staticmethod
    def _ensure_list_if_list_type(arg_type: Type[object], arg_value: object) -> object:
        """
        Return the given argument value as a list when the argument is of a list type, but the value is not a list.

        A list with a single element results in a single occurrence of the query parameter, which cannot be
        distinguished from a scalar value when the query string is parsed. Map such a value explicitly to a list.
        """
        if arg_value is None:
            # Prevent that a None arg_value evaluated to [None] for arg_type Optional[Sequence[str]]
            return arg_value

        arg_type = strip_optional_and_annotated(arg_type)

        unsubscripted_arg_type = typing_inspect.get_origin(arg_type)
        is_generic_list = (
            typing_inspect.is_generic_type(arg_type)
            and inspect.isclass(unsubscripted_arg_type)
            and issubclass(unsubscripted_arg_type, Sequence)
        )
        is_single_type_list = len(typing_inspect.get_args(arg_type, evaluate=True)) == 1
        arg_value_is_not_list = not isinstance(arg_value, Sequence) or isinstance(arg_value, str)

        if is_generic_list and is_single_type_list and arg_value_is_not_list:
            return [arg_value]
        return arg_value

    def _validate_argument_consistency(self, args):
        """
        Validates the consistency of arguments, ensuring they are not passed both as a header and a non-header value.
        """
        for arg in args:
            if arg in self._message and self._is_header_param(arg) and self._is_header_param_provided(arg):
                message_value = self._message[arg]
                header_value = self._get_header_value_for(arg)
                if message_value != header_value:
                    raise exceptions.BadRequest(
                        f"Value for argument {arg} was provided via a header and a non-header argument, but both values"
                        f" don't match (header={header_value}; non-header={message_value})"
                    )

    def get_call_context(self) -> Optional[str]:
        """Returns the name of the first handler argument that is of type CallContext"""
        for arg, hint in self._config.handler.__annotations__.items():
            if isinstance(hint, type) and issubclass(hint, common.CallContext):
                return arg
        return None

    async def process(self) -> None:
        """
        Process the request
        """
        args: list[str] = list(self._argspec.args)

        if "self" in args:
            args.remove("self")

        all_fields = set(self._message.keys())  # Track all processed fields to warn user
        defaults_start: int = -1
        if self._argspec.defaults is not None:
            defaults_start = len(args) - len(self._argspec.defaults)

        self._validate_argument_consistency(args)

        call_args = {}

        for i, arg in enumerate(args):
            arg_type: Optional[type[object]] = self._argspec.annotations.get(arg)
            if arg in self._message:
                # Argument is parameter in body of path of HTTP request
                value = self._message[arg]

                if arg_type and arg in self._query_string_arguments:
                    value = self._ensure_list_if_list_type(arg_type, value)

                all_fields.remove(arg)

            elif (
                arg_type
                and is_dict_or_optional_dict(arg_type)
                and (dict_with_prefixed_names := self._get_dict_arg_from_query_string(arg))
            ):
                # Argument is a dictionary-based expression in the query string of the request
                value = await self._get_dict_value_from_message(arg, dict_with_prefixed_names)

                for key in dict_with_prefixed_names.keys():
                    all_fields.remove(key)
            elif self._is_header_param(arg):
                value = self._map_headers(arg)
                if value is None:
                    value = self.get_default_value(arg, i, defaults_start)
            else:
                value = self.get_default_value(arg, i, defaults_start)

            call_args[arg] = value

        # validate types
        call_args = self._properties.validate_arguments(call_args)

        # discard session handling data
        if self._properties.agent_server and "sid" in all_fields:
            all_fields.remove("sid")

        if self._properties.varkw:
            # add all other arguments to the call args as well
            for field in all_fields:
                call_args[field] = self._message[field]

        if len(all_fields) > 0 and self._argspec.varkw is None:
            raise exceptions.BadRequest(
                "request contains fields %s that are not declared in method and no kwargs argument is provided." % all_fields
            )

        # Populate self._policy_engine_call_args. Only the top-level keys are renamed below, so a shallow copy suffices.
        self._policy_engine_call_args = dict(call_args)
        for arg_name, arg_opt in self._properties.arg_options.items():
            if arg_opt.header and arg_name in self._policy_engine_call_args:
                # Make sure we use the name of the header if the parameter was set using a header.
                # The data in the access policy needs to be structured like on the API, because
                # that is the structure that end-users know.
                self._policy_engine_call_args[arg_opt.header] = self._policy_engine_call_args[arg_name]
                del self._policy_engine_call_args[arg_name]

        for arg, value in call_args.items():
            # run getters
            value = await self._run_getters(arg, value)

            self._call_args[arg] = value

        # rename arguments if the handler requests this
        if hasattr(self._config.handler, "__protocol_mapping__"):
            for k, v in self._config.handler.__protocol_mapping__.items():
                if v in self._call_args:
                    self._call_args[k] = self._call_args[v]
                    del self._call_args[v]

        # verify if we need to inject a CallContext
        if call_context_var := self.get_call_context():
            self._call_args[call_context_var] = common.CallContext(
                request_headers=self._request_headers,
                auth_token=self._auth_token,
                auth_username=self._auth_username,
                remote_ip=self._remote_ip,
            )

        self._processed = True

    async def _get_dict_value_from_message(self, arg: str, dict_with_prefixed_names: dict[str, object]) -> dict[str, object]:
        dict_prefix = f"{arg}."
        value = {k[len(dict_prefix) :]: v for k, v in dict_with_prefixed_names.items()}
        # Check if the values should be converted to lists
        dict_type = strip_optional_and_annotated(self._argspec.annotations[arg])
        dict_args = typing_inspect.get_args(dict_type, evaluate=True)
        dict_value_arg_type = (
            typing_inspect.get_origin(dict_args[1]) if typing_inspect.get_origin(dict_args[1]) else dict_args[1]
        )
        if issubclass(dict_value_arg_type, Sequence) and not issubclass(dict_value_arg_type, str):
            value = {key: [val] if not isinstance(val, Sequence) or isinstance(val, str) else val for key, val in value.items()}
        return value

    def _validate_union_return(self, arg_type: type[object], value: object) -> None:
        """Validate a return with a union type
        :see: protocol.common.MethodProperties._validate_function_types
        """
        matching_type = None
        for t in typing_inspect.get_args(arg_type, evaluate=True):
            instanceof_type = t
            if typing_inspect.is_generic_type(t):
                instanceof_type = typing_inspect.get_origin(t)

            if isinstance(value, instanceof_type):
                if matching_type is not None:
                    raise exceptions.ServerError(
                        f"Return type is defined as a union {arg_type} for which multiple "
                        f"types match the provided value {value}"
                    )
                matching_type = t

        if matching_type is None:
            raise exceptions.BadRequest(
                f"Invalid return value, no matching type found in union {arg_type} for value type {type(value)}"
            )

        if typing_inspect.is_generic_type(matching_type):
            self._validate_generic_return(arg_type, matching_type)

    def _validate_generic_return(self, arg_type: type[object], value: object) -> None:
        """Validate List or Dict types.

        :note: we return any here because the calling function also returns any.
        """
        if issubclass(typing_inspect.get_origin(arg_type), list):
            if not isinstance(value, list):
                raise exceptions.ServerError(
                    f"Invalid return value, type needs to be a list. Argument type should be {arg_type}"
                )

            el_type = typing_inspect.get_args(arg_type, evaluate=True)[0]
            if el_type is Any:
                return
            for el in value:
                if typing_inspect.is_union_type(el_type):
                    self._validate_union_return(el_type, el)
                elif not isinstance(el, el_type):
                    raise exceptions.ServerError(f"Element {el} of returned list is not of type {el_type}.")

        elif issubclass(typing_inspect.get_origin(arg_type), dict):
            if not isinstance(value, dict):
                raise exceptions.ServerError(
                    f"Invalid return value, type needs to be a dict. Argument type should be {arg_type}"
                )

            el_type = typing_inspect.get_args(arg_type, evaluate=True)[1]
            if el_type is Any:
                return
            for k, v in value.items():
                if not isinstance(k, str):
                    raise exceptions.ServerError("Keys of return dict need to be strings.")

                if typing_inspect.is_union_type(el_type):
                    self._validate_union_return(el_type, v)
                if typing_inspect.is_generic_type(el_type):
                    self._validate_generic_return(el_type, v)
                elif not isinstance(v, el_type):
                    raise exceptions.ServerError(f"Element {v} of returned list is not of type {el_type}.")

        else:
            # This should not happen because of MethodProperties validation
            raise exceptions.BadRequest(
                f"Failed to validate generic type {arg_type} of return value, only List and Dict are supported"
            )

    async def process_return(self, result: Apireturn) -> common.Response:
        """A handler can return ApiReturn, so lets handle all possible return types and convert it to a Response

        Apireturn = Union[int, Tuple[int, Optional[JsonType]], "ReturnValue", "BaseModel"]
        """
        if "return" in self._argspec.annotations:  # new style with return type
            return_type = self._argspec.annotations["return"]

            if return_type is None:
                if result is not None:
                    raise exceptions.ServerError(
                        f"Method {self._config.method_name} returned a result but is defined as -> None"
                    )

                return common.Response.create(ReturnValue(status_code=200, response=None), envelope=False)

            # There is no obvious method to check if the return_type is a specific version of the generic ReturnValue
            # The way this is implemented in typing is different for python 3.6 and 3.7. In this code we "trust" that the
            # signature of the handler and the method definition matches and the returned value matches this return value
            # Both isubclass and isinstance fail on this type
            # This check needs to be first because isinstance fails on generic types.
            # TODO: also validate the value inside a ReturnValue
            if return_type is Any:
                return common.Response.create(
                    ReturnValue(response=result), self._config.properties.envelope, self._config.properties.envelope_key
                )

            elif typing_inspect.is_union_type(return_type):
                self._validate_union_return(return_type, result)
                return common.Response.create(
                    ReturnValue(response=result), self._config.properties.envelope, self._config.properties.envelope_key
                )

            if typing_inspect.is_generic_type(return_type):
                if isinstance(result, ReturnValue):
                    return common.Response.create(
                        result, self._config.properties.envelope, self._config.properties.envelope_key
                    )
                else:
                    self._validate_generic_return(return_type, result)
                    return common.Response.create(
                        ReturnValue(response=result), self._config.properties.envelope, self._config.properties.envelope_key
                    )

            elif isinstance(result, BaseModel):
                return common.Response.create(
                    ReturnValue(response=result), self._config.properties.envelope, self._config.properties.envelope_key
                )

            elif isinstance(result, common.VALID_SIMPLE_ARG_TYPES):
                return common.Response.create(
                    ReturnValue(response=result), self._config.properties.envelope, self._config.properties.envelope_key
                )

            else:
                raise exceptions.ServerError(
                    f"Method {self._config.method_name} returned an invalid result {result} "
                    "instead of a BaseModel or ReturnValue"
                )

        else:  # "old" style method definition
            if isinstance(result, tuple):
                if len(result) == 2:
                    code, body = result
                else:
                    raise exceptions.ServerError("Handlers for method call can only return a status code and a reply")

            elif isinstance(result, int):
                code = result
                body = None

            else:
                raise exceptions.ServerError(
                    f"Method {self._config.method_name} returned an invalid result {result} instead of a status code or tuple"
                )

            if body is not None:
                if self._config.properties.reply:
                    return common.Response.create(
                        ReturnValue(status_code=code, response=body),
                        self._config.properties.envelope,
                        self._config.properties.envelope_key,
                    )
                else:
                    LOGGER.warning("Method %s returned a result although it has no reply!")

            return common.Response.create(ReturnValue(status_code=code, response=None), envelope=False)

    def parse_and_validate_auth_token(self) -> None:
        """
        Get the auth token provided by the caller and decode it.
        """
        token: str | None = None

        # Try to get token from parameters if token_param set in method properties.
        token_param = self._properties.token_param
        if token_param is not None and self._message.get(token_param):
            token = self._message[token_param]

        # Try to get token from header
        if token is None:
            token = self.get_auth_token_from_header(self._request_headers)

        if token is None:
            return None

        self._auth_token, cfg = auth.decode_token(token)

        if cfg.jwt_username_claim in self._auth_token:
            self._auth_username = str(self._auth_token[cfg.jwt_username_claim])

    @stable_api
    @classmethod
    def get_auth_token_from_header(cls, request_headers: Mapping[str, str]) -> str | None:
        header_value: Optional[str] = None

        if additional_header := server_config.server_additional_auth_header.get():
            if additional_header in request_headers:
                header_value = request_headers[additional_header]

        if header_value is None and "Authorization" in request_headers:
            # In Authorization it is parsed as a bearer token
            parts = request_headers["Authorization"].split(" ")

            if len(parts) != 2 or parts[0].lower() != "bearer":
                logging.getLogger(__name__).warning(
                    "Invalid JWT token header Authorization. A bearer token is expected, instead (%s was provided)",
                    header_value,
                )
                return None

            header_value = parts[1]

        return header_value

    def describe_actor(self) -> str:
        """
        Short description of the authenticated actor for the access log.

        Interactive sessions carry a username (the sub claim) and are logged as user=<name>.
        API and service tokens have no sub; they are logged from their claims as
        token=<client-types> created_by=<creator> env=<env> so that actions performed with a
        token are attributable instead of appearing as user=<>.
        """
        if self._auth_username:
            return f"user={self._auth_username}"
        if self._auth_token is None:
            return "user=<>"
        # ct is decoded into a list of client types (see decode_token); render it comma-joined.
        client_types = self._auth_token.get(const.INMANTA_URN + "ct")
        if isinstance(client_types, str):
            rendered_client_types = client_types
        elif isinstance(client_types, Sequence) and client_types:
            rendered_client_types = ",".join(str(ct) for ct in client_types)
        else:
            rendered_client_types = "<>"
        parts: list[str] = [f"token={rendered_client_types}"]
        created_by = self._auth_token.get(const.INMANTA_CREATED_BY_URN)
        if created_by:
            parts.append(f"created_by={created_by}")
        env = self._auth_token.get(const.INMANTA_URN + "env")
        if env:
            parts.append(f"env={env}")
        return " ".join(parts)


# Shared
class RESTBase(util.TaskHandler[None], abc.ABC):
    """
    Base class for REST based client and servers
    """

    _id: str

    @property
    def id(self) -> str:
        return self._id

    def _decode(self, body: bytes | None) -> Optional[JsonType]:
        """
        Decode a response body
        """
        result = None
        if body is not None and len(body) > 0:
            result = cast(JsonType, json.loads(escape.to_basestring(body)))

        return result


class AuthnzInterface(abc.ABC):
    """An interface that provides access to auth status and policy engine."""

    @abc.abstractmethod
    def is_auth_enabled(self) -> bool:
        """
        Return True iff authentication is enabled.
        """
        raise NotImplementedError()

    @abc.abstractmethod
    def get_authorization_provider(self) -> providers.AuthorizationProvider | None:
        """
        Returns the authorization provider or None if we are not running on the server.
        """
        raise NotImplementedError()


async def execute_call(
    endpoint: AuthnzInterface,
    config: common.UrlMethod | None,
    message: dict[str, object],
    request_headers: Mapping[str, str],
    remote_ip: Optional[str] = None,
    query_string_arguments: Set[str] = frozenset(),
) -> common.Response:
    """
    :param query_string_arguments: The names of the keys in the given message that were obtained by parsing the
                                   query string of the request.
    """
    if config is None:
        raise Exception("This method is unknown! This should not occur!")
    try:
        # First check if the call is authenticated, then process the request so we can handle it and then authorize it.
        # Authorization might need data from the request but we do not want to process it before we are sure the call
        # is authenticated.
        arguments = CallArguments(
            config, message, request_headers, remote_ip=remote_ip, query_string_arguments=query_string_arguments
        )
        # Authentication
        if endpoint.is_auth_enabled():
            arguments.parse_and_validate_auth_token()
            await auth.validate_token(arguments.auth_token, arguments.method_properties)

        await arguments.process()

        # Authorization
        authorization_provider = endpoint.get_authorization_provider()
        if authorization_provider:
            await authorization_provider.authorize_request(arguments)

        for notice in config.properties.get_deprecation_notices(message, by_endpoint=True):
            # Warn once for each actor, then log at debug level: a client in a loop would flood the log
            actor: str = arguments.describe_actor()
            first_report: bool = (notice, actor) not in _reported_deprecations
            _reported_deprecations.add((notice, actor))
            LOGGER.log(logging.WARNING if first_report else logging.DEBUG, "%s Called by %s", notice, actor)

        LOGGER.debug(
            "Calling method %s(%s) %s",
            config.method_name,
            ", ".join([f"{name}={common.shorten(str(value))}" for name, value in arguments.call_args.items()]),
            arguments.describe_actor(),
        )

        with tracing.span("Calling method " + config.method_name, arguments=arguments.call_args):
            result = await config.handler(**arguments.call_args)

        return await arguments.process_return(result)
    except pydantic.ValidationError:
        LOGGER.exception("The handler %s caused a validation error in a data model (pydantic).", config.handler)
        raise exceptions.ServerError("data validation error.")

    except exceptions.BaseHttpException:
        LOGGER.debug("An HTTP Error occurred", exc_info=True)
        raise

    except Exception:
        LOGGER.exception("An exception occurred during the request.")
        raise exceptions.ServerError("An internal server error occurred.")


def match_call(
    call_targets: list[common.CallTarget], url: str, method: str
) -> tuple[dict[str, str] | None, common.UrlMethod | None]:
    """Match a URL and HTTP method against registered call targets, returning the matched parameters and method handler."""
    for target in call_targets:
        url_map = target.get_op_mapping()
        for url_re, handlers in url_map.items():
            if not url_re.endswith("$"):
                url_re += "$"
            match = re.match(url_re, url)
            if match and method in handlers:
                return {parse.unquote(k): parse.unquote(v) for k, v in match.groupdict().items()}, handlers[method]

    return None, None
