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

import asyncio
import enum
import functools
import gzip
import importlib
import inspect
import io
import json
import logging
import re
import time
import typing
import uuid
import warnings
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping, MutableMapping, Sequence
from datetime import datetime
from enum import Enum
from inspect import Parameter
from typing import TYPE_CHECKING, Any, Generic, Iterator, Optional, Protocol, TypeVar, Union, cast, get_type_hints
from urllib import parse

import docstring_parser
import pydantic
import typing_inspect
from pydantic import ValidationError
from pydantic.main import create_model
from tornado import web

import typing_extensions
from inmanta import const, types, util
from inmanta.protocol import exceptions
from inmanta.protocol.auth import auth
from inmanta.protocol.auth.decorators import AuthorizationMetadata
from inmanta.protocol.openapi import model as openapi_model
from inmanta.stable_api import stable_api
from inmanta.types import ArgumentTypes, BaseModel, DateTimeNormalizerModel, HandlerType, JsonType, ReturnTypes

if TYPE_CHECKING:
    from inmanta.protocol.rest.client import RESTClient


@warnings.deprecated("Use inmanta.util.to_json instead")
def custom_json_encoder(o: object, tz_aware: bool = True) -> object:
    """
    Deprecated json.dumps default hook: encodes o like inmanta.util.to_json does, tz_aware is ignored.
    """
    return json.loads(util.to_json(o))


@warnings.deprecated("Use inmanta.util.to_json instead")
def json_encode(value: object, tz_aware: bool = True) -> str:
    """
    Deprecated: use inmanta.util.to_json. Encodes the value like to_json does, tz_aware is ignored.
    """
    return util.to_json(value).decode()


LOGGER: logging.Logger = logging.getLogger(__name__)

HTML_ENCODING = "ISO-8859-1"
UTF8_ENCODING = "UTF-8"
CONTENT_TYPE = "Content-Type"
JSON_CONTENT = "application/json"
HTML_CONTENT = "text/html"
OCTET_STREAM_CONTENT = "application/octet-stream"
ZIP_CONTENT = "application/zip"
UTF8_CHARSET = "charset=UTF-8"
HTML_CONTENT_WITH_UTF8_CHARSET = f"{HTML_CONTENT}; {UTF8_CHARSET}"


R = typing_extensions.TypeVar("R", bound=types.ReturnTypes, covariant=True, default=types.ReturnTypes)
V = typing_extensions.TypeVar("V", bound=types.SimpleTypes, covariant=True, default=types.SimpleTypes)


class CallContext:
    """A context variable that provides more information about the current call context"""

    request_headers: Mapping[str, str]
    auth_token: Optional[auth.claim_type]
    auth_username: Optional[str]
    # The peer IP of the connection (the direct client, or the reverse proxy when the API is
    # fronted by one). None when it could not be determined (e.g. internal calls).
    remote_ip: Optional[str]

    def __init__(
        self,
        request_headers: Mapping[str, str],
        auth_token: Optional[auth.claim_type],
        auth_username: Optional[str],
        remote_ip: Optional[str] = None,
    ) -> None:
        self.request_headers = request_headers
        self.auth_token = auth_token
        self.auth_username = auth_username
        self.remote_ip = remote_ip


class ArgOption:
    """
    Argument options to transform arguments before dispatch
    """

    def __init__(
        self,
        getter: Callable[[Any, dict[str, str]], types.AsyncioCoroutine[Any]],
        # Type is Any to Any because it transforms from method to handler but in the current typing there is no link
        header: Optional[str] = None,
        reply_header: bool = True,
    ) -> None:
        """
        :param header: Map this argument to a header with the following name.
        :param reply_header: If the argument is mapped to a header, this header will also be included in the reply
        :param getter: Call this method after validation and pass its return value to the method call. This may change the
                       type of the argument. This method can raise an HTTPException to return a 404 for example.
        """
        self.header = header
        self.reply_header = reply_header
        self.getter = getter


class Request:
    """
    A protocol request
    """

    def __init__(
        self, url: str, method: str, headers: dict[str, str], body: Optional[JsonType], reply_id: Optional[uuid.UUID] = None
    ) -> None:
        self._url = url
        self._method = method
        self._headers = headers
        self._body = body
        # Reply ID is used to send back the result
        # If None, no reply is expected
        #  i.e. this call will immediately return, potentially even before the request is dispatched
        self.reply_id: uuid.UUID | None = reply_id

    @property
    def body(self) -> Optional[JsonType]:
        return self._body

    @property
    def url(self) -> str:
        return self._url

    @property
    def headers(self) -> dict[str, str]:
        return self._headers

    @property
    def method(self) -> str:
        return self._method

    def to_dict(self) -> JsonType:
        return_dict: JsonType = {"url": self._url, "headers": self._headers, "body": self._body, "method": self._method}
        if self.reply_id is not None:
            return_dict["reply_id"] = self.reply_id

        return return_dict

    @classmethod
    def from_dict(cls, value: JsonType) -> "Request":
        """Rebuild a request from a dict"""
        reply_id: Optional[str] = None
        if "reply_id" in value:
            reply_id = cast(str, value.pop("reply_id"))

        req = Request(**value)

        if reply_id is not None:
            req.reply_id = uuid.UUID(reply_id)

        return req


T_co = TypeVar("T_co", bound=Union[None, ArgumentTypes], covariant=True)


class ReturnValue(Generic[T_co]):
    """
    An object that handlers can return to provide a response to a method call.
    """

    def __init__(
        self,
        status_code: int = 200,
        headers: MutableMapping[str, str] = {},
        response: Optional[T_co] = None,
        content_type: str = JSON_CONTENT,
        links: Optional[dict[str, str]] = None,
    ) -> None:
        self._status_code = status_code
        self._warnings: list[str] = []
        self._headers = headers
        self._headers[CONTENT_TYPE] = content_type
        self._content_type = content_type
        self._response = response
        self._links = links

    @property
    def status_code(self) -> int:
        return self._status_code

    @property
    def headers(self) -> MutableMapping[str, str]:
        return self._headers

    def _get_without_envelope(self) -> ReturnTypes:
        """Get the body without an envelope specified"""
        if len(self._warnings):
            LOGGER.info("Got warnings for client but cannot transfer because no envelope is used.")

        if self._response is None:
            if len(self._warnings):
                return {"metadata": {"warnings": self._warnings}}
            return None

        return self._response

    def _get_with_envelope(self, envelope_key: str) -> ReturnTypes:
        """Get the body with an envelope specified"""
        response: dict[str, Any] = {}
        response[envelope_key] = self._response

        if len(self._warnings):
            response["metadata"] = {"warnings": self._warnings}
        if self._links:
            response["links"] = self._links

        return response

    def get_body(self, envelope: bool, envelope_key: str) -> ReturnTypes:
        """Get the response body.

        When the content_type of this ReturnValue is not 'application/json',
        the parameter `envelope` and `envelope_key` will be ignored. In that
        case, this method will behave as if envelope=False was used.

        :param envelope: Should the response be mapped into a data key
        :param envelope_key: The envelope key to use
        """
        if not envelope or self._headers[CONTENT_TYPE] != JSON_CONTENT:
            return self._get_without_envelope()
        else:
            return self._get_with_envelope(envelope_key)

    def add_warnings(self, warnings: list[str]) -> None:
        self._warnings.extend(warnings)

    def __repr__(self) -> str:
        return f"ReturnValue<code={self.status_code} headers=<{self.headers}> response=<{self._response}>>"

    def __str__(self) -> str:
        return repr(self)


