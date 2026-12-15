"""
Copyright 2020 Inmanta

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

import importlib
import logging
import warnings
from collections.abc import Callable, Mapping
from enum import Enum
from typing import Optional, TextIO, Union


class InmantaWarning(Warning):
    """
    Base class for Inmanta Warnings.
    Those warnings won't contain the python trace and are intended to be shown to end users.
    """

    def __init__(self, *args: object):
        Warning.__init__(self, *args)


REGEX_INMANTA_MODULE: str = r"^(inmanta|inmanta\..*|inmanta_.*)$"


class WarningBehaviour(Enum):
    WARN = "default"
    IGNORE = "ignore"
    ERROR = "error"


class WarningRule:
    """
    A single rule for warning handling. Describes the desired behaviour when an error occurs.

    :param module: A regex that must match the name of the module generating the warning.
    """

    def __init__(self, action: WarningBehaviour, module: Optional[str] = None) -> None:
        self.action: WarningBehaviour = action
        self.module: Optional[str] = module

    def apply(self) -> None:
        if self.module is not None:
            warnings.filterwarnings(self.action.value, module=self.module)
        else:
            warnings.filterwarnings(self.action.value)


class WarningOption:
    """
    An option to manage warnings. Consists of a name and a range of possible values, each tied to a warning rule.
    For example, applying
    WarningOption(
        "disable-inmanta-warnings",
        {True: WarningRule(WarningBehaviour.IGNORE, module=REGEX_INMANTA_MODULE)}
    )
    would add a rule to ignore Inmanta warnings but leave other warning's behaviour as is.
    """

    def __init__(self, name: str, options: dict[Union[str, bool], WarningRule]) -> None:
        self.name: str = name
        self.options: dict[Union[str, bool], WarningRule] = options

    def apply(self, option: Union[str, bool]) -> None:
        """
        Apply the warning rule tied to the given option.
        """
        if option not in self.options:
            raise Exception(f"Illegal option {option} for {self.name}")
        rule: WarningRule = self.options[option]
        rule.apply()


class WarningsManager:
    """
    Manages warning behaviour guided by a config file.
    """

    # List of warning options with a rule tied to each possible option value.
    # Options are applied left to right so general options should come before specific ones.
    options: list[WarningOption] = [
        WarningOption(
            "default",
            {
                "warn": WarningRule(WarningBehaviour.WARN, module=REGEX_INMANTA_MODULE),
                "ignore": WarningRule(WarningBehaviour.IGNORE, module=REGEX_INMANTA_MODULE),
                "error": WarningRule(WarningBehaviour.ERROR, module=REGEX_INMANTA_MODULE),
            },
        ),
    ]

    @classmethod
    def apply_config(cls, config: Optional[Mapping[str, Union[str, bool]]]) -> None:
        """
        Sets all known options based on values in config.
        """
        cls._apply_default()
        if config is None:
            return
        # apply all options, given the corresponding values in the config
        for option in cls.options:
            try:
                value: Union[str, bool] = config[option.name]
                option.apply(value)
            except KeyError:
                pass

    @classmethod
    def _apply_default(cls) -> None:
        """
        Applies the default warning behaviour.
        """
        # Control how warnings are shown
        warnings.showwarning = cls._showwarning
        # Ignore all external warnings.
        warnings.filterwarnings(WarningBehaviour.IGNORE.value)
        # Warn all Inmanta-related warnings by default. Behaviour can be controlled using the --warnings argument on the CLI.
        warnings.filterwarnings(WarningBehaviour.WARN.value, module=REGEX_INMANTA_MODULE)

    @classmethod
    def _showwarning(
        cls,
        message: Union[str, Warning],
        category: type[Warning],
        filename: str,
        lineno: int,
        file: Optional[TextIO] = None,
        line: Optional[str] = None,
    ) -> None:
        """
        Shows a warning.

        :param message: The warning to show.
        :param category: The type of the warning.
        :param filename: Required for compatibility but will be ignored.
        :param lineno: Required for compatibility but will be ignored.
        :param file: The file to write the warning to. Defaults to stderr.
        :param line: Required for compatibility but will be ignored.
        """
        # implementation based on warnings._showwarnmsg_impl and logging._showwarning
        if issubclass(category, InmantaWarning):
            text = f"{category.__name__}: {message}"
            logger = logging.getLogger("inmanta.warnings")
        else:
            text: str = warnings.formatwarning(
                # ignore type check because warnings.formatwarning accepts Warning instance but it's type definition doesn't
                message,  # type: ignore
                category,
                filename,
                lineno,
                line,
            )
            logger: logging.Logger = logging.getLogger("py.warnings")

        if file is not None:
            try:
                # This code path is currently not used in our code base
                file.write(f"{text}\n")
            except OSError:
                pass
        else:
            logger.warning("%s", text)


def warn(*args, **kwargs) -> None:
    """
    A method that proxies call to `warnings.warn()`. This method is used by the test suite
    to be able to log warnings from a module that is part of an Inmanta package. Warnings
    created from the test suite would be considered a warnings from a third-party library.
    """
    warnings.warn(*args, **kwargs)


def deprecated_import_location(
    module: str, moved: Mapping[str, str], *, moved_module: Optional[str] = None
) -> Callable[[str], object]:
    """
    Returns the __getattr__ of a module that names moved away from. It resolves a moved name from its new module
    and raises a DeprecationWarning that points at the import.

    :param module: The name of the module the names moved away from.
    :param moved: Maps each moved name to the module that defines it now.
    :param moved_module: The module that defines every public name not in moved, when the whole module moved.
    """

    def module_getattr(name: str) -> object:
        new_module: Optional[str] = moved.get(name, None if name.startswith("_") else moved_module)
        if new_module is None or not hasattr(importlib.import_module(new_module), name):
            raise AttributeError(f"module {module!r} has no attribute {name!r}")
        warnings.warn(
            f"Importing {name} from {module} is deprecated and will stop working in the next major version:"
            f" import it from {new_module}.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return getattr(importlib.import_module(new_module), name)

    return module_getattr


def deprecated_module_attribute(module: str, deprecated: Mapping[str, tuple[object, str]]) -> Callable[[str], object]:
    """
    Returns the __getattr__ of a module with deprecated names. It resolves a deprecated name and raises a
    DeprecationWarning that points at its use.

    :param module: The name of the module that holds the deprecated names.
    :param deprecated: Maps each deprecated name to its value and to the name of its replacement.
    """

    def module_getattr(name: str) -> object:
        if name not in deprecated:
            raise AttributeError(f"module {module!r} has no attribute {name!r}")
        value, replacement = deprecated[name]
        warnings.warn(
            f"{module}.{name} is deprecated and will be removed in the next major version: use {replacement} instead.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return value

    return module_getattr


def warn_deprecated_parameter(function: str, parameter: str, replacement: Optional[str] = None) -> None:
    """
    Raises a DeprecationWarning for a deprecated parameter, that points at the caller of the function that calls this.

    :param function: The name of the function or class that takes the parameter.
    :param parameter: The name of the deprecated parameter.
    :param replacement: The parameter to use instead. The warning says the parameter is ignored when there is none.
    """
    warnings.warn(
        f"The {parameter} parameter of {function} is deprecated and will be removed in the next major version: "
        + (f"use {replacement} instead." if replacement is not None else "it is ignored."),
        category=DeprecationWarning,
        stacklevel=3,
    )
