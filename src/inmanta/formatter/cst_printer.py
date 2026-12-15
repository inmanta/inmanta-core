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

import os
from collections.abc import Sequence

from lark import Lark, Token, Tree

from inmanta.formatter.comments import Comment, CommentMap, FmtOffRegions
from inmanta.formatter.config import FormatConfig

# Build a formatter-specific parser with keep_all_tokens=True so that anonymous
# punctuation tokens ("(", ")", "=", ":", etc.) and underscore-prefixed keyword
# tokens (_END, _EXTENDS, etc.) are preserved in the parse tree.
FORMATTER_DIR = os.path.dirname(os.path.abspath(__file__))
PARSER_DIR = os.path.join(os.path.dirname(FORMATTER_DIR), "parser")

with open(os.path.join(PARSER_DIR, "inmanta.lark"), "r", encoding="utf-8") as f:
    GRAMMAR = f.read()

cached_parser: Lark | None = None


def get_parser() -> Lark:
    global cached_parser
    if cached_parser is None:
        cached_parser = Lark(GRAMMAR, parser="lalr", keep_all_tokens=True, maybe_placeholders=False)
    return cached_parser


def parse_to_cst(source: str) -> Tree[Token]:
    """Parse Inmanta source to a concrete syntax tree (all tokens preserved)."""
    return get_parser().parse(source)