class Response:
    """
    A response object of a call
    """

    @classmethod
    def create(
        cls,
        result: ReturnValue,
        envelope: bool,
        envelope_key: Optional[str] = None,
    ) -> "Response":
        """
        Create a response from a return value
        """
        return cls(status_code=result.status_code, headers=result.headers, body=result.get_body(envelope, envelope_key))

    def __init__(self, status_code: int, headers: MutableMapping[str, str], body: ReturnTypes = None) -> None:
        self._status_code = status_code
        self._headers = headers
        self._body = body

    @property
    def body(self) -> ReturnTypes:
        return self._body

    @property
    def headers(self) -> MutableMapping[str, str]:
        return self._headers

    @property
    def status_code(self) -> int:
        return self._status_code


class InvalidPathException(Exception):
    """This exception is raised when a path definition is invalid."""


class UrlPath:
    """Class to handle manipulation of method paths"""

    def __init__(self, path: str) -> None:
        self._path = path
        self._vars = self._parse_path()

    def _parse_path(self) -> list[str]:
        if self._path[0] != "/":
            raise InvalidPathException(f"{self._path} should start with a /")

        return re.findall("<([^<>]+)>", self._path)

    def validate_vars(self, method_vars: Iterable[str], function_name: str) -> None:
        """Are all variable defined in the method"""
        for var in self._vars:
            if var not in method_vars:
                raise InvalidPathException(f"Variable {var} in path {self._path} is not defined in function {function_name}.")

    @property
    def path(self) -> str:
        return self._path

    @property
    def variables(self) -> Sequence[str]:
        """The names of the variables in the path"""
        return self._vars

    @property
    def openapi_path(self) -> str:
        """Return the path with variables in OpenAPI {var} notation."""
        path = self._path
        for var in self._vars:
            path = path.replace(f"<{var}>", f"{{{var}}}")
        return path

    def generate_path(self, variables: dict[str, str]) -> str:
        """Create a path with all variables substituted"""
        path = self._path
        for var in self._vars:
            if var not in variables:
                raise KeyError(f"No value provided for variable {var}")
            path = path.replace(f"<{var}>", variables[var])

        return path

    def generate_regex_path(self) -> str:
        """Generate a path that uses regex named groups for tornado"""
        path = self._path
        for var in self._vars:
            path = path.replace(f"<{var}>", f"(?P<{var}>[^/]+)")

        return path

    def has_path_variable(self, var_name: str) -> bool:
        """
        Return True iff the given var_name is a path parameter of this UrlPath.
        """
        return var_name in self._vars


class InvalidMethodDefinition(Exception):
    """This exception is raised when the definition of a method is invalid."""


VALID_URL_ARG_TYPES = (Enum, uuid.UUID, str, float, int, bool, datetime)
VALID_SIMPLE_ARG_TYPES = (
    BaseModel,
    Enum,
    uuid.UUID,
    str,
    float,
    int,
    bool,
    datetime,
    bytes,
    pydantic.AnyUrl,
    pydantic.SecretStr,
)


class VersionMatch(str, Enum):
    lowest = "lowest"
    """ Select the lowest available version of the method
    """
    highest = "highest"
    """ Select the highest available version of the method
    """
    exact = "exact"
    """ Select the exact version of the method
    """


