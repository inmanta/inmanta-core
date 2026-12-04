# Intended module structure to prevent import loops

* Status: proposed
* Deciders: [wouter, bart]
* Date: 2026-12-04

Technical Story: https://github.com/inmanta/inmanta-core/pull/8466, applied in the stack of pull requests starting at
https://github.com/inmanta/inmanta-core/pull/10702

## Context and Problem Statement

Our imports have become quite tangled, where every import imports most of the rest of the code.
This is inefficient, it leads to import loops and it makes the code hard to reason about.

The most visible symptom: every compile loaded the database access layer, the server and the scheduler, although it
uses none of them. A single import at module scope anywhere in the reachable graph is enough to cause that. In most
cases the import that did it was not a stray one, but the `__init__` of a package: `from pkg.light_module import X`
executes `pkg/__init__.py` first, so everything that wants any submodule pays for a heavy package `__init__`.

Which rules do we follow so that a module only imports what its responsibility requires?

## Considered Options

1. No structural rules: break each import loop where it shows up, with an import inside a function
2. General import rules, based on the responsibility of each module

## Decision Outcome

Chosen option: "General import rules", because the first option only moves the cost and hides the structure. An import
inside a function is paid on every call, and it removes the loop without removing the dependency that caused it.

### The rules

1. A module has a clear, documented responsibility. Its knowledge about the world around it follows from that
   responsibility, and that drives which other modules it imports.
2. Keep `__init__` light, as it is always executed when a submodule is imported. A package `__init__` does not import
   its own heavy submodules to re-export their names.
3. A package can offer interface modules, which contain what other packages consume: superclasses, exceptions,
   interface types, data types. An interface module imports as little as possible and never imports a non-interface
   module.
4. Packages roughly form a tree. Only a composing module imports the non-interface modules of the packages it composes.
   A composing interface module only imports the interface modules of what it composes.
5. Imports that are only needed for typing go under `if TYPE_CHECKING:` and can import what they want.

### Interface modules we have

* `inmanta.types`: the basic types every layer shares, such as `ResourceIdStr`, `JsonType` and the pydantic `BaseModel`.
* `inmanta.dto`: the data transfer objects of the API, one module per topic (`inmanta.dto.agent`,
  `inmanta.dto.resource`, ...). Its `__init__` is empty. A DTO never imports the database access layer: the conversion
  between a database record and a DTO lives with the record.
* `inmanta.agent.executor`: the interface of the executor framework.

A new interface module is named after what it holds, not `<package>_interface` or `<package>_api`. The interface can
live in the package `__init__` as long as it stays light. It moves to its own module when it grows.

### Imports inside a function

An import inside a function is the exception. It costs about 200 ns per call when the module is already loaded, against
10 ns for using a name that was imported at module scope.

* Fine when the function does real work (an API call, a database query) or is rare (a subcommand of the CLI).
* Not fine in a loop body or in anything that runs per resource during a deploy.
* Pointless when the function runs on every invocation: that moves the same work from import time to run time.
* It gets a comment that says which import chain it keeps off which path.

Prefer fixing the structure. When a package `__init__` is the cause, make the `__init__` light instead of deferring
the imports of its users.

### Importing a name or its module

Import the name (`from inmanta.dto.resource import Resource`) by default. Import the module and qualify the name when
the module name gives context that the name lacks at the point of use, for example when a DTO and a database record
share a name. We do not use partially qualified names such as `dto.agent.Agent`: alias the module instead
(`from inmanta.dto import agent as dto_agent`).

### Moving a name

* A name that modules or extensions outside this repository can use keeps working from its old location through a
  re-export. The old location is deprecated and removed in the next major release.
* A name that is only used inside this repository and our own extensions moves without a re-export. The extensions are
  updated first.

### Enforcement

`tests/test_compile_path_imports.py` imports the CLI entry point in a subprocess and fails when the database access
layer, the server, the scheduler, strawberry or cookiecutter is loaded. A package that is taken off the compile path is
added to that test.

### Positive Consequences

* Importing the CLI entry point went from 1686 to 1470 loaded modules and from 767 to 542 ms. A compile no longer loads
  the database access layer.
* Fewer import loops, and the remaining ones point at a structural problem instead of asking for another deferred
  import.

### Negative Consequences

* The rules are guidance, not exact: apart from the compile path test, review has to enforce them.
* Existing code does not follow them everywhere yet. Known cases: `inmanta/protocol/__init__.py` re-exports `methods`
  and `methods_v2`, which makes every protocol submodule expensive to import, and `inmanta.logging` imports the policy
  engine of the protocol layer.
* Moving names to interface modules leaves deprecated import locations to clean up.

## Pros and Cons of the Options

### No structural rules

Each import loop is broken where it shows up, by moving one of the imports into the function that uses it.

* Good, because each fix is small and local
* Bad, because the dependency stays, it only becomes invisible
* Bad, because the import cost moves to run time, on every call
* Bad, because nothing stops the next module scope import from putting everything back

### General import rules

e.g. consider the `inmanta.agent.executor` and `inmanta.deploy` packages and the new agent

- `inmanta.agent.executor` is the interface module for the executor framework
- `inmanta.deploy` is the package containing the scheduler (it has no external interface module)
- `inmanta.deploy.scheduler` imports `inmanta.agent.executor`
- `inmanta.agent.agent_new` imports both the interface and the concrete implementations of both executor and deploy
  (top level)
- `inmanta.deploy.scheduler` doesn't import the non-interface parts of the executor framework because it never
  constructs executors (it is constructed with a reference to an executor manager, which serves as a factory)
- `inmanta.agent.executor` doesn't know about deploy at all

* Good, because it offers guidance
* Good, because it reduces loops
* Good, because a light package `__init__` makes every user of the package cheaper at once
* Bad, because not super exact