class CSTPrinter:
    """Formats an Inmanta .cf file from its Lark parse tree (CST)."""

    def __init__(
        self,
        source: str,
        comment_map: CommentMap,
        config: FormatConfig,
        fmt_regions: FmtOffRegions | None = None,
    ) -> None:
        self.source = source
        self.source_lines = source.splitlines(keepends=True)
        self.comments = comment_map
        self.config = config
        self.fmt_regions = fmt_regions or FmtOffRegions()
        self.indent = 0
        self.lines: list[str] = []

    def format(self, tree: Tree[Token]) -> str:
        """Format the entire file from the ``start`` tree node."""
        self.format_start(tree)
        # Emit any comments not yet consumed (e.g., at end of file)
        for c in self.comments.get_remaining():
            self.emit(c.text)
        return self.finalize()

    # Output helpers

    def finalize(self) -> str:
        while self.lines and self.lines[-1] == "":
            self.lines.pop()
        if not self.lines:
            return ""
        return "\n".join(self.lines) + "\n"

    def emit(self, text: str) -> None:
        prefix = " " * (self.indent * self.config.indent_width)
        if "\n" not in text:
            self.lines.append(prefix + text if text else "")
        else:
            # Multi-line text from expanded expressions: first line gets the prefix,
            # subsequent lines already carry absolute indentation from the expander.
            parts = text.split("\n")
            self.lines.append(prefix + parts[0])
            for part in parts[1:]:
                self.lines.append(part)

    def line_width(self, text: str) -> int:
        """Compute the full width of a line including current indentation."""
        return self.indent * self.config.indent_width + len(text)

    def emit_blank(self) -> None:
        self.lines.append("")

    def emit_verbatim(self, start_line: int, end_line: int) -> None:
        """Emit original source lines verbatim (for ``# fmt: off`` regions).

        *start_line* and *end_line* are 1-based inclusive line numbers.
        """
        for i in range(start_line - 1, min(end_line, len(self.source_lines))):
            self.lines.append(self.source_lines[i].rstrip("\n"))
        # Consume all comments in this range so they don't get re-emitted
        self.consume_range(start_line, end_line)

    def is_fmt_off(self, node: Tree[Token] | Token) -> bool:
        """Check if a node falls within a ``# fmt: off`` region or has ``# fmt: skip``."""
        first = self.first_line(node)
        last = self.last_line(node)
        if first and self.fmt_regions.is_off(first):
            return True
        if first and last and self.fmt_regions.is_off_range(first, last):
            return True
        return False

    # Source position helpers

    @staticmethod
    def first_line(node: Tree[Token] | Token) -> int:
        if isinstance(node, Token):
            return node.line or 0
        for child in node.children:
            r = CSTPrinter.first_line(child)
            if r:
                return r
        return 0

    @staticmethod
    def last_line(node: Tree[Token] | Token) -> int:
        if isinstance(node, Token):
            return node.end_line or node.line or 0
        for child in reversed(node.children):
            r = CSTPrinter.last_line(child)
            if r:
                return r
        return 0

    # Comment helpers

    def emit_leading_comments(self, node: Tree[Token] | Token) -> None:
        line = self.first_line(node)
        if line:
            for c in self.comments.get_leading(line):
                self.emit(c.text)

    def trailing_comment_str(self, node: Tree[Token] | Token) -> str:
        """Get trailing comment on the first source line of a node."""
        line = self.first_line(node)
        if line:
            c = self.comments.get_trailing(line)
            if c:
                return f"  {c.text}"
        return ""

    def all_comments_in_range(self, start: int, end: int) -> list[Comment]:
        """Get all unconsumed comments within a source line range [start, end]."""
        result: list[Comment] = []
        for line_nr in range(start, end + 1):
            c = self.comments.by_line.get(line_nr)
            if c is not None and line_nr not in self.comments.consumed:
                result.append(c)
        return result

    def consume_range(self, start: int, end: int) -> None:
        """Mark all comments in a source line range as consumed."""
        for line_nr in range(start, end + 1):
            if line_nr in self.comments.by_line:
                self.comments.consumed.add(line_nr)

    def emit_orphans_between(self, prev: Tree[Token] | Token, nxt: Tree[Token] | Token) -> None:
        after = self.last_line(prev)
        before = self.first_line(nxt)
        if after and before:
            for c in self.comments.get_orphans(after, before):
                self.emit(c.text)

    # Child extraction helpers

    @staticmethod
    def subtrees(tree: Tree[Token]) -> list[Tree[Token]]:
        return [c for c in tree.children if isinstance(c, Tree)]

    @staticmethod
    def find_token(tree: Tree[Token], token_type: str) -> Token | None:
        for c in tree.children:
            if isinstance(c, Token) and c.type == token_type:
                return c
        return None

    @staticmethod
    def require_token(tree: Tree[Token], token_type: str) -> Token:
        """Get a token that the grammar guarantees in this tree."""
        token = CSTPrinter.find_token(tree, token_type)
        if token is None:
            raise ValueError(f"No {token_type} token in {tree.data}")
        return token

    @staticmethod
    def find_all_tokens(tree: Tree[Token], token_type: str) -> list[Token]:
        return [c for c in tree.children if isinstance(c, Token) and c.type == token_type]

    @staticmethod
    def has_trailing_comma(tree: Tree[Token]) -> bool:
        for c in reversed(tree.children):
            if isinstance(c, Token):
                return str(c) == ","
            break
        return False

    # Top-level

    def format_start(self, tree: Tree[Token]) -> None:
        head, body = tree.children[0], tree.children[1]
        assert isinstance(head, Tree) and isinstance(body, Tree)

        # head: MLS?
        mls_tokens = [c for c in head.children if isinstance(c, Token) and c.type == "MLS"]
        if mls_tokens:
            self.emit(self.format_mls(mls_tokens[0]))
            self.emit_blank()

        stmts = self.subtrees(body)
        prev: Tree[Token] | None = None
        for stmt in stmts:
            if prev is not None:
                blanks = self.blanks_between(prev, stmt)
                for _ in range(blanks):
                    self.emit_blank()
                self.emit_orphans_between(prev, stmt)
            self.emit_leading_comments(stmt)
            self.format_top_stmt(stmt)
            prev = stmt

    # Top-level blocks that get two blank lines around them, like classes and functions in Black
    BLOCK_DEFINITION_DATA = frozenset(
        {
            "entity_def",
            "entity_def_extends",
            "entity_def_err",
            "entity_def_extends_err",
            "implementation_def",
        }
    )

    def source_blank_lines(self, prev: Tree[Token] | Token, nxt: Tree[Token] | Token) -> int:
        """Longest run of empty source lines between two nodes; comment lines are not blank."""
        prev_end = self.last_line(prev)
        nxt_start = self.first_line(nxt)
        if not prev_end or not nxt_start:
            return 0
        run = longest = 0
        for line in self.source_lines[prev_end : nxt_start - 1]:
            run = 0 if line.strip() else run + 1
            longest = max(longest, run)
        return longest

    def blanks_between(self, prev: Tree[Token], nxt: Tree[Token]) -> int:
        """Blank lines between top-level statements: as in Black, a fixed number around blocks, else the author's."""
        if prev.data in self.BLOCK_DEFINITION_DATA or nxt.data in self.BLOCK_DEFINITION_DATA:
            return self.config.blank_lines_between_top_level
        return min(self.source_blank_lines(prev, nxt), self.config.blank_lines_between_top_level)

    def format_top_stmt(self, tree: Tree[Token]) -> None:
        # fmt: off/skip: emit original source verbatim
        if self.is_fmt_off(tree):
            self.emit_verbatim(self.first_line(tree), self.last_line(tree))
            return
        handler = getattr(self, f"fmt_{tree.data}", None)
        if handler:
            handler(tree)
        else:
            tc = self.trailing_comment_str(tree)
            available = self.config.line_length - self.indent * self.config.indent_width
            self.emit(self.format_expr(tree, available_width=available) + tc)

    # Imports

    def fmt_import_ns(self, tree: Tree[Token]) -> None:
        ns = self.subtrees(tree)[0]
        tc = self.trailing_comment_str(tree)
        self.emit(f"import {self.format_expr(ns)}{tc}")

    def fmt_import_as(self, tree: Tree[Token]) -> None:
        ns = self.subtrees(tree)[0]
        ids = self.find_all_tokens(tree, "ID")
        alias = str(ids[-1]) if ids else "?"
        tc = self.trailing_comment_str(tree)
        self.emit(f"import {self.format_expr(ns)} as {alias}{tc}")

    # Entity

    def fmt_entity_def(self, tree: Tree[Token]) -> None:
        name = self.find_token(tree, "CID")
        body_outer = self.subtrees(tree)[0]
        tc = self.trailing_comment_str(tree)
        self.emit(f"entity {name}:{tc}")
        self.indent += 1
        self.format_entity_body_outer(body_outer)
        self.indent -= 1
        self.emit("end")

    def fmt_entity_def_extends(self, tree: Tree[Token]) -> None:
        name = self.find_token(tree, "CID")
        subtrees = self.subtrees(tree)
        class_ref_list = subtrees[0]
        body_outer = subtrees[1]
        tc = self.trailing_comment_str(tree)
        self.emit(self.entity_extends_header(name, class_ref_list) + tc)
        self.indent += 1
        self.format_entity_body_outer(body_outer)
        self.indent -= 1
        self.emit("end")

    def fmt_entity_def_err(self, tree: Tree[Token]) -> None:
        name = self.find_token(tree, "ID")
        body_outer = self.subtrees(tree)[0]
        tc = self.trailing_comment_str(tree)
        self.emit(f"entity {name}:{tc}")
        self.indent += 1
        self.format_entity_body_outer(body_outer)
        self.indent -= 1
        self.emit("end")

    def fmt_entity_def_extends_err(self, tree: Tree[Token]) -> None:
        name = self.find_token(tree, "ID")
        subtrees = self.subtrees(tree)
        class_ref_list = subtrees[0]
        body_outer = subtrees[1]
        tc = self.trailing_comment_str(tree)
        self.emit(self.entity_extends_header(name, class_ref_list) + tc)
        self.indent += 1
        self.format_entity_body_outer(body_outer)
        self.indent -= 1
        self.emit("end")

    def format_entity_body_outer(self, tree: Tree[Token]) -> None:
        data = tree.data
        if data == "entity_body_outer_empty":
            pass
        elif data == "entity_body_outer_mls_only":
            mls = self.require_token(tree, "MLS")
            self.emit(self.format_mls(mls))
        elif data == "entity_body_outer_plain":
            self.format_entity_body(self.subtrees(tree)[0])
        elif data == "entity_body_outer_mls":
            mls = self.require_token(tree, "MLS")
            self.emit(self.format_mls(mls))
            self.format_entity_body(self.subtrees(tree)[0])

    def format_entity_body(self, tree: Tree[Token]) -> None:
        """Format the attributes; an attribute with __ annotations is a group with a blank line before and after."""
        groups: list[list[Tree[Token]]] = []
        for attr in self.subtrees(tree):
            name = self.attr_name(attr)
            if groups and name is not None and "__" in name:
                groups[-1].append(attr)
            else:
                groups.append([attr])

        for i, group in enumerate(groups):
            if i > 0:
                previous = groups[i - 1]
                if len(group) > 1 or len(previous) > 1:
                    self.emit_blank()
                elif self.source_blank_lines(previous[-1], group[0]) >= 1:
                    self.emit_blank()
            for attr in group:
                self.emit_leading_comments(attr)
                tc = self.trailing_comment_str(attr)
                self.emit(self.format_attr(attr) + tc)

    @staticmethod
    def attr_name(attr_tree: Tree[Token]) -> str | None:
        """Extract the attribute name (ID or CID) from an attr tree."""
        # Try ID first (normal case), then CID (error case)
        for c in attr_tree.children:
            if isinstance(c, Token) and c.type in ("ID", "CID"):
                return str(c)
        return None

    # Attributes

    def format_attr(self, tree: Tree[Token]) -> str:
        data = tree.data
        subtrees = self.subtrees(tree)

        if data == "attr_simple":
            return f"{self.format_attr_type(subtrees[0])} {self.find_token(tree, 'ID')}"

        if data == "attr_cte":
            prefix = f"{self.format_attr_type(subtrees[0])} {self.find_token(tree, 'ID')} = "
            available = self.config.line_length - self.indent * self.config.indent_width - len(prefix)
            return f"{prefix}{self.format_expr(subtrees[1], available_width=available)}"

        if data == "attr_cte_list":
            prefix = f"{self.format_attr_type(subtrees[0])} {self.find_token(tree, 'ID')} = "
            available = self.config.line_length - self.indent * self.config.indent_width - len(prefix)
            return f"{prefix}{self.format_expr(subtrees[1], available_width=available)}"

        if data == "attr_undef":
            return f"{self.format_attr_type(subtrees[0])} {self.find_token(tree, 'ID')} = undef"

        if data == "attr_dict":
            return f"dict {self.find_token(tree, 'ID')}"

        if data == "attr_list_dict":
            prefix = f"dict {self.find_token(tree, 'ID')} = "
            available = self.config.line_length - self.indent * self.config.indent_width - len(prefix)
            return f"{prefix}{self.format_expr(subtrees[0], available_width=available)}"

        if data == "attr_list_dict_null_err":
            return f"dict {self.find_token(tree, 'ID')} = null"

        if data == "attr_dict_nullable":
            return f"dict? {self.find_token(tree, 'ID')}"

        if data == "attr_list_dict_nullable":
            prefix = f"dict? {self.find_token(tree, 'ID')} = "
            available = self.config.line_length - self.indent * self.config.indent_width - len(prefix)
            return f"{prefix}{self.format_expr(subtrees[0], available_width=available)}"

        if data == "attr_list_dict_null":
            return f"dict? {self.find_token(tree, 'ID')} = null"

        # Error / fallback cases
        return self.reconstruct(tree)

    def format_attr_type(self, tree: Tree[Token]) -> str:
        data = tree.data
        if data == "attr_base_type":
            return self.format_expr(self.subtrees(tree)[0])
        if data == "attr_type_multi":
            return f"{self.format_attr_type(self.subtrees(tree)[0])}[]"
        if data == "attr_type_opt_multi":
            return f"{self.format_attr_type(self.subtrees(tree)[0])}?"
        if data == "attr_type_opt_base":
            return f"{self.format_attr_type(self.subtrees(tree)[0])}?"
        return self.format_expr(tree)

    # Implement

    def fmt_implement_def_simple(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        tc = self.trailing_comment_str(tree)
        self.emit(self.implement_header(subtrees) + tc)

    def fmt_implement_def_comment(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        mls = self.require_token(tree, "MLS")
        tc = self.trailing_comment_str(tree)
        self.emit(self.implement_header(subtrees) + tc)
        self.emit(self.format_mls(mls))

    def fmt_implement_def_when(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        tc = self.trailing_comment_str(tree)
        self.emit(self.implement_header(subtrees) + tc)

    def fmt_implement_def_when_comment(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        mls = self.require_token(tree, "MLS")
        tc = self.trailing_comment_str(tree)
        self.emit(self.implement_header(subtrees) + tc)
        self.emit(self.format_mls(mls))

    def implement_header(self, subtrees: Sequence[Tree[Token]]) -> str:
        """The implement statement; when it does not fit, using and when on their own lines."""
        parts = [f"implement {self.format_expr(subtrees[0])}", f"using {self.format_implement_ns_list(subtrees[1])}"]
        if len(subtrees) > 2 and subtrees[2].data != "stmt_list":
            parts.append(f"when {self.format_expr(subtrees[2])}")
        line = " ".join(parts)
        if self.line_width(line) <= self.config.line_length:
            return line
        inner = self.indent_str(self.indent + 1)
        if len(parts) > 2 and len(inner) + len(parts[2]) > self.config.line_length:
            expanded = self.try_expand_or_keep(subtrees[2], self.indent + 1)
            chain = None if expanded is not None else self.split_binary_chain(subtrees[2], self.indent + 2)
            if chain is not None:
                # Wrap a long and/or condition in parentheses, one term per line, as Black does
                expanded = "\n".join(["(", *chain, f"{inner})"])
            if expanded is not None:
                parts[2] = f"when {expanded}"
        return f"\n{inner}".join(parts)

    def format_implement_ns_list(self, tree: Tree[Token]) -> str:
        items = self.subtrees(tree)
        parts: list[str] = []
        for item in items:
            if item.data == "impl_parents":
                parts.append("parents")
            else:
                parts.append(self.format_expr(self.subtrees(item)[0]))
        return ", ".join(parts)

    # Implementation

    def fmt_implementation_def(self, tree: Tree[Token]) -> None:
        name = self.find_token(tree, "ID")
        subtrees = self.subtrees(tree)
        class_ref = subtrees[0]
        impl_header = subtrees[1]
        stmt_list = subtrees[2]
        end_token = self.find_token(tree, "END")
        end_line = self.first_line(end_token) if end_token else 0
        tc = self.trailing_comment_str(tree)
        impl_token = self.find_token(tree, "IMPLEMENTATION")
        start_line = self.first_line(impl_token) if impl_token else 0
        self.emit(f"implementation {name} for {self.format_expr(class_ref)}:{tc}")
        self.indent += 1
        if impl_header.data == "impl_header_doc":
            mls = self.require_token(impl_header, "MLS")
            self.emit(self.format_mls(mls))
        self.format_stmt_list(stmt_list, start_line=start_line, end_line=end_line)
        self.indent -= 1
        self.emit("end")

    # Relation

    def fmt_relation_comment(self, tree: Tree[Token]) -> None:
        rel_def = self.subtrees(tree)[0]
        mls = self.require_token(tree, "MLS")
        self.format_relation_def(rel_def)
        self.emit(self.format_mls(mls))

    def fmt_relation_bidir(self, tree: Tree[Token]) -> None:
        self.format_relation_def(tree)

    def fmt_relation_unidir(self, tree: Tree[Token]) -> None:
        self.format_relation_def(tree)

    def fmt_relation_annotated_bidir(self, tree: Tree[Token]) -> None:
        self.format_relation_def(tree)

    def fmt_relation_annotated_unidir(self, tree: Tree[Token]) -> None:
        self.format_relation_def(tree)

    def format_relation_def(self, tree: Tree[Token]) -> None:
        data = tree.data
        subtrees = self.subtrees(tree)
        ids = self.find_all_tokens(tree, "ID")
        rel = self.find_token(tree, "REL")
        rel_op = str(rel) if rel else "--"
        tc = self.trailing_comment_str(tree)

        if data == "relation_bidir":
            # subtrees: [class_ref, multi, class_ref, multi]
            self.emit(
                f"{self.format_expr(subtrees[0])}.{ids[0]}"
                f" {self.format_multi(subtrees[1])}"
                f" {rel_op}"
                f" {self.format_expr(subtrees[2])}.{ids[1]}"
                f" {self.format_multi(subtrees[3])}{tc}"
            )
        elif data == "relation_unidir":
            # subtrees: [class_ref, multi, class_ref]
            self.emit(
                f"{self.format_expr(subtrees[0])}.{ids[0]}"
                f" {self.format_multi(subtrees[1])}"
                f" {rel_op}"
                f" {self.format_expr(subtrees[2])}{tc}"
            )
        elif data == "relation_annotated_bidir":
            # subtrees: [class_ref, multi, annotation_list, class_ref, multi]
            annotations = ", ".join(self.format_expr_compact(a) for a in self.subtrees(subtrees[2]))
            self.emit(
                f"{self.format_expr(subtrees[0])}.{ids[0]}"
                f" {self.format_multi(subtrees[1])}"
                f" {annotations}"
                f" {self.format_expr(subtrees[3])}.{ids[1]}"
                f" {self.format_multi(subtrees[4])}{tc}"
            )
        elif data == "relation_annotated_unidir":
            # subtrees: [class_ref, multi, annotation_list, class_ref]
            annotations = ", ".join(self.format_expr_compact(a) for a in self.subtrees(subtrees[2]))
            self.emit(
                f"{self.format_expr(subtrees[0])}.{ids[0]}"
                f" {self.format_multi(subtrees[1])}"
                f" {annotations}"
                f" {self.format_expr(subtrees[2 + 1])}{tc}"
            )
        else:
            self.emit(self.reconstruct(tree) + tc)

    # Typedef

    def fmt_typedef_comment(self, tree: Tree[Token]) -> None:
        inner = self.subtrees(tree)[0]
        mls = self.require_token(tree, "MLS")
        self.format_typedef_inner(inner)
        self.emit(self.format_mls(mls))

    def fmt_typedef_matching(self, tree: Tree[Token]) -> None:
        self.format_typedef_inner(tree)

    def fmt_typedef_regex(self, tree: Tree[Token]) -> None:
        self.format_typedef_inner(tree)

    def fmt_typedef_cls_err(self, tree: Tree[Token]) -> None:
        self.format_typedef_inner(tree)

    def format_typedef_inner(self, tree: Tree[Token]) -> None:
        data = tree.data
        tc = self.trailing_comment_str(tree)
        if data == "typedef_matching":
            name = self.find_token(tree, "ID")
            subtrees = self.subtrees(tree)
            base_type = self.format_expr_compact(subtrees[0])
            prefix = f"typedef {name} as {base_type} matching "
            prefix_len = self.indent * self.config.indent_width + len(prefix)
            available = self.config.line_length - prefix_len
            matching_expr = self.format_expr(subtrees[1], available_width=available)
            self.emit(f"{prefix}{matching_expr}{tc}")
        elif data == "typedef_regex":
            name = self.find_token(tree, "ID")
            ns = self.subtrees(tree)[0]
            regex = self.find_token(tree, "REGEX")
            self.emit(f"typedef {name} as {self.format_expr(ns)} {regex}{tc}")
        elif data == "typedef_cls_err":
            cid = self.find_token(tree, "CID")
            constructor = self.subtrees(tree)[0]
            self.emit(f"typedef {cid} as {self.format_expr(constructor)}{tc}")

    # Index

    def fmt_index(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        class_ref = subtrees[0]
        id_list = subtrees[1]
        ids = self.find_all_tokens(id_list, "ID")
        tc = self.trailing_comment_str(tree)
        self.emit(f"index {self.format_expr(class_ref)}({', '.join(str(i) for i in ids)}){tc}")

    # Statements (inside blocks)

    def format_stmt_list(self, tree: Tree[Token], start_line: int = 0, end_line: int = 0) -> None:
        """Format a statement list.

        *start_line* is the source line of the opening keyword (``for``, ``if``, etc.),
        used to find comments in empty blocks.
        *end_line* is the source line of the closing ``end``/``else``/``elif`` keyword.
        """
        stmts = self.subtrees(tree)
        prev: Tree[Token] | None = None
        for stmt in stmts:
            if prev is not None:
                # Preserve single blank lines between block-level statements
                if self.source_blank_lines(prev, stmt) >= 1:
                    self.emit_blank()
                self.emit_orphans_between(prev, stmt)
            self.emit_leading_comments(stmt)
            self.format_statement(stmt)
            prev = stmt
        # Emit comments between the last statement (or block start) and the closing keyword
        if end_line:
            after = self.last_line(prev) if prev is not None else start_line
            if after:
                for c in self.comments.get_orphans(after, end_line):
                    self.emit(c.text)

    def format_statement(self, tree: Tree[Token]) -> None:
        # fmt: off/skip: emit original source verbatim
        if self.is_fmt_off(tree):
            self.emit_verbatim(self.first_line(tree), self.last_line(tree))
            return
        handler = getattr(self, f"fmt_{tree.data}", None)
        if handler:
            handler(tree)
        else:
            tc = self.trailing_comment_str(tree)
            available = self.config.line_length - self.indent * self.config.indent_width
            self.emit(self.format_expr(tree, available_width=available) + tc)

    def fmt_assign_eq(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        tc = self.trailing_comment_str(tree)
        lhs = self.format_expr_compact(subtrees[0])
        prefix_len = self.indent * self.config.indent_width + len(lhs) + 3  # " = "
        available = self.config.line_length - prefix_len
        rhs = self.format_expr(subtrees[1], available_width=available)
        self.emit(f"{lhs} = {rhs}{tc}")

    def fmt_assign_plus_eq(self, tree: Tree[Token]) -> None:
        subtrees = self.subtrees(tree)
        tc = self.trailing_comment_str(tree)
        lhs = self.format_expr_compact(subtrees[0])
        prefix_len = self.indent * self.config.indent_width + len(lhs) + 4  # " += "
        available = self.config.line_length - prefix_len
        rhs = self.format_expr(subtrees[1], available_width=available)
        self.emit(f"{lhs} += {rhs}{tc}")

    def fmt_for_stmt(self, tree: Tree[Token]) -> None:
        name = self.find_token(tree, "ID")
        subtrees = self.subtrees(tree)
        stmt_list = next(s for s in subtrees if s.data == "stmt_list")
        operand = next(s for s in subtrees if s.data != "stmt_list")
        for_token = self.find_token(tree, "FOR")
        start_line = self.first_line(for_token) if for_token else 0
        end_token = self.find_token(tree, "END")
        end_line = self.first_line(end_token) if end_token else 0
        tc = self.trailing_comment_str(tree)
        self.emit(f"for {name} in {self.format_expr(operand)}:{tc}")
        self.indent += 1
        self.format_stmt_list(stmt_list, start_line=start_line, end_line=end_line)
        self.indent -= 1
        self.emit("end")

    def fmt_if_stmt(self, tree: Tree[Token]) -> None:
        if_body = self.subtrees(tree)[0]
        if_token = self.find_token(tree, "IF")
        start_line = self.first_line(if_token) if if_token else 0
        end_token = self.find_token(tree, "END")
        end_line = self.first_line(end_token) if end_token else 0
        tc = self.trailing_comment_str(tree)
        self.format_if_body(if_body, "if", tc, start_line=start_line, end_line=end_line)
        self.emit("end")

    def format_if_body(self, tree: Tree[Token], keyword: str, tc: str = "", start_line: int = 0, end_line: int = 0) -> None:
        subtrees = self.subtrees(tree)
        expr = subtrees[0]
        stmt_list = next(s for s in subtrees if s.data == "stmt_list")
        if_next = next(s for s in subtrees if s.data.startswith("if_next_"))
        # The stmt_list ends where the if_next (or end keyword) begins
        next_line = self.first_line(if_next) if if_next.data != "if_next_empty" else end_line
        # start_line for the body is the line with the keyword (if/elif)
        body_start = start_line or self.first_line(expr)
        width = self.config.line_length - self.indent * self.config.indent_width - len(keyword) - 2
        self.emit(f"{keyword} {self.format_expr(expr, available_width=width)}:{tc}")
        self.indent += 1
        self.format_stmt_list(stmt_list, start_line=body_start, end_line=next_line)
        self.indent -= 1
        self.format_if_next(if_next, end_line=end_line)

    def format_if_next(self, tree: Tree[Token], end_line: int = 0) -> None:
        data = tree.data
        if data == "if_next_empty":
            return
        if data == "if_next_else":
            stmt_list = self.subtrees(tree)[0]
            else_token = self.find_token(tree, "ELSE")
            else_line = self.first_line(else_token) if else_token else 0
            self.emit("else:")
            self.indent += 1
            self.format_stmt_list(stmt_list, start_line=else_line, end_line=end_line)
            self.indent -= 1
        elif data == "if_next_elif":
            if_body = self.subtrees(tree)[0]
            elif_token = self.find_token(tree, "ELIF")
            elif_line = self.first_line(elif_token) if elif_token else 0
            self.format_if_body(if_body, "elif", start_line=elif_line, end_line=end_line)

    # Expression formatting (returns string)

    def format_expr(self, node: Tree[Token] | Token, available_width: int | None = None) -> str:
        """Format an expression. If *available_width* is given and the compact
        form exceeds it, try expanding into multi-line form."""
        if isinstance(node, Token):
            return self.format_token(node)

        # If the expression spans multiple source lines and contains comments,
        # preserve the original source verbatim, because compacting would lose the comments.
        if self.has_internal_comments(node):
            return self.verbatim_expr(node)

        handler = getattr(self, f"expr_{node.data}", None)
        if handler is None:
            return self.reconstruct(node)

        compact: str = handler(node)

        # Magic trailing comma: always expand regardless of width
        if self.must_expand(node):
            expanded = self.try_expand(node, self.indent)
            if expanded is not None:
                return expanded

        # Check if expansion is needed due to line width
        if available_width is not None and len(compact) > available_width:
            expanded = self.try_expand(node, self.indent)
            if expanded is not None:
                return expanded
            # It can't be expanded: keep the line breaks of the author rather than one long line
            if self.spans_lines(node):
                return self.verbatim_expr(node)

        # Compact form is used: consume any comments inside this node's range
        # so they don't get dumped at end of file.  (The expanded path handles
        # its own comments via expand_call.)
        if node.data in self.EXPANDABLE:
            self.consume_range(self.first_line(node), self.last_line(node))

        return compact

    def format_expr_compact(self, node: Tree[Token] | Token) -> str:
        """Always return the compact (single-line) form of an expression."""
        if isinstance(node, Token):
            return self.format_token(node)
        handler = getattr(self, f"expr_{node.data}", None)
        if handler:
            result: str = handler(node)
            return result
        return self.reconstruct(node)

    def has_internal_comments(self, node: Tree[Token] | Token) -> bool:
        """Check if a node spans multiple source lines and contains comments."""
        if isinstance(node, Token):
            return False
        first = self.first_line(node)
        last = self.last_line(node)
        if not first or not last or first == last:
            return False
        return bool(self.all_comments_in_range(first, last))

    def spans_lines(self, node: Tree[Token] | Token) -> bool:
        """Check if the author wrote node over more than one source line."""
        first = self.first_line(node)
        return bool(first) and self.last_line(node) > first

    def verbatim_expr(self, node: Tree[Token] | Token, indent_level: int | None = None) -> str:
        """Return the original source text for a node, re-indented to indent_level (default: the current level).

        Uses the first token's column position to extract only the expression
        portion of the first line (which may also contain the LHS of an assignment).
        """
        first = self.first_line(node)
        last = self.last_line(node)
        if not first or not last:
            return self.reconstruct(node)

        # Find the column where the expression starts (0-based)
        first_col = self.first_column(node)

        # Extract original lines up to the end of the node, and consume the comments inside it; a comment
        # after the node on its last line is left for the trailing comment of the enclosing line.
        orig_lines: list[str] = []
        for i in range(first - 1, min(last, len(self.source_lines))):
            orig_lines.append(self.source_lines[i].rstrip("\n"))
        self.consume_range(first, last - 1)

        if not orig_lines:
            return self.reconstruct(node)
        end_col = self.end_column(node)
        if end_col:
            orig_lines[-1] = orig_lines[-1][:end_col]

        # First line: take only from the expression start column
        first_line_text = orig_lines[0][first_col:] if first_col else orig_lines[0].lstrip()
        # Re-indent continuation lines by the move of the first line, which is placed at the indentation level,
        # so they keep their position relative to it.
        level = self.indent if indent_level is None else indent_level
        first_indent = len(orig_lines[0]) - len(orig_lines[0].lstrip())
        shift = level * self.config.indent_width - first_indent
        result_lines: list[str] = [first_line_text]
        for line in orig_lines[1:]:
            if not line.strip():
                result_lines.append("")
                continue
            orig_indent = len(line) - len(line.lstrip())
            result_lines.append(" " * max(0, orig_indent + shift) + line.lstrip())
        return "\n".join(result_lines)

    @staticmethod
    def end_column(node: Tree[Token] | Token) -> int | None:
        """Get the 0-based column just after the last token in a node."""
        if isinstance(node, Token):
            return (node.end_column - 1) if node.end_column else None
        for child in reversed(node.children):
            r = CSTPrinter.end_column(child)
            if r is not None:
                return r
        return None

    @staticmethod
    def first_column(node: Tree[Token] | Token) -> int:
        """Get the 0-based column of the first token in a node."""
        if isinstance(node, Token):
            return (node.column or 1) - 1  # Lark columns are 1-based
        for child in node.children:
            r = CSTPrinter.first_column(child)
            if r >= 0:
                return r
        return 0

    def format_token(self, token: Token) -> str:
        if token.type == "STRING" and self.config.normalize_quotes:
            return self.normalize_string_quotes(str(token))
        return str(token)

    @staticmethod
    def normalize_string_quotes(s: str) -> str:
        if s.startswith('"'):
            return s
        if not s.startswith("'") or not s.endswith("'"):
            return s
        inner = s[1:-1]
        # Check for unescaped double quotes
        i = 0
        while i < len(inner):
            if inner[i] == "\\" and i + 1 < len(inner):
                i += 2
                continue
            if inner[i] == '"':
                return s
            i += 1
        inner = inner.replace("\\'", "'")
        return f'"{inner}"'

    # References

    def expr_ns_ref_id(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "ID"))

    def expr_ns_ref_sep(self, tree: Tree[Token]) -> str:
        ns = self.subtrees(tree)[0]
        ids = self.find_all_tokens(tree, "ID")
        return f"{self.format_expr(ns)}::{ids[-1]}"

    def expr_var_ref_ns(self, tree: Tree[Token]) -> str:
        return self.format_expr(self.subtrees(tree)[0])

    def expr_attr_ref(self, tree: Tree[Token]) -> str:
        var = self.subtrees(tree)[0]
        ids = self.find_all_tokens(tree, "ID")
        return f"{self.format_expr(var)}.{ids[-1]}"

    def expr_class_ref_cid(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "CID"))

    def expr_class_ref_ns(self, tree: Tree[Token]) -> str:
        ns = self.subtrees(tree)[0]
        cid = self.find_token(tree, "CID")
        return f"{self.format_expr(ns)}::{cid}"

    def expr_class_ref_err_dot(self, tree: Tree[Token]) -> str:
        var = self.subtrees(tree)[0]
        cid = self.find_token(tree, "CID")
        return f"{self.format_expr(var)}.{cid}"

    def entity_extends_header(self, name: object, class_ref_list: Tree[Token]) -> str:
        """The entity header; when it does not fit, one parent per line."""
        header = f"entity {name} extends {self.format_class_ref_list(class_ref_list)}:"
        if self.line_width(header) <= self.config.line_length:
            return header
        inner = self.indent_str(self.indent + 1)
        parents = ",\n".join(inner + self.format_expr(c) for c in self.subtrees(class_ref_list))
        return f"entity {name} extends\n{parents}:"

    def format_class_ref_list(self, tree: Tree[Token]) -> str:
        return ", ".join(self.format_expr(c) for c in self.subtrees(tree))

    # Constants

    def expr_const_int(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "INT"))

    def expr_const_float(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "FLOAT"))

    def expr_const_null(self, tree: Tree[Token]) -> str:
        return "null"

    def expr_const_regex(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "REGEX"))

    def expr_const_true(self, tree: Tree[Token]) -> str:
        return "true"

    def expr_const_false(self, tree: Tree[Token]) -> str:
        return "false"

    def expr_const_string(self, tree: Tree[Token]) -> str:
        return self.format_token(self.require_token(tree, "STRING"))

    def expr_const_fstring(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "FSTRING"))

    def expr_const_rstring(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "RSTRING"))

    def expr_const_mls(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "MLS"))

    def expr_const_neg_int(self, tree: Tree[Token]) -> str:
        return f"-{self.find_token(tree, 'INT')}"

    def expr_const_neg_float(self, tree: Tree[Token]) -> str:
        return f"-{self.find_token(tree, 'FLOAT')}"

    def expr_constant_list(self, tree: Tree[Token]) -> str:
        constants = self.subtrees(tree)[0]
        items = self.subtrees(constants)
        if not items:
            return "[]"
        return f"[{', '.join(self.format_expr(c) for c in items)}]"

    # Binary / unary operators

    def expr_or_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} or {self.format_expr(t[1])}"

    def expr_and_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} and {self.format_expr(t[1])}"

    def expr_not_expr(self, tree: Tree[Token]) -> str:
        return f"not {self.format_expr(self.subtrees(tree)[0])}"

    def expr_cmp_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        op = self.find_token(tree, "CMP_OP")
        return f"{self.format_expr(t[0])} {op} {self.format_expr(t[1])}"

    def expr_in_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} in {self.format_expr(t[1])}"

    def expr_not_in_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} not in {self.format_expr(t[1])}"

    def expr_add_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} + {self.format_expr(t[1])}"

    def expr_sub_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} - {self.format_expr(t[1])}"

    def expr_mul_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} * {self.format_expr(t[1])}"

    def expr_div_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} / {self.format_expr(t[1])}"

    def expr_mod_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} % {self.format_expr(t[1])}"

    def expr_pow_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} ** {self.format_expr(t[1])}"

    def expr_ternary_expr(self, tree: Tree[Token]) -> str:
        t = self.subtrees(tree)
        return f"{self.format_expr(t[0])} ? {self.format_expr(t[1])} : {self.format_expr(t[2])}"

    # Is defined

    def expr_is_defined_attr(self, tree: Tree[Token]) -> str:
        return f"{self.format_expr(self.subtrees(tree)[0])} is defined"

    def expr_is_defined_id(self, tree: Tree[Token]) -> str:
        return f"{self.find_token(tree, 'ID')} is defined"

    def expr_is_defined_map(self, tree: Tree[Token]) -> str:
        return f"{self.format_expr(self.subtrees(tree)[0])} is defined"

    # Parenthesized expression

    def expr_primary(self, tree: Tree[Token]) -> str:
        # With keep_all_tokens, ?primary creates a tree only for "(" expr ")"
        inner = self.subtrees(tree)
        if inner:
            return f"({self.format_expr(inner[0])})"
        return self.reconstruct(tree)

    # Constructor / function call

    def expr_constructor(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        return f"{self.format_expr_compact(subtrees[0])}({self.format_param_list(subtrees[1])})"

    def expr_function_call(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        return f"{self.format_expr_compact(subtrees[0])}({self.format_function_param_list(subtrees[1])})"

    def expr_function_call_err_dot(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        return f"{self.format_expr_compact(subtrees[0])}({self.format_function_param_list(subtrees[1])})"

    # Param lists

    def format_param_list(self, tree: Tree[Token]) -> str:
        """Format param list in compact (single-line) form. Trailing commas are
        stripped: they only appear in the expanded multi-line form."""
        items = self.subtrees(tree)
        if not items:
            return ""
        return ", ".join(self.format_param_element_compact(item) for item in items)

    def format_function_param_list(self, tree: Tree[Token]) -> str:
        """Format function param list in compact (single-line) form. Trailing commas
        are stripped: they only appear in the expanded multi-line form."""
        items = self.subtrees(tree)
        if not items:
            return ""
        return ", ".join(self.format_function_param_element_compact(item) for item in items)

    # Lists / maps

    def expr_list_def(self, tree: Tree[Token]) -> str:
        """Compact single-line form. Trailing commas stripped (they trigger expansion)."""
        operand_list = self.subtrees(tree)[0]
        items = self.subtrees(operand_list)
        if not items:
            return "[]"
        return "[" + ", ".join(self.format_expr_compact(i) for i in items) + "]"

    def expr_list_comprehension(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        expr = subtrees[0]
        for_clauses = [s for s in subtrees if s.data == "for_clause"]
        guard_clauses = [s for s in subtrees if s.data == "guard_clause"]
        result = f"[{self.format_expr(expr)}"
        for fc in for_clauses:
            fc_id = self.find_token(fc, "ID")
            fc_expr = self.subtrees(fc)[0]
            result += f" for {fc_id} in {self.format_expr(fc_expr)}"
        for gc in guard_clauses:
            gc_expr = self.subtrees(gc)[0]
            result += f" if {self.format_expr(gc_expr)}"
        return result + "]"

    def expr_map_def(self, tree: Tree[Token]) -> str:
        """Compact single-line form. Trailing commas stripped (they trigger expansion)."""
        pair_list = self.subtrees(tree)[0]
        items = self.subtrees(pair_list)
        if not items:
            return "{}"
        parts: list[str] = []
        for item in items:
            st = self.subtrees(item)
            key = self.format_expr_compact(st[0])
            val = self.format_expr_compact(st[1])
            parts.append(f"{key}: {val}")
        return "{" + ", ".join(parts) + "}"

    def expr_map_lookup(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        return f"{self.format_expr(subtrees[0])}[{self.format_expr(subtrees[1])}]"

    # Index lookup

    def expr_index_lookup_class(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        return f"{self.format_expr(subtrees[0])}[{self.format_param_list(subtrees[1])}]"

    def expr_index_lookup_attr(self, tree: Tree[Token]) -> str:
        subtrees = self.subtrees(tree)
        return f"{self.format_expr(subtrees[0])}[{self.format_param_list(subtrees[1])}]"

    # Dict key

    def expr_dict_key_string(self, tree: Tree[Token]) -> str:
        return self.format_token(self.require_token(tree, "STRING"))

    def expr_dict_key_rstring(self, tree: Tree[Token]) -> str:
        return str(self.find_token(tree, "RSTRING"))

    # Multiplicity

    def format_multi(self, tree: Tree[Token]) -> str:
        data = tree.data
        ints = self.find_all_tokens(tree, "INT")
        if data == "multi_exact":
            return f"[{ints[0]}]"
        if data == "multi_lower_bound":
            return f"[{ints[0]}:]"
        if data == "multi_range":
            return f"[{ints[0]}:{ints[1]}]"
        if data == "multi_upper_bound":
            return f"[:{ints[0]}]"
        return self.reconstruct(tree)

    # MLS / docstring

    @staticmethod
    def format_mls(token: Token) -> str:
        value = str(token)
        n_open = 0
        while n_open < len(value) and value[n_open] == '"':
            n_open += 1
        n_close = 0
        while n_close < len(value) and value[-(n_close + 1)] == '"':
            n_close += 1
        content = value[n_open : len(value) - n_close]
        return f'"""{content}"""'

    # Line splitting / expansion

    EXPANDABLE = frozenset(
        {
            "constructor",
            "function_call",
            "function_call_err_dot",
            "list_def",
            "list_comprehension",
            "map_def",
            "primary",
            "in_expr",
            "not_in_expr",
        }
    )

    def should_force_expand(self, node: Tree[Token]) -> bool:
        """Check if a magic trailing comma forces multi-line expansion of this node itself."""
        if node.data == "constructor":
            param_tree = self.subtrees(node)[1]
            return self.has_trailing_comma(param_tree) and bool(self.subtrees(param_tree))
        if node.data in ("function_call", "function_call_err_dot"):
            param_tree = self.subtrees(node)[1]
            return self.has_trailing_comma(param_tree) and bool(self.subtrees(param_tree))
        if node.data == "list_def":
            op_list = self.subtrees(node)[0]
            return self.has_trailing_comma(op_list) and bool(self.subtrees(op_list))
        if node.data == "map_def":
            pair_list = self.subtrees(node)[0]
            return self.has_trailing_comma(pair_list) and bool(self.subtrees(pair_list))
        return False

    def must_expand(self, node: Tree[Token] | Token) -> bool:
        """Check if node, or an expression nested in it, has a magic trailing comma: Black expands all enclosing brackets."""
        if isinstance(node, Token):
            return False
        return any(t.data in self.EXPANDABLE and self.should_force_expand(t) for t in node.iter_subtrees())

    def try_expand(self, node: Tree[Token], indent_level: int) -> str | None:
        """Try to expand *node* into multi-line form.

        Returns a string where the first line has no indentation (the caller
        handles it) and subsequent lines have absolute indentation.
        Returns ``None`` if expansion is not applicable.
        """
        handler = getattr(self, f"expand_{node.data}", None)
        if handler:
            result: str | None = handler(node, indent_level)
            return result
        return None

    def indent_str(self, level: int) -> str:
        return " " * (level * self.config.indent_width)

    # Constructor / function call expansion

    def expand_constructor(self, tree: Tree[Token], indent_level: int) -> str:
        subtrees = self.subtrees(tree)
        name = self.format_expr_compact(subtrees[0])
        return self.expand_call(name, subtrees[1], indent_level, is_constructor=True)

    def expand_function_call(self, tree: Tree[Token], indent_level: int) -> str:
        subtrees = self.subtrees(tree)
        name = self.format_expr_compact(subtrees[0])
        return self.expand_call(name, subtrees[1], indent_level, is_constructor=False)

    def expand_function_call_err_dot(self, tree: Tree[Token], indent_level: int) -> str:
        subtrees = self.subtrees(tree)
        name = self.format_expr_compact(subtrees[0])
        return self.expand_call(name, subtrees[1], indent_level, is_constructor=False)

    def expand_call(self, name: str, param_tree: Tree[Token], indent_level: int, *, is_constructor: bool) -> str:
        """Expand a call expression with one argument per line.

        Inline comments from the original source are preserved on their
        corresponding argument lines.  Standalone comments between arguments
        are emitted as separate lines.
        """
        items = self.subtrees(param_tree)
        if not items:
            return f"{name}()"

        inner = self.indent_str(indent_level + 1)
        close = self.indent_str(indent_level)
        max_w = self.config.line_length

        lines = [f"{name}("]
        prev_end = self.first_line(param_tree)  # opening paren line
        for item in items:
            item_start = self.first_line(item)
            item_end = self.last_line(item)

            # Emit standalone comments between the previous arg and this one
            if prev_end and item_start:
                for c in self.comments.get_orphans(prev_end, item_start):
                    lines.append(f"{inner}{c.text}")

            # Emit leading comments for this argument
            if item_start:
                for c in self.comments.get_leading(item_start):
                    lines.append(f"{inner}{c.text}")

            if is_constructor:
                elem = self.format_param_element_compact(item)
            else:
                elem = self.format_function_param_element_compact(item)
            # Check if this element itself is too long and try to expand the value
            too_long = len(inner) + len(elem) + 1 > max_w  # +1 for trailing comma
            if too_long or any(self.must_expand(c) for c in self.subtrees(item)):
                expanded_elem = self.try_expand_element(item, indent_level + 1, is_constructor)
                if expanded_elem is not None:
                    elem = expanded_elem

            # Check for trailing (inline) comment on any line within this arg's range
            tc = ""
            if item_start and item_end:
                for ln in range(item_start, item_end + 1):
                    trailing = self.comments.get_trailing(ln)
                    if trailing:
                        tc = f"  {trailing.text}"
                        break

            lines.append(f"{inner}{elem},{tc}")
            prev_end = item_end or prev_end

        # Comments between last arg and closing paren
        close_line = self.last_line(param_tree)
        if prev_end and close_line:
            for c in self.comments.get_orphans(prev_end, close_line):
                lines.append(f"{inner}{c.text}")

        lines.append(f"{close})")
        return "\n".join(lines)

    def try_expand_or_keep(self, node: Tree[Token], indent_level: int) -> str | None:
        """Expand node, or else keep the author's line breaks if it spans several source lines."""
        expanded = self.try_expand(node, indent_level)
        if expanded is None and self.spans_lines(node):
            return self.verbatim_expr(node, indent_level)
        return expanded

    def try_expand_element(self, item: Tree[Token], indent_level: int, is_constructor: bool) -> str | None:
        """Try to expand a parameter element's value."""
        if item.data in ("param_wrapped_kwargs", "func_wrapped_kwargs"):
            expanded = self.try_expand_or_keep(self.subtrees(item)[0], indent_level)
            return None if expanded is None else f"**{expanded}"
        if is_constructor:
            if item.data == "param_explicit":
                name = self.find_token(item, "ID")
                val_tree = self.subtrees(item)[0]
                expanded_val = self.try_expand_or_keep(val_tree, indent_level)
                if expanded_val is not None:
                    return f"{name}={expanded_val}"
        else:
            if item.data == "func_arg":
                child = self.subtrees(item)
                if child:
                    expanded = self.try_expand_or_keep(child[0], indent_level)
                    if expanded is not None:
                        return expanded
            elif item.data == "func_kwarg":
                name = self.find_token(item, "ID")
                val_tree = self.subtrees(item)[0]
                expanded_val = self.try_expand_or_keep(val_tree, indent_level)
                if expanded_val is not None:
                    return f"{name}={expanded_val}"
        return None

    def format_param_element_compact(self, item: Tree[Token]) -> str:
        if item.data == "param_explicit":
            name = self.find_token(item, "ID")
            val = self.subtrees(item)[0]
            return f"{name}={self.format_expr_compact(val)}"
        if item.data == "param_wrapped_kwargs":
            val = self.subtrees(item)[0]
            return f"**{self.format_expr_compact(val)}"
        return self.reconstruct(item)

    def format_function_param_element_compact(self, item: Tree[Token]) -> str:
        if item.data == "func_arg":
            child = self.subtrees(item)
            if child:
                return self.format_expr_compact(child[0])
            if item.children:
                return self.format_expr_compact(item.children[0])
            return ""
        if item.data == "func_kwarg":
            name = self.find_token(item, "ID")
            val = self.subtrees(item)[0]
            return f"{name}={self.format_expr_compact(val)}"
        if item.data == "func_wrapped_kwargs":
            val = self.subtrees(item)[0]
            return f"**{self.format_expr_compact(val)}"
        return self.reconstruct(item)

    # List / dict expansion

    def expand_list_def(self, tree: Tree[Token], indent_level: int) -> str:
        operand_list = self.subtrees(tree)[0]
        items = self.subtrees(operand_list)
        if not items:
            return "[]"

        inner = self.indent_str(indent_level + 1)
        close = self.indent_str(indent_level)
        max_w = self.config.line_length

        lines = ["["]
        prev_end = self.first_line(operand_list)
        for item in items:
            item_start = self.first_line(item)
            item_end = self.last_line(item)
            if prev_end and item_start:
                for c in self.comments.get_orphans(prev_end, item_start):
                    lines.append(f"{inner}{c.text}")
                for c in self.comments.get_leading(item_start):
                    lines.append(f"{inner}{c.text}")
            elem = self.format_expr_compact(item)
            if len(inner) + len(elem) + 1 > max_w or self.must_expand(item):
                expanded = self.try_expand_or_keep(item, indent_level + 1)
                if expanded is not None:
                    elem = expanded
            tc = ""
            if item_end:
                trailing = self.comments.get_trailing(item_end)
                if trailing:
                    tc = f"  {trailing.text}"
            lines.append(f"{inner}{elem},{tc}")
            prev_end = item_end or prev_end
        lines.append(f"{close}]")
        return "\n".join(lines)

    def expand_list_comprehension(self, tree: Tree[Token], indent_level: int) -> str:
        """Expand a comprehension: the element and each for and if clause on their own line."""
        element, *clauses = self.subtrees(tree)
        inner = self.indent_str(indent_level + 1)
        elem = self.format_expr_compact(element)
        if isinstance(element, Tree) and (self.must_expand(element) or len(inner) + len(elem) > self.config.line_length):
            expanded = self.try_expand(element, indent_level + 1)
            if expanded is not None:
                elem = expanded
        lines = ["[", f"{inner}{elem}"]
        for clause in clauses:
            clause_node = self.subtrees(clause)[0]
            clause_expr = self.format_expr_compact(clause_node)
            if self.must_expand(clause_node) or len(inner) + len(clause_expr) + 4 > self.config.line_length:
                expanded = self.try_expand(clause_node, indent_level + 1)
                if expanded is not None:
                    clause_expr = expanded
                elif self.spans_lines(clause_node):
                    clause_expr = self.verbatim_expr(clause_node, indent_level + 1)
            if clause.data == "for_clause":
                lines.append(f"{inner}for {self.require_token(clause, 'ID')} in {clause_expr}")
            else:
                lines.append(f"{inner}if {clause_expr}")
        lines.append(f"{self.indent_str(indent_level)}]")
        return "\n".join(lines)

    def expand_map_def(self, tree: Tree[Token], indent_level: int) -> str:
        pair_list = self.subtrees(tree)[0]
        items = self.subtrees(pair_list)
        if not items:
            return "{}"

        inner = self.indent_str(indent_level + 1)
        close = self.indent_str(indent_level)

        lines = ["{"]
        prev_end = self.first_line(pair_list)
        for item in items:
            item_start = self.first_line(item)
            item_end = self.last_line(item)
            if prev_end and item_start:
                for c in self.comments.get_orphans(prev_end, item_start):
                    lines.append(f"{inner}{c.text}")
                for c in self.comments.get_leading(item_start):
                    lines.append(f"{inner}{c.text}")
            st = self.subtrees(item)
            key = self.format_expr_compact(st[0])
            val = self.format_expr_compact(st[1])
            if len(inner) + len(key) + len(val) + 3 > self.config.line_length or self.must_expand(st[1]):  # ": " and ","
                expanded = self.try_expand_or_keep(st[1], indent_level + 1)
                if expanded is not None:
                    val = expanded
            tc = ""
            if item_end:
                trailing = self.comments.get_trailing(item_end)
                if trailing:
                    tc = f"  {trailing.text}"
            lines.append(f"{inner}{key}: {val},{tc}")
            prev_end = item_end or prev_end
        lines.append(f"{close}" + "}")
        return "\n".join(lines)

    # Parenthesized expression expansion

    def expand_primary(self, tree: Tree[Token], indent_level: int) -> str | None:
        """Expand ``(expr)`` with the inner expression on indented continuation lines."""
        inner_trees = self.subtrees(tree)
        if not inner_trees:
            return None
        inner_expr = inner_trees[0]
        inner = self.indent_str(indent_level + 1)
        close = self.indent_str(indent_level)
        # Format the inner expression, potentially splitting it further
        inner_text = self.format_expr_compact(inner_expr)
        # For long inner expressions, try to split on binary operators
        inner_lines = self.split_binary_chain(inner_expr, indent_level + 1)
        if inner_lines:
            lines = ["("]
            lines.extend(inner_lines)
            lines.append(f"{close})")
            return "\n".join(lines)
        # Simple case: just indent the whole expression
        if len(inner) + len(inner_text) > self.config.line_length:
            inner_text = self.try_expand_or_keep(inner_expr, indent_level + 1) or inner_text
        lines = ["(", f"{inner}{inner_text}", f"{close})"]
        return "\n".join(lines)

    def split_binary_chain(self, node: Tree[Token] | Token, indent_level: int) -> list[str] | None:
        """Try to split a chain of binary operators (and/or) into separate lines."""
        if isinstance(node, Token):
            return None
        op_map = {
            "or_expr": "or",
            "and_expr": "and",
        }
        op_word = op_map.get(node.data)
        if not op_word:
            return None
        # Collect all terms in the chain
        terms: list[Tree[Token] | Token] = []
        self.collect_binary_chain(node, node.data, terms)
        if len(terms) < 2:
            return None
        indent = self.indent_str(indent_level)
        lines: list[str] = []
        for i, term in enumerate(terms):
            text = self.format_expr_compact(term)
            if isinstance(term, Tree) and len(indent) + len(op_word) + len(text) + 1 > self.config.line_length:
                text = self.try_expand_or_keep(term, indent_level) or text
            if i == 0:
                lines.append(f"{indent}{text}")
            else:
                lines.append(f"{indent}{op_word} {text}")
        return lines

    def collect_binary_chain(self, node: Tree[Token] | Token, op_data: str, terms: list[Tree[Token] | Token]) -> None:
        """Recursively collect terms from a left-associative binary operator chain."""
        if isinstance(node, Token) or node.data != op_data:
            terms.append(node)
            return
        subtrees = self.subtrees(node)
        self.collect_binary_chain(subtrees[0], op_data, terms)
        terms.append(subtrees[1])

    # in_expr / not_in_expr expansion

    def expand_in_expr(self, tree: Tree[Token], indent_level: int) -> str | None:
        """Expand ``x in [long list]`` by expanding the list."""
        subtrees = self.subtrees(tree)
        if len(subtrees) < 2:
            return None
        lhs = self.format_expr_compact(subtrees[0])
        rhs = subtrees[1]
        expanded_rhs = self.try_expand(rhs, indent_level)
        if expanded_rhs is not None:
            return f"{lhs} in {expanded_rhs}"
        return None

    def expand_not_in_expr(self, tree: Tree[Token], indent_level: int) -> str | None:
        """Expand ``x not in [long list]`` by expanding the list."""
        subtrees = self.subtrees(tree)
        if len(subtrees) < 2:
            return None
        lhs = self.format_expr_compact(subtrees[0])
        rhs = subtrees[1]
        expanded_rhs = self.try_expand(rhs, indent_level)
        if expanded_rhs is not None:
            return f"{lhs} not in {expanded_rhs}"
        return None

    # Fallback reconstruction

    def reconstruct(self, tree: Tree[Token] | Token) -> str:
        if isinstance(tree, Token):
            return str(tree)
        parts: list[str] = []
        for c in tree.children:
            if isinstance(c, Token):
                parts.append(str(c))
            else:
                parts.append(self.format_expr(c))
        return " ".join(parts)