class MethodProperties(Generic[R]):
    """
    This class stores the information from a method definition
    """

    methods: dict[str, list["MethodProperties"]] = defaultdict(list)

    @classmethod
    def register_method(cls, properties: "MethodProperties") -> None:
        """
        Register new method properties. Multiple properties on a method is supported but the (URL, API version) combination has
        to be unique.
        """
        current_list = [(x.path, x.api_version) for x in cls.methods[properties.function.__name__]]
        if (properties.path, properties.api_version) in current_list:
            raise Exception(
                f"Method {properties.function.__name__} already has a "
                f"method definition for api path {properties.path} and API version {properties.api_version}"
            )
        if (
            cls.methods[properties.function_name]
            and cls.methods[properties.function_name][-1].authorization_metadata is not None
        ):
            raise Exception(
                f"Method {properties.function_name} has a @method/@typedmethod annotation above an @auth annotation."
                " The @auth method always needs to be defined above the @method/@typedmethod annotations."
            )

        cls.methods[properties.function_name].append(properties)

    @classmethod
    def select_method(
        cls, name: str, match_constraint: VersionMatch = VersionMatch.lowest, exact_version: int = 0
    ) -> Optional["MethodProperties"]:
        """Select a method to call with the given name and using the given match constraint

        :param name: The name of the method to select
        :param match_constraint: How to decide which version to match against
        :param exact_version: The exact version to match against in case of VersionMatch.exact
        """
        if name not in cls.methods:
            return None

        methods = cls.methods[name]

        if match_constraint is VersionMatch.lowest:
            return min(methods, key=lambda x: x.api_version)
        elif match_constraint is VersionMatch.highest:
            return max(methods, key=lambda x: x.api_version)
        elif match_constraint is VersionMatch.exact:
            return next((m for m in methods if m.api_version == exact_version), None)

        return None

    def __init__(
        self,
        function: Callable[..., R | ReturnValue[R]],
        path: str,
        operation: str,
        reply: bool,
        arg_options: dict[str, ArgOption],
        timeout: Optional[int],
        server_agent: bool,
        api: Optional[bool],
        agent_server: bool,
        client_types: list[const.ClientType],
        api_version: int,
        api_prefix: str,
        envelope: bool,
        typed: bool = False,
        envelope_key: str = const.ENVELOPE_KEY,
        strict_typing: bool = True,
        enforce_auth: bool = True,
        varkw: bool = False,
        token_param: str | None = None,
        document_in_service_swagger: bool = False,
        include_response_in_docs_swagger: bool = True,
        allow_env_scoped_tokens: bool = False,
        deprecated: Optional[str] = None,
        deprecated_arguments: Sequence[str] = (),
    ) -> None:
        """
        Decorator to identify a method as a RPC call. The arguments of the decorator are used by each transport to build
        and model the protocol.

        :param path: The path in the url
        :param operation: The type of HTTP operation (verb)
        :param timeout: nr of seconds before request it terminated
        :param api: This is a call from the client to the Server (True if not server_agent and not agent_server)
        :param server_agent: This is a call from the Server to the Agent (reverse http channel through long poll)
        :param agent_server: This is a call from the Agent to the Server
        :param client_types: The allowed client types for this call
        :param arg_options: Options related to arguments passed to the method. The key of this dict is the name of the arg
                            to which the options apply.
        :param api_version: The version of the api this method belongs to
        :param api_prefix: The prefix of the method: /<prefix>/v<version>/<method_name>
        :param envelope: Put the response of the call under an envelope key.
        :param typed: Is the method definition typed or not
        :param envelope_key: The envelope key to use
        :param strict_typing: If true, does not allow `Any` when validating argument types
        :param enforce_auth: When set to true authentication is enforced on this endpoint. When set to false, authentication is
                             not enforced, even if auth is enabled.
        :param varkw: If true, additional arguments are allowed and will be dispatched to the handler. The handler is
                      responsible for the validation.
        :param reply: If False, this is a fire-and-forget query: we will not wait for any result, just deliver the call
        :param token_param: The parameter that contains the authorization token or None if the authorization token
                            should be retrieved from the Authorization header.
        :param document_in_service_swagger: (LSM extension only, ignored otherwise) This parameter controls whether this
            endpoint should be documented in the swagger served by the `lsm_services_openapi_docs` endpoint for each service
            of the catalog.
        :param include_response_in_docs_swagger: This parameter controls whether the response for this endpoint should be
            documented in the swagger served in the `REST API reference` section of the Inmanta documentation.
        :param allow_env_scoped_tokens: If the API endpoint is not scoped to a specific environment and the legacy authorization
                                       provider is used, indicates whether the API call should be allowed for environment-scoped
                                       tokens.
        :param deprecated: Set to deprecate the method: the sentence that tells what to use instead.
        :param deprecated_arguments: The names of the arguments of the method that are deprecated and ignored.
        """
        if api is None:
            api = not server_agent and not agent_server

        assert not (enforce_auth and server_agent), "Can not authenticate the return channel"

        self._path = UrlPath(path)
        self.path = path
        self._operation = operation
        self._reply = reply
        self._arg_options = arg_options
        self._timeout = timeout
        self._server_agent = server_agent
        self._api: bool = api
        self._agent_server = agent_server
        self._client_types = client_types
        self._api_version = api_version
        self._api_prefix = api_prefix
        self._envelope = envelope
        self._envelope_key = envelope_key
        self._strict_typing = strict_typing
        self._enforce_auth = enforce_auth
        self.function = function
        self.function_name = function.__name__
        self._varkw: bool = varkw
        self._varkw_name: Optional[str] = None
        self._return_type: Optional[type[R]] = None
        self.token_param = token_param
        self.document_in_service_swagger = document_in_service_swagger
        self.include_response_in_docs_swagger = include_response_in_docs_swagger

        self._parsed_docstring = docstring_parser.parse(text=function.__doc__, style=docstring_parser.DocstringStyle.REST)
        self._docstring_parameter_map = {p.arg_name: p.description for p in self._parsed_docstring.params}

        # validate client types
        for ct in self._client_types:
            if ct not in [client_type for client_type in const.ClientType]:
                raise InvalidMethodDefinition(f"Invalid client type {ct} specified for function {function}")

        self._validate_function_types(typed)
        self.argument_validator = self.arguments_to_pydantic()

        if not hasattr(self.function, "__method_properties__"):
            self.function.__method_properties__ = []
        self.function.__method_properties__.append(self)

        self.authorization_metadata: AuthorizationMetadata | None = None
        self.allow_env_scoped_tokens: bool = allow_env_scoped_tokens

        unknown_arguments = set(deprecated_arguments) - set(inspect.signature(function).parameters)
        if unknown_arguments:
            raise InvalidMethodDefinition(f"Deprecated arguments {sorted(unknown_arguments)} are no arguments of {function}")
        self.deprecated: Optional[str] = deprecated
        self.deprecated_arguments: Sequence[str] = deprecated_arguments

    def get_deprecation_notices(self, arguments: Mapping[str, object], *, by_endpoint: bool = False) -> list[str]:
        """
        Returns a notice for each deprecated element a call uses: the method itself and each deprecated argument
        that has a value.

        :param arguments: The arguments of the call, by name.
        :param by_endpoint: Name the method by its endpoint, e.g. GET /api/v1/agent, instead of by its Python name.
        """
        subject: str = (
            f"{self.operation} {self.get_full_path()} API endpoint" if by_endpoint else f"{self.function_name} API method"
        )
        notices: list[str] = []
        if self.deprecated is not None:
            notices.append(f"The {subject} is deprecated and will be removed in the next major version. {self.deprecated}")
        notices.extend(
            f"The {name} argument of the {subject} is deprecated and will be removed in the next major version:"
            " it is ignored."
            for name in self.deprecated_arguments
            if arguments.get(name) is not None
        )
        return notices

    @classmethod
    def get_open_policy_agent_data(cls) -> dict[str, object]:
        """
        Return the information about the different endpoints that exist
        in the format used as data to Open Policy Agent.
        """
        endpoints = {}
        for method_properties_list in cls.methods.values():
            for method_properties in method_properties_list:
                auth_metadata = method_properties.authorization_metadata
                if auth_metadata is None:
                    continue
                endpoint_id = f"{method_properties.operation} {method_properties.get_full_path()}"
                environment_param = (
                    method_properties._get_argument_name_for_policy_engine(auth_metadata.environment_param)
                    if auth_metadata.environment_param
                    else None
                )
                endpoints[endpoint_id] = {
                    "client_types": [c.value for c in method_properties.client_types],
                    "auth_label": auth_metadata.auth_label.value,
                    "read_only": auth_metadata.read_only,
                    "environment_param": environment_param,
                }
        return {"endpoints": endpoints}

    def _get_argument_name_for_policy_engine(self, arg_name: str) -> str:
        """
        Return the name for the given argument as it should be fed into the access policy.

        :param arg_name: The name of the argument as mentioned in the method annotated with @method or @typedmethod.
        """
        if arg_name in self.arg_options and self.arg_options[arg_name].header:
            # Make sure we use the name of the header if the parameter was set using a header.
            # The data in the access policy needs to be structured like on the API, because
            # that is the structure that end-users know.
            header_name = self.arg_options[arg_name].header
            assert header_name is not None  # Make mypy happy
            return header_name
        else:
            return arg_name

    def is_external_interface(self) -> bool:
        """
        Returns False iff this endpoint is exclusively used by other software components
        (agent, scheduler, compiler, etc.).
        """
        if self._agent_server or self._server_agent:
            return False
        machine_to_machine_client_types = {const.ClientType.agent, const.ClientType.compiler}
        return len(set(self.client_types) - machine_to_machine_client_types) > 0

    @property
    def varkw(self) -> bool:
        """Does the method allow for a variable number of key/value arguments."""
        return self._varkw

    @property
    def enforce_auth(self) -> bool:
        return self._enforce_auth

    @property
    def return_type(self) -> type[R]:
        if self._return_type is None:
            raise InvalidMethodDefinition("Only typed methods have a return type")
        return self._return_type

    @functools.cached_property
    def return_type_adapter(self) -> pydantic.TypeAdapter[R]:
        """Return a cached TypeAdapter for this method's return type."""
        return pydantic.TypeAdapter(self.return_type)

    def validate_arguments(self, values: dict[str, Any]) -> dict[str, Any]:
        """
        Validate methods arguments. Values is a dict with key/value pairs for the arguments (similar to kwargs). This method
        validates and converts types if required (e.g. str to int). The returns value has the correct typing to dispatch
        to method handlers.
        """
        try:
            out = self.argument_validator(**values)
            return {f: getattr(out, f) for f in self.argument_validator.model_fields.keys()}
        except ValidationError as e:
            error_msg = f"Failed to validate argument\n{str(e)}"
            LOGGER.exception(error_msg)
            raise exceptions.BadRequest(error_msg, {"validation_errors": e.errors()})

    def arguments_to_pydantic(self) -> type[pydantic.BaseModel]:
        """
        Convert the method arguments to a pydantic model that allows to validate a message body with pydantic
        """
        sig = inspect.signature(self.function)

        def to_tuple(param: Parameter) -> tuple[object, Optional[object]]:
            if param.annotation is Parameter.empty:
                return (Any, param.default if param.default is not Parameter.empty else None)
            if param.default is not Parameter.empty:
                return (param.annotation, param.default)
            else:
                return (param.annotation, None)

        return create_model(
            f"{self.function_name}_arguments",
            **{param.name: to_tuple(param) for param in sig.parameters.values() if param.name != self._varkw_name},
            __base__=DateTimeNormalizerModel,
        )

    def arguments_in_url(self) -> bool:
        return self.operation == "GET"

    def _validate_function_types(self, typed: bool) -> None:
        """Validate the type hints used in the method definition.

        For arguments the following types are supported:
        - Simpletypes: BaseModel, datetime, Enum, uuid.UUID, str, float, int, bool
        - Simpletypes includes Any iff strict_typing == False
        - List[Simpletypes]: A list of simple types
        - Dict[str, Simpletypes]: A dict with string keys and simple types

        For return types:
        - Everything for arguments
        - None is allowed
        - ReturnValue with a type parameter. The type must be the allowed types for arguments or none
        """
        type_hints = get_type_hints(self.function)

        # TODO: only primitive types are allowed in the path
        # TODO: body and get does not work
        self._path.validate_vars(type_hints.keys(), str(self.function))

        if self.token_param is not None and self.token_param not in type_hints:
            raise InvalidMethodDefinition(f"token_param ({self.token_param}) is missing in parameters of method.")

        if not typed:
            self._return_type = typing.Any  # type: ignore
            return

        # now validate the arguments and return type
        full_spec = inspect.getfullargspec(self.function)
        for arg in full_spec.args:
            if arg not in type_hints:
                raise InvalidMethodDefinition(f"{arg} in function {self.function} has no type annotation.")
            self._validate_type_arg(
                arg, type_hints[arg], strict=self.strict_typing, allow_none_type=True, in_url=self.arguments_in_url()
            )

        if self.varkw:
            # check if a varkw is added to the method and has the type object
            if full_spec.varkw is None:
                raise InvalidMethodDefinition(
                    f"varkw is set to true in the annotation but there is no ** variable in method {self.function}. "
                    "Add `**kwargs: object` for example."
                )

            self._varkw_name = full_spec.varkw

            # if the variable is there, it needs to have the type object. All other specialisations need to be validated
            # by the handler itself.
            if type_hints[full_spec.varkw] is not object:
                raise InvalidMethodDefinition(f"The arguments **{full_spec.varkw} should have `object` as type annotation.")

        elif full_spec.varkw is not None:
            raise InvalidMethodDefinition(
                f"A key/value argument is only allowed when `varkw` is set to true in method {self.function}."
            )

        self._return_type = self._validate_return_type(type_hints["return"], strict=self.strict_typing)

    def _validate_return_type(self, arg_type: type, *, strict: bool = True) -> type[R]:
        """Validate the return type"""
        # Note: we cannot call issubclass on a generic type!
        arg = "return type"

        def is_return_value_type(arg_type: type) -> bool:
            if typing_inspect.is_generic_type(arg_type):
                origin = typing_inspect.get_origin(arg_type)
                assert origin is not None  # Make mypy happy
                return types.issubclass(origin, ReturnValue)
            else:
                return False

        if is_return_value_type(arg_type):
            return_type = typing_inspect.get_args(arg_type, evaluate=True)[0]
            self._validate_type_arg(arg, return_type, strict=strict, allow_none_type=True)
            return return_type  # type: ignore

        elif (
            not typing_inspect.is_generic_type(arg_type)
            and isinstance(arg_type, type)
            and types.issubclass(arg_type, ReturnValue)
        ):
            raise InvalidMethodDefinition("ReturnValue should have a type specified.")

        else:
            self._validate_type_arg(arg, arg_type, allow_none_type=True, strict=strict)
            return arg_type

    def _validate_type_arg(
        self, arg: str, arg_type: type, *, strict: bool = True, allow_none_type: bool = False, in_url: bool = False
    ) -> None:
        """Validate the given type arg recursively

        :param arg: The name of the argument
        :param arg_type: The annotated type fo the argument
        :param strict: If true, does not allow `Any`
        :param allow_none_type: If true, allow `None` as the type for this argument
        :param in_url: This argument is passed in the URL
        """
        if typing_inspect.is_new_type(arg_type):
            return self._validate_type_arg(
                arg,
                arg_type.__supertype__,
                strict=strict,
                allow_none_type=allow_none_type,
                in_url=in_url,
            )

        # Any json value: a recursive type alias without Any, so it is valid in strict mode
        json_alias: object = types.StrictJson
        if arg_type is json_alias:
            if in_url:
                raise InvalidMethodDefinition(f"Type StrictJson of argument {arg} is not allowed for {self.operation}")
            return

        if arg_type is Any or arg_type is object:
            if strict:
                raise InvalidMethodDefinition(
                    f"Invalid type for argument {arg}: {arg_type.__name__} type is not allowed in strict mode"
                )
            return

        if typing_inspect.is_union_type(arg_type):
            # Make sure there is only one list and one dict in the union, otherwise we cannot process the arguments
            cnt: dict[str, int] = defaultdict(int)
            for sub_arg in typing_inspect.get_args(arg_type, evaluate=True):
                self._validate_type_arg(arg, sub_arg, strict=strict, allow_none_type=allow_none_type, in_url=in_url)

                if typing_inspect.is_generic_type(sub_arg):
                    cnt[sub_arg.__name__] += 1

            for name, n in cnt.items():
                if n > 1:
                    raise InvalidMethodDefinition(f"Union of argument {arg} can contain only one generic {name}")

        elif isinstance(arg_type, type) and types.issubclass(
            arg_type, VALID_URL_ARG_TYPES if in_url else VALID_SIMPLE_ARG_TYPES
        ):
            # A concrete class that is a valid simple type. This is checked before the generic
            # branch because some concrete types (e.g. pydantic SecretStr) subclass a Generic base
            # and would otherwise be misdetected as an unparameterized generic.
            pass

        elif typing_inspect.is_generic_type(arg_type):
            orig = typing_inspect.get_origin(arg_type)
            assert orig is not None  # Make mypy happy
            is_literal_type: bool = typing_inspect.is_literal_type(orig)

            if not is_literal_type and orig not in (list, dict, Sequence, Mapping):
                raise InvalidMethodDefinition(
                    f"Type {arg_type} of argument {arg} can only be generic list / Sequence, dict / Mapping or Literal"
                )

            args = typing_inspect.get_args(arg_type, evaluate=True)
            if len(args) == 0:
                raise InvalidMethodDefinition(
                    f"Type {arg_type} of argument {arg} must have a type parameter:"
                    " non-parametrized List, Dict or Literal is not allowed."
                )
            elif is_literal_type:  # A generic Literal
                if not all(isinstance(a, Enum) for a in args):
                    raise InvalidMethodDefinition(f"Type {arg_type} of argument {arg} must be an instance of an Enum.")
            elif len(args) == 1:  # A generic list
                unsubscripted_arg = typing_inspect.get_origin(args[0]) if typing_inspect.get_origin(args[0]) else args[0]
                assert unsubscripted_arg is not None  # Make mypy happy
                if in_url and (unsubscripted_arg in (list, dict, Sequence, Mapping)):
                    raise InvalidMethodDefinition(
                        f"Type {arg_type} of argument {arg} is not allowed for {self.operation}, "
                        f"lists of dictionaries and lists of lists are not supported for GET requests"
                    )
                self._validate_type_arg(arg, args[0], strict=strict, allow_none_type=allow_none_type, in_url=in_url)

            elif len(args) == 2:  # Generic Dict
                if not types.issubclass(args[0], str):
                    raise InvalidMethodDefinition(
                        f"Type {arg_type} of argument {arg} must be a Dict with str keys and not {args[0].__name__}"
                    )
                unsubscripted_dict_value_arg = (
                    typing_inspect.get_origin(args[1]) if typing_inspect.get_origin(args[1]) else args[1]
                )
                assert unsubscripted_dict_value_arg is not None  # Make mypy happy
                if in_url and (typing_inspect.is_union_type(args[1]) or unsubscripted_dict_value_arg in (dict, Mapping)):
                    raise InvalidMethodDefinition(
                        f"Type {arg_type} of argument {arg} is not allowed for {self.operation}, "
                        f"nested dictionaries and union types for dictionary values are not supported for GET requests"
                    )

                self._validate_type_arg(arg, args[1], strict=strict, allow_none_type=True, in_url=in_url)

            elif len(args) > 2:
                raise InvalidMethodDefinition(f"Failed to validate type {arg_type} of argument {arg}.")

        elif not in_url and types.issubclass(arg_type, VALID_SIMPLE_ARG_TYPES):
            pass
        elif in_url and types.issubclass(arg_type, VALID_URL_ARG_TYPES):
            pass
        elif allow_none_type and types.issubclass(arg_type, type(None)):
            # A check for optional arguments
            pass
        elif issubclass(arg_type, CallContext):
            raise InvalidMethodDefinition("CallContext should only be defined in the handler, not the method.")
        else:
            valid_types = ", ".join([x.__name__ for x in VALID_SIMPLE_ARG_TYPES])
            raise InvalidMethodDefinition(
                f"Type {arg_type.__name__} of argument {arg} must be one of {valid_types} or a List of these types or a "
                "Dict with str keys and values of these types."
            )

    @property
    def operation(self) -> str:
        return self._operation

    @property
    @stable_api
    def arg_options(self) -> dict[str, ArgOption]:
        return self._arg_options

    @property
    def timeout(self) -> Optional[int]:
        return self._timeout

    @property
    def agent_server(self) -> bool:
        return self._agent_server

    @property
    def reply(self) -> bool:
        return self._reply

    @property
    def client_types(self) -> list[const.ClientType]:
        return self._client_types

    @property
    def envelope(self) -> bool:
        return self._envelope

    @property
    def envelope_key(self) -> str:
        return self._envelope_key

    @property
    def strict_typing(self) -> bool:
        return self._strict_typing

    @property
    def api_version(self) -> int:
        return self._api_version

    @stable_api
    def get_long_method_description(self) -> Optional[str]:
        """
        Return the full description present in the docstring of the method, excluding the first paragraph.
        """
        return self._parsed_docstring.long_description

    @stable_api
    def get_short_method_description(self) -> Optional[str]:
        """
        Return the first paragraph of the description present in the docstring of the method.
        """
        return self._parsed_docstring.short_description

    def get_description_for_param(self, param_name: str) -> Optional[str]:
        """
        Return the description for a certain parameter present in the docstring.
        """
        return self._docstring_parameter_map.get(param_name, None)

    def _get_http_status_code_for_exception(self, exception_name: str) -> int:
        """
        Returns the HTTP status code for a given exception. Exceptions can be
        specified in two different ways:

        1) A fully qualified path to the exception.
        2) The name of the exception if the exception is defined in the
           inmanta.protocol.exceptions module.

        Status code 500 is returned for exceptions which don't extend BaseHttpException.
        """
        if "." in exception_name:
            # Exception name was specified with fully-qualified path
            splitted_exception_name = exception_name.rsplit(".", maxsplit=1)
            module_path = splitted_exception_name[0]
            cls_name = splitted_exception_name[1]
        else:
            # Exception should be located in the inmanta.protocol.exceptions module
            module_path = "inmanta.protocol.exceptions"
            cls_name = exception_name

        try:
            module = importlib.import_module(module_path)
            cls = module.__getattribute__(cls_name)
            if not inspect.isclass(cls) or not issubclass(cls, exceptions.BaseHttpException):
                return 500
            cls_instance = cls()
            return cls_instance.to_status()
        except Exception:
            return 500

    def get_description_foreach_http_status_code(self) -> dict[int, str]:
        """
        This method return a mapping from the HTTP status code to
        the associated description specified in the docstring using
        the :returns: and :raises <exception>: statements.
        """
        result = {}

        # Get description for return statement
        if self._parsed_docstring.returns is not None and self._parsed_docstring.returns.description is not None:
            result[200] = self._parsed_docstring.returns.description
        else:
            result[200] = ""

        # Get descriptions for raises statements
        for raise_statement in self._parsed_docstring.raises:
            exception_name = raise_statement.type_name
            status_code = self._get_http_status_code_for_exception(exception_name)
            result[status_code] = raise_statement.description if raise_statement.description is not None else ""

        return result

    def get_call_headers(self) -> set[str]:
        """
        Returns the set of headers required to create call
        """
        headers = set()
        headers.add("Authorization")

        for arg in self._arg_options.values():
            if arg.header is not None:
                headers.add(arg.header)

        return headers

    def get_listen_url(self) -> str:
        """
        Create a listen url for this method
        """
        url = "/%s/v%d" % (self._api_prefix, self._api_version)
        return url + self._path.generate_regex_path()

    def get_full_path(self) -> str:
        """
        Return the path of this endpoint including the api prefix and version number.
        """
        return f"/{self._api_prefix}/v{self._api_version}{self._path.path}"

    def get_openapi_path(self) -> str:
        """Return the full path with OpenAPI {var} notation for path parameters."""
        return f"/{self._api_prefix}/v{self._api_version}{self._path.openapi_path}"

    def get_call_url(self, msg: Mapping[str, object]) -> str:
        """
        Create a calling url for the client
        """
        url = "/%s/v%d" % (self._api_prefix, self._api_version)
        # Only format the path parameters: the other arguments can be large, e.g. a request body.
        return url + self._path.generate_path({k: parse.quote(str(msg[k]), safe="") for k in self._path.variables if k in msg})

    def build_call(self, args: Sequence[object], kwargs: Mapping[str, object] = {}) -> Request:
        """
        Build a call from the given arguments. This method returns the url, headers, and body for the call.
        """
        # create the message
        msg: dict[str, Any] = dict(kwargs)

        # map the argument in arg to names
        argspec = inspect.getfullargspec(self.function)
        for i in range(len(args)):
            msg[argspec.args[i]] = args[i]

        path_params = {k for k, v in msg.items() if v is not None and f"<{k}>" in self._path.path}

        url = self.get_call_url(msg)

        headers = {}

        for arg_name in list(msg.keys()):
            if isinstance(msg[arg_name], enum.Enum):  # Handle enum values "special"
                msg[arg_name] = msg[arg_name].name

            if arg_name in self.arg_options:
                opts = self.arg_options[arg_name]
                if opts.header:
                    headers[opts.header] = str(msg[arg_name])
                    del msg[arg_name]

        if self.operation not in ("POST", "PUT", "PATCH"):
            qs_map = {k: v for k, v in msg.items() if v is not None and k not in path_params}
            # Preprocess dict and list parameters for GET
            params_to_add = {}
            already_processed_params = []
            for query_param_name, query_param_value in qs_map.items():
                if isinstance(query_param_value, dict):
                    # Add parameters from the dict as separate parameters for example
                    # param = { "key1": "val1", "key2": "val2" } to param.key1=val1 and param.key2=val2
                    params_to_add = {**params_to_add, **self._encode_dict_for_get(query_param_name, query_param_value)}
                    already_processed_params.append(query_param_name)
            for param in already_processed_params:
                del qs_map[param]
            qs_map.update(params_to_add)
            # encode arguments in url
            if len(qs_map) > 0:
                url += "?" + parse.urlencode(qs_map, True)

            body = None
        else:
            body = msg

        return Request(url=url, method=self.operation, headers=headers, body=body)

    def _encode_dict_for_get(
        self, query_param_name: str, query_param_value: dict[str, Union[Any, list[Any]]]
    ) -> dict[str, str]:
        """Dicts are encoded in the following manner: param = {'ab': 1, 'cd': 2} to param.ab=1&param.cd=2"""
        sub_dict = {f"{query_param_name}.{key}": value for key, value in query_param_value.items()}
        return sub_dict

    @stable_api
    def get_openapi_parameter_type_for(self, param_name: str) -> Optional[openapi_model.ParameterType]:
        """
        Return the openapi ParameterType for the parameter with the given param_name or None when the parameter
        with the given name is not an OpenAPI parameter (but a RequestBodyParameter for example).
        """
        if param_name in self.arg_options and self.arg_options[param_name].header:
            return openapi_model.ParameterType.header
        elif self._path.has_path_variable(param_name):
            return openapi_model.ParameterType.path
        elif self.arguments_in_url():
            return openapi_model.ParameterType.query
        else:
            return None

    @typing.overload
    def is_pageable[T: types.SimpleTypes](self: "MethodProperties[list[T]]") -> typing.Literal[True]: ...

    @typing.overload
    def is_pageable(self: "MethodProperties[types.SinglePageTypes]") -> typing.Literal[False]: ...

    @typing.overload
    def is_pageable(self) -> bool: ...  # catch-all for unknown parameter types and non-list sequence types

    def is_pageable(self) -> bool:
        """
        Returns True iff this is a pageable method, i.e. if its return type is a list.
        """
        return self.return_type is list or typing.get_origin(self.return_type) is list


