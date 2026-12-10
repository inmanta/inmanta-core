# Inmanta DSL Parser

This directory contains the parser for the Inmanta DSL (Domain Specific Language).

## Overview

The parser converts `.cf` (Inmanta configuration) source files into an AST (Abstract Syntax
Tree) of statement objects that the compiler then normalizes and executes.

## Files

| File                  | Description                                                                |
| --------------------- | -------------------------------------------------------------------------- |
| `dispatch.py`         | Selects the backend (`INMANTA_PARSER`) and re-exports its API              |
| `inmanta.lark`        | Lark grammar definition for the Inmanta DSL                                |
| `lark_parser.py`      | Lark backend: parser and transformer                                       |
| `plyInmantaParser.py` | PLY backend: parser (default)                                              |
| `plyInmantaLex.py`    | PLY backend: lexer                                                         |
| `keywords.py`         | Canonical list of reserved keywords, shared by both backends               |
| `strings.py`          | String literal and f-string helpers, shared by both backends               |
| `cache.py`            | Per-file AST cache manager (`CacheManager`)                                |
| `pickle.py`           | Custom pickler/unpickler for AST objects (handles `Namespace` replacement) |

## Architecture

### Backend selection

Two parser backends exist side by side: PLY (the default) and Lark. The `INMANTA_PARSER`
environment variable (`ply` or `lark`) selects one at import time. All consumers import from
`dispatch.py`, never from a backend module directly.

**Entry point**: `dispatch.parse(namespace, filename, content)` returns a list of `Statement`
AST nodes.

### Lark backend

The Lark backend uses [Lark](https://lark-parser.readthedocs.io/)'s LALR(1) parser with a
contextual lexer. The LALR tables are built once per process.

**Grammar**: `inmanta.lark` defines the full Inmanta DSL grammar. Key design decisions:

- **Keyword terminals use regex with negative lookahead** (`/in(?![a-zA-Z0-9_-])/`). Inmanta
  identifiers can contain hyphens, so `"in"` as a plain string literal would incorrectly match
  the prefix of identifiers like `int_value` or `index`. The `(?![a-zA-Z0-9_-])` lookahead
  prevents this.

- **Named operator terminals** (`MUL_OP`, `MOD_OP`, `DIVISION_OP`, etc.). Anonymous inline
  string literals (`"*"`, `"%"`) are filtered from Lark transformer items, but we need the
  token present in the transformer to build the correct binary operator. Named terminals are
  retained.

- **`stmt_list` reversal**: The PLY grammar rule `stmt_list : statement stmt_list` is
  right-recursive and produces statements in **reverse** source order (the first statement in
  source ends up last in the list). The Lark transformer mirrors this with
  `list(reversed(items))` to preserve execution ordering semantics that the compiler relies on.

- **`map_lookup` for bracket access on attributes**: Expressions like `t.a["key"]` are parsed
  as `map_lookup`, not `index_lookup`. The grammar has an explicit `attr_ref "[" operand "]"`
  alternative in `map_lookup` to handle this.

- **Filtered keyword terminals**: Keyword terminals that carry no information are named with a
  `_` prefix (e.g. `_TYPEDEF`, `_AS`, `_END`) so Lark leaves them out of the transformer
  arguments. `FOR` and `IF` are kept because their token is the source position of the
  enclosing statement.

- **Transparent rules**: Intermediate rules are marked `?` (e.g. `?statement`, `?operand`,
  `?relation`) so Lark inlines a single child instead of creating a tree node for it.

**Transformer**: `InmantaTransformer` (in `lark_parser.py`) is a Lark `Transformer` subclass
that builds the AST statements. It is embedded in the parser (`Lark(..., transformer=...)`): Lark
calls the method of a rule when the LALR parser reduces it, so no parse tree is built and there is
no tree traversal, and so no limit on nesting depth. The one transformer instance holds the file
and namespace of the parse in progress, so parses are serialized with a lock. It is decorated with
`@v_args(inline=True)`, so
every rule callback receives its children as individual, typed positional arguments. Source
positions come from the tokens (`token.line`, `token.column`), as in the PLY backend.

## Error Handling

Parse errors from Lark (`UnexpectedToken`, `UnexpectedCharacters`, `UnexpectedEOF`) are
converted to `ParserException` by `_convert_lark_error`. This function inspects Lark's parser
state (via `UnexpectedToken.state.value_stack`) to produce error messages that match the PLY
parser's output:

- **Reserved keyword used as identifier** (`index = ""`): detects a keyword token on top of
  the value stack and reports "invalid identifier, `<kw>` is a reserved keyword".

- **Lowercase entity name in `extends`** (`entity Test extends test:`): detects the pattern
  `EXTENDS ... ns_ref COLON` on the value stack and reports "Invalid identifier: Entity names
  must start with a capital".

## Caching

**Grammar cache** (`lark_parser.py`): Lark caches the LALR tables in `lark_grammar.cache`, next to
`lark_parser.py`, or in the project's `.cfcache/` when the module directory is not writable. Lark
rebuilds the tables when the grammar, the parser options, the Lark version or the Python version
changed. Loading the tables takes 5 ms instead of the 70 ms to build them, and tables loaded from
the cache parse about 6% faster: their symbol names are plain `str`, while freshly built tables use
Lark `Token`s, whose Python-level `__eq__` runs on every parse-table lookup.

**Per-file AST cache** (`cache.py` / `pickle.py`): Each `.cf` file's parsed AST statements are
cached in `.cfcache/` as versioned `.cfc` files. On subsequent compilations, `CacheManager.un_cache`
checks if the cached file exists and its source file hasn't been modified (mtime comparison). Cache
hits skip parsing entirely. `ASTPickler` uses a `dispatch_table` (C-level type dispatch) to replace
`Namespace` objects with their fully-qualified name during pickling; `ASTUnpickler` restores them
from the namespace it is loading into, published on a context variable for the duration of `load()`. The cache is controlled by the `compiler.cache` config option and can
be disabled with `--no-cache`.

## Performance

Parse time without the AST cache, for every `.cf` file of `inmanta-module-connect` with all vendor
extras installed (25928 files, 179 MB, mostly generated yang modules):

| Backend | Time    | vs PLY |
| ------- | ------: | -----: |
| PLY     | 54.2 s  |  1.00x |
| Lark    | 84.6 s  |  1.56x |

Python 3.14, AMD Ryzen 9 9950X, median of 3 rounds.

With a warm AST cache neither backend parses: the cached statements are loaded instead.

## Why Lark?

The PLY parser had several limitations:

1. **Maintenance**: PLY is no longer actively maintained.

2. **Grammar readability**: Lark's grammar syntax is more readable and closer to standard BNF,
   making it easier to reason about and modify.

3. **Python ecosystem**: Lark is a pure-Python library with active maintenance and good
   documentation.