class UrlMethod:
    """
    This class holds the method definition together with the API (url, method) information

    :param properties: The properties of this method
    :param endpoint: The object on which this method is defined
    :param handler: The method to call on the endpoint
    :param method_name: The name of the method to call on the endpoint
    """

    def __init__(self, properties: MethodProperties, slice: "CallTarget", handler: HandlerType, method_name: str):
        self._properties = properties
        self._handler = handler
        self._slice = slice
        self._method_name = method_name

    @property
    def properties(self) -> MethodProperties:
        return self._properties

    @property
    def handler(self) -> HandlerType:
        return self._handler

    @property
    def endpoint(self) -> "CallTarget":
        return self._slice

    @property
    def method_name(self) -> str:
        return self._method_name

    @property
    def short_method_description(self) -> Optional[str]:
        """
        Return the first paragraph of the description present in the docstring of the method
        """
        return self._properties.get_short_method_description()

    @property
    def long_method_description(self) -> Optional[str]:
        """
        Return the full description present in the docstring of the method, excluding the first paragraph.
        """
        return self._properties.get_long_method_description()

    def get_operation(self) -> str:
        return self._properties.operation

    def get_path(self) -> str:
        """
        Returns the path part of the URL. Parameters in this path are templated using the <param> notation.
        """
        return self._properties.get_full_path()

    def get_openapi_path(self) -> str:
        """Returns the path with OpenAPI {var} notation."""
        return self._properties.get_openapi_path()


# Util functions
def attach_warnings(code: int, value: Optional[JsonType], warnings: Optional[list[str]]) -> tuple[int, JsonType]:
    if value is None:
        value = {}
    if warnings:
        meta = value.setdefault("metadata", {})
        warns = meta.setdefault("warnings", [])
        warns.extend(warnings)
    return code, value


def validate_api_limit(limit: int | None) -> int:
    """
    Return the limit to use for an API call: the given limit, or APILIMIT when it is None.

    :raises BadRequest: The limit is lower than 1 or higher than APILIMIT.
    """
    if limit is None:
        return const.APILIMIT
    if limit < 1:
        raise exceptions.BadRequest(f"limit parameter must be at least 1, got {limit}.")
    if limit > const.APILIMIT:
        raise exceptions.BadRequest(f"limit parameter can not exceed {const.APILIMIT}, got {limit}.")
    return limit


def gzipped_json(value: JsonType) -> tuple[bool, bytes]:
    json_bytes = util.to_json(value)
    if len(json_bytes) < web.GZipContentEncoding.MIN_LENGTH:
        return False, json_bytes

    gzip_value = io.BytesIO()
    gzip_file = gzip.GzipFile(mode="w", fileobj=gzip_value, compresslevel=web.GZipContentEncoding.GZIP_LEVEL)

    gzip_file.write(json_bytes)
    gzip_file.close()

    return True, gzip_value.getvalue()


def shorten(msg: str, max_len: int = 10) -> str:
    if len(msg) < max_len:
        return msg
    return msg[0 : max_len - 3] + "..."


@stable_api
class Result(Generic[R]):
    """
    A result of a method call
    """

    code: int
    """HTTP response code."""

    def __init__(
        self,
        code: int = 0,
        result: Optional[JsonType] = None,
        *,
        client: Optional["RESTClient"] = None,
        method_properties: Optional[MethodProperties[R]] = None,
        environment: Optional[str] = None,
    ) -> None:
        """
        :param code: HTTP response code.
        :param result: HTTP response as a dictionary.
        :param client: A client that can perform HTTP requests.
        :param method_properties: The MethodProperties of the method called initially to produce this result.
        :param environment: The environment in which the initial call was performed, if any.
        """
        self._result = result
        self.code = code
        self._client: Optional["RESTClient"] = client

        self._callback: Optional[Callable[["Result[R]"], None]] = None
        self._method_properties: Optional[MethodProperties[R]] = method_properties
        self._environment = environment

    @property
    def method_properties(self) -> MethodProperties[R]:
        if self._method_properties is None:
            raise Exception(
                "This Result object does not support paging. Make sure you "
                "set the client and method_properties parameters when constructing "
                "a Result object manually (e.g. outside of a regular API call)."
            )
        return self._method_properties

    @method_properties.setter
    def method_properties(self, value: MethodProperties[R]) -> None:
        self._method_properties = value

    def get_result(self) -> Optional[JsonType]:
        """
        Only when the result is marked as available the result can be returned
        """
        if self.available():
            return self._result
        raise Exception("The result is not yet available")

    @property
    def result(self) -> Optional[JsonType]:
        return self.get_result()

    @result.setter
    def set_result(self, value: Optional[JsonType]) -> None:
        if not self.available():
            self._result = value
            if self._callback:
                self._callback(self)

    def available(self) -> bool:
        return self._result is not None or self.code > 0

    def wait(self, timeout: int = 60) -> None:
        """
        Wait for the result to become available
        """
        count: float = 0
        while count < timeout:
            time.sleep(0.1)
            count += 0.1

    def callback(self, fnc: Callable[["Result[R]"], None]) -> None:
        """
        Set a callback function that is to be called when the result is ready.
        """
        self._callback = fnc

    def value(self) -> R:
        """
        Returns the value wrapped in this result, parsed as the method's return type. Only works for typed methods.
        If paged, returns only the values for the page represented by this result. To get all results, see
        :meth:`inmanta.protocol.common.PageableResult.all`.

        Converts return codes to http exceptions where applicable.

        :raises BaseHttpException: when return code is not 200
        """
        if self.code != 200:
            exc_mapping: Mapping[int, type[exceptions.BaseHttpException]] = {
                400: exceptions.BadRequest,
                401: exceptions.UnauthorizedException,
                403: exceptions.Forbidden,
                404: exceptions.NotFound,
                409: exceptions.Conflict,
                500: exceptions.ServerError,
                503: exceptions.ShutdownInProgress,
            }
            exception: type[exceptions.BaseHttpException] = exc_mapping.get(self.code, exceptions.ServerError)

            raise (
                exception(message=self.result.get("message", None), details=self.result.get("error_details", None))
                if self.result is not None
                else exception()
            )

        warnings: Optional[object] = self.result.get("metadata", {}).get("warnings", None) if self.result is not None else None
        if warnings is not None:
            if not isinstance(warnings, list):
                raise exceptions.BadRequest("Invalid warnings metadata attached to method response.")
            for warning in warnings:
                if not isinstance(warning, str):
                    raise exceptions.BadRequest("Invalid warnings metadata attached to method response.")
                LOGGER.warning(warning)

        if self.method_properties.return_type is type(None):
            return None

        # typed methods always require an envelope key
        if self.result is None or self.method_properties.envelope_key not in self.result:
            raise exceptions.BadRequest("No data was provided in the body. Make sure to only use typed methods.")

        try:
            ta = self.method_properties.return_type_adapter
        except InvalidMethodDefinition:
            raise exceptions.BadRequest("Typed client can only be used with typed methods.")

        return ta.validate_python(self.result[self.method_properties.envelope_key])

    @typing.overload
    def pageable[V: types.SimpleTypes](self: "Result[list[V]]") -> "PageableResult[V]": ...

    @typing.overload
    def pageable(self: "Result[types.SinglePageTypes]") -> typing.NoReturn: ...

    @typing.overload
    def pageable(self) -> object: ...  # catch-all for unknown parameter types and non-list sequence types

    def pageable(self) -> object:
        """
        Converts this result to a pageable result, if the result type is pageable.

        Internal method.
        """
        if not self.method_properties.is_pageable():
            raise Exception(f"This result object for type {self.method_properties.return_type} is not pageable")
        return PageableResult(
            self.code,
            self._result,
            client=self._client,
            # type ignore because it can't be statically proven that method properties has the appropriate type
            method_properties=self._method_properties,  # type: ignore
            environment=self._environment,
        )


@stable_api
class PageableResult(Result[list[V]], Generic[V]):
    """
    Result for a list value, that offers methods for paging.
    """

    async def all(self) -> AsyncIterator[V]:
        """
        Returns an async iterator over all values returned by this call. Follows paging links if there are any.
        Values are processed and validated as in ``value()``, i.e. iterates over the value as returned by the API method,
        without wrapping in a ``Result`` object. If there are pages, simply chains results from multiple pages after each other.
        """
        page: "PageableResult[V]"
        async for page in self._pages():
            unwrapped: Sequence[V] = page.value()
            for item in unwrapped:
                yield item

    def all_sync(self, *, timeout: int = 120, ioloop: Optional[asyncio.AbstractEventLoop] = None) -> Iterator[V]:
        """
        Returns an iterator over all values returned by this call. For detailed behavior, see ``all()``.

        In an async context, call ``all()`` instead.

        :param timeout: The number of seconds to wait on each API call.
        """
        page: "PageableResult[V]"
        async_pages: AsyncIterator["PageableResult[V]"] = self._pages()

        while True:
            try:
                page = util.wait_sync(anext(async_pages), timeout=timeout, ioloop=ioloop)
            except StopAsyncIteration:
                return
            except TimeoutError:
                raise ConnectionRefusedError()
            yield from page.value()

    async def _pages(self) -> AsyncIterator["PageableResult[V]"]:
        """
        Returns an async iterator over pages, starting from this one.
        """
        result: Optional["PageableResult[V]"] = self
        while result is not None:
            yield result
            result = await result.next_page()

    async def next_page(self) -> Optional["PageableResult[V]"]:
        if self._client is None:
            raise Exception(
                "The next_page() method cannot be called on this Result object. Make sure you "
                "set the client and method_properties parameters when constructing "
                "a Result object manually (e.g. outside of a regular API call)."
            )

        if not self.result:
            return None

        next_link_url = self.result.get("links", {}).get("next")
        if not next_link_url:
            return None

        headers = {const.INMANTA_MT_HEADER: self._environment} if self._environment else {}
        request = Request(url=next_link_url, method="GET", headers=headers, body=None)
        result: Result[list[V]] = await self._client.execute_request(request, self.method_properties)

        return result.pageable()


class ClientCall(Awaitable[Result[R]]):
    """
    A client method call, pending a result. Can be awaited to get a Result, and offers helper methods to access the value
    wrapped in that result so that helper methods can be simply chained on the client method call, rather than to have to nest
    awaits.

    This is a stateful, intermediate object, and it is not meant to be stored for calling multiple methods on it.
    """

    def __init__(self, result: Awaitable[Result[R]]) -> None:
        self._first_result: Awaitable[Result[R]] = result

    @typing.overload
    @staticmethod
    def create[V: types.SimpleTypes](
        result: Awaitable[Result[list[V]]], *, properties: MethodProperties[list[V]]
    ) -> "PageableClientCall[V]": ...

    @typing.overload
    @staticmethod
    def create[T: types.ReturnTypes](result: Awaitable[Result[T]], *, properties: MethodProperties[T]) -> "ClientCall[T]": ...

    @staticmethod
    def create[T: types.ReturnTypes](result: Awaitable[Result[T]], *, properties: MethodProperties[T]) -> "ClientCall[T]":
        """
        Creates a ClientCall object from a result awaitable. Determines whether to create a plain or a pageable client call
        instance based on the associated method properties object.
        """
        return PageableClientCall(result) if properties.is_pageable() else ClientCall(result)  # type: ignore

    async def value(self) -> R:
        """
        Returns the value wrapped in this result, parsed as the method's return type. Only works for typed methods.
        If paged, returns only the values for the page represented by this result. To get all results, see `all()`.

        Converts return codes to http exceptions where applicable.

        :raises BaseHttpException: when return code is not 200
        """
        return (await self).value()

    def sync(self, *, timeout: int = 120, ioloop: Optional[asyncio.AbstractEventLoop] = None) -> Result[R]:
        """
        Returns a result in a synchronous context. Must not be called from an async context.
        """
        try:
            return util.wait_sync(self, timeout=timeout, ioloop=ioloop)
        except TimeoutError:
            raise ConnectionRefusedError()

    def __await__(self) -> types.AsyncioGenerator[Result[R]]:
        return self._first_result.__await__()


class PageableClientCall(ClientCall[list[V]], Awaitable[PageableResult[V]]):
    """
    A client method call for a pageable result.
    """

    def __await__(self) -> types.AsyncioGenerator[PageableResult[V]]:
        async def wrap_pageable() -> PageableResult[V]:
            result: Result[list[V]] = await self._first_result
            return result.pageable()

        return wrap_pageable().__await__()

    def sync(self, *, timeout: int = 120, ioloop: Optional[asyncio.AbstractEventLoop] = None) -> PageableResult[V]:
        try:
            awaitable: Awaitable[PageableResult[V]] = self  # type: ignore
            return util.wait_sync(awaitable, timeout=timeout, ioloop=ioloop)
        except TimeoutError:
            raise ConnectionRefusedError()

    async def all(self) -> AsyncIterator[V]:
        """
        Returns an async iterator over all values returned by this call. Follows paging links if there are any.
        Values are processed and validated as in `value()`, i.e. iterates over the value as returned by the API method,
        without wrapping in a `Result` object. If there are pages, simply chains results from multiple pages after each other.
        """
        async for v in (await self).all():
            yield v

    def all_sync(self, *, timeout: int = 120, ioloop: Optional[asyncio.AbstractEventLoop] = None) -> Iterator[V]:
        """
        Returns an iterator over all values returned by this call. For detailed behavior, see `all()`.

        In an async context, call `all()` instead.

        :param timeout: The number of seconds to wait on each API call.
        """
        yield from self.sync(timeout=timeout, ioloop=ioloop).all_sync(timeout=timeout, ioloop=ioloop)


class AnnotatedHandler(Protocol):
    """Structural type for callables decorated with inmanta.protocol.decorators.handle.

    The handle decorator attaches the __protocol_method__, __protocol_mapping__ and
    __api_version__ attributes to the wrapped (async) function. This Protocol describes that
    augmented shape — and matches inmanta.types.HandlerType for the call signature — so
    call-site type checks don't have to fall back to Callable[..., Any].
    """

    __protocol_method__: Callable[..., object]
    __protocol_mapping__: dict[str, str]
    __api_version__: int | None

    def __call__(self, *args: object, **kwargs: object) -> types.AsyncioCoroutine[types.Apireturn]: ...


class CallTarget:
    """
    A baseclass for all classes that are target for protocol calls / methods
    """

    _op_mapping_cache: dict[str, dict[str, "UrlMethod"]]

    def _get_endpoint_metadata(self) -> dict[str, list[tuple[str, AnnotatedHandler]]]:
        total_dict = {
            method_name: method
            for method_name, method in inspect.getmembers(self)
            if callable(method) and method_name[0] != "_"
        }

        methods: dict[str, list[tuple[str, AnnotatedHandler]]] = defaultdict(list)
        for name, attr in total_dict.items():
            if hasattr(attr, "__protocol_method__"):
                methods[attr.__protocol_method__.__name__].append((name, attr))

        return methods

    def _build_op_mapping(self) -> dict[str, dict[str, UrlMethod]]:
        """
        Build a mapping between urls, ops and methods.

        This is called once and cached by get_op_mapping(). The mapping is stable after
        initialization because handler annotations and MethodProperties are set at import time.
        """
        url_map: dict[str, dict[str, UrlMethod]] = defaultdict(dict)

        # Loop over all methods in this class that have a handler annotation. The handler annotation refers to a method
        # definition. This method definition defines how the handler is invoked.
        for method, handler_list in self._get_endpoint_metadata().items():
            for method_handlers in handler_list:
                # Go over all method annotation on the method associated with the handler
                for properties in MethodProperties.methods[method]:
                    url = properties.get_listen_url()

                    handler = method_handlers[1]
                    # Associate the method with the handler if:
                    # - the handler does not specific a method version
                    # - the handler specifies a method version and the method version matches the method properties
                    if handler.__api_version__ is None or properties.api_version == handler.__api_version__:
                        # there can only be one
                        if url in url_map and properties.operation in url_map[url]:
                            raise Exception(f"A handler is already registered for {properties.operation} {url}. ")

                        url_map[url][properties.operation] = UrlMethod(properties, self, handler, method_handlers[0])
        return url_map

    def get_op_mapping(self) -> dict[str, dict[str, UrlMethod]]:
        """
        Get the mapping between urls, ops and methods. The result is cached after the first call.
        """
        # Use AttributeError-based caching instead of __init__ to avoid adding an __init__ to this
        # mixin class. CallTarget is used in diamond inheritance hierarchies (ServerSlice,
        # SessionEndpoint) where adding __init__ would require verifying cooperative super().__init__()
        # calls in all subclasses.
        try:
            return self._op_mapping_cache
        except AttributeError:
            pass
        cache: dict[str, dict[str, UrlMethod]] = self._build_op_mapping()
        self._op_mapping_cache = cache
        return cache


def typed_process_response(method_properties: MethodProperties, response: Result) -> types.ReturnTypes:
    """Convert the response into a proper type and restore exception if any"""

    def _raise_exception(exception_class: type[exceptions.BaseHttpException], result: Optional[types.JsonType]) -> None:
        """Raise an exception based on the provided status"""
        if result is None:
            raise exception_class()

        message = result.get("message", None)
        details = result.get("error_details", None)

        raise exception_class(message=message, details=details)

    match response.code:
        case 200:
            # typed methods always require an envelope key
            if response.result is None or method_properties.envelope_key not in response.result:
                raise exceptions.BadRequest("No data was provided in the body. Make sure to only use typed methods.")

            if method_properties.return_type is None:
                return None

            try:
                ta = method_properties.return_type_adapter
            except InvalidMethodDefinition:
                raise exceptions.BadRequest("Typed client can only be used with typed methods.")

            return ta.validate_python(response.result[method_properties.envelope_key])

        case 400:
            _raise_exception(exceptions.BadRequest, response.result)

        case 401:
            _raise_exception(exceptions.UnauthorizedException, response.result)

        case 403:
            _raise_exception(exceptions.Forbidden, response.result)

        case 404:
            _raise_exception(exceptions.NotFound, response.result)

        case 409:
            _raise_exception(exceptions.Conflict, response.result)

        case 500:
            _raise_exception(exceptions.ServerError, response.result)

        case 503:
            _raise_exception(exceptions.ShutdownInProgress, response.result)

        case _:
            _raise_exception(exceptions.ServerError, response.result)

    # make mypy happy, it cannot deduce that all the cases will always raise an exception
    return None
