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

# The SQLAlchemy models: one mapped class per table of the database.
#
# What goes here: the tables, their columns, constraints, indexes and relationships, properties derived from the
# columns, and the conversion of a row to its DTO.
# What does not go here: statements that read or write rows. Those go in a repository, see inmanta.db.repository.
#
# All models stay in this one module. The relationships refer to each other by class name, so every model has to be
# imported before any of them can be used.
#
# This module must not import inmanta.data, tests/db/test_models_import.py guards that.

import datetime
import uuid
from typing import Any, Callable, Optional

from inmanta.const import ClientType
from inmanta.dto.auth import Token as TokenDTO
from inmanta.dto.resource_state import Compliance, get_compliance_status
from sqlalchemy import (
    ARRAY,
    Boolean,
    Case,
    DateTime,
    Double,
    Enum,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
    and_,
    case,
    column,
    event,
    func,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, class_mapper, foreign, mapped_column, relationship

# The models are maintained by hand: tests/db/test_sqlalchemy_model_sync.py checks them against the database schema.
# Most of them are read-only projections without validation beyond typing. Only write a table through a repository whose
# model validates its values on assignment, like Token (see inmanta.db.repository.token).


# A string that compares bytewise, through the C collation. Indexes on such a column don't depend on the collation of the
# database, whose sort order can change when the operating system of the database server is upgraded. Every text column
# uses it. Bytewise order isn't alphabetical, it puts "Zeta" before "alpha": a list that users see sorts on
# (lower(col), col).
BYTEWISE_STRING = String(collation="C")


def bytewise_enum(enum: Enum) -> Enum:
    """
    Return the given enum type, stored as a string that compares bytewise, see BYTEWISE_STRING. A non-native Enum is
    stored as a string, but its constructor doesn't accept a collation.
    """
    enum.collation = "C"
    return enum


class Base(DeclarativeBase):
    pass


class SetValidatedMixin:
    """
    Declarative mixin that type-checks every mapped column's value on assignment, as defense in depth. The
    expected Python type and whether None is allowed are derived from the column definition itself (the SQL
    type's python_type and the column's nullable flag), so there is nothing to keep in sync by hand.

    It fires on attribute assignment (writes), not on ORM load, so reads are unaffected. Scalar values are
    checked against their column type; element membership of enum/array columns is enforced by the column type
    (e.g. Enum) at bind time. A column whose SQL type does not declare a python_type is skipped.
    """

    @staticmethod
    def _make_column_validator(
        key: str, python_type: type, nullable: bool
    ) -> Callable[[object, object, object, object], object]:
        """Build a SQLAlchemy attribute 'set' listener that type-checks one column against its declared type."""

        def _validate(target: object, value: object, oldvalue: object, initiator: object) -> object:
            if value is None:
                if not nullable:
                    raise ValueError(f"{type(target).__name__}.{key} must not be None")
                return value
            if not isinstance(value, python_type):
                raise TypeError(f"{type(target).__name__}.{key} must be a {python_type.__name__}, got {type(value).__name__}")
            return value

        return _validate

    @classmethod
    def __declare_last__(cls) -> None:
        """
        SQLAlchemy declarative hook, invoked once after the mapper is configured. Registers a write-time
        validator (see _make_column_validator) for every mapped column, so each column's value is type-checked
        on assignment against that column's own declared type and nullability.
        """
        mapper = class_mapper(cls)
        for column_property in mapper.column_attrs:
            table_column = column_property.columns[0]
            try:
                python_type = table_column.type.python_type
            except NotImplementedError:
                continue
            event.listen(
                getattr(cls, column_property.key),
                "set",
                cls._make_column_validator(column_property.key, python_type, table_column.nullable),
                retval=True,
            )


class InmantaModule(Base):
    __tablename__ = "inmanta_module"

    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="inmanta_module_environment_fkey"),
        PrimaryKeyConstraint("environment", "name", "version", name="inmanta_module_pkey"),
    )

    name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The name of the module")
    version: Mapped[str] = mapped_column(
        BYTEWISE_STRING,
        primary_key=True,
        doc=(
            "The version of the module. This is either the pep 440 version of the module (if it was installed as a "
            "package), or a hash computed by hashing all the files that make up this module (if it was installed in "
            "editable mode)."
        ),
    )
    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The environment this module belongs to")
    requirements: Mapped[list[str]] = mapped_column(
        ARRAY(BYTEWISE_STRING),
        nullable=False,
        server_default=text("ARRAY[]::character varying[]"),
        doc=(
            "The pip requirements for this module version. Only set for the modules of a model version exported by an "
            "iso<10 orchestrator: pip resolves the requirements of any other module from the metadata it installs, be it "
            "the transported setup.cfg of an editable installed module or the published metadata of the pep 440 version of "
            "a package installed module."
        ),
    )

    editable_install: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
        doc=(
            "Whether this module was installed in editable mode or as a package in the compiler venv. Null for model "
            "versions exported by an iso<10 orchestrator, for which the install mode is unknown."
        ),
    )
    environment_: Mapped["Environment"] = relationship("Environment", back_populates="inmanta_module", viewonly=True)
    module_files: Mapped[list["ModuleFiles"]] = relationship("ModuleFiles", back_populates="inmanta_module", viewonly=True)
    configurationmodel_modules: Mapped[list["ConfigurationModelModules"]] = relationship(
        "ConfigurationModelModules", back_populates="inmanta_module", viewonly=True
    )


class ModuleFiles(Base):
    __tablename__ = "module_files"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "inmanta_module_name", "inmanta_module_version"],
            ["inmanta_module.environment", "inmanta_module.name", "inmanta_module.version"],
            ondelete="CASCADE",
            name="module_files_environment_inmanta_module_name_inmanta_modul_fkey",
        ),
        ForeignKeyConstraint(
            ["file_content_hash"], ["file.content_hash"], ondelete="RESTRICT", name="module_files_file_content_hash_fkey"
        ),
        PrimaryKeyConstraint("environment", "inmanta_module_name", "inmanta_module_version", "path", name="module_files_pkey"),
    )

    inmanta_module_name: Mapped[str] = mapped_column(
        BYTEWISE_STRING, primary_key=True, doc="The name of the inmanta module this file belongs to"
    )
    inmanta_module_version: Mapped[str] = mapped_column(
        BYTEWISE_STRING, primary_key=True, doc="The version of the inmanta module this file belongs to"
    )
    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The environment this module file belongs to")
    file_content_hash: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False, doc="The content hash of the file")
    path: Mapped[str] = mapped_column(
        BYTEWISE_STRING,
        primary_key=True,
        doc="The path of the file relative to the root of the module's python package tree, see ModuleFileMetadata.path",
    )

    inmanta_module: Mapped["InmantaModule"] = relationship("InmantaModule", back_populates="module_files")
    file: Mapped["File"] = relationship("File", back_populates="module_files")


class ConfigurationModelModules(Base):
    """
    This table keeps track of which inmanta modules versions are used by each model version.



    """

    __tablename__ = "configurationmodel_modules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "cm_version"],
            ["configurationmodel.environment", "configurationmodel.version"],
            ondelete="CASCADE",
            name="configurationmodel_modules_environment_cm_version_fkey",
        ),
        ForeignKeyConstraint(
            ["environment", "inmanta_module_name", "inmanta_module_version"],
            ["inmanta_module.environment", "inmanta_module.name", "inmanta_module.version"],
            ondelete="RESTRICT",
            name="configurationmodel_modules_env_module_name_module_version_fkey",
        ),
        PrimaryKeyConstraint("environment", "cm_version", "inmanta_module_name", name="configurationmodel_modules_pkey"),
        Index(
            "configurationmodel_modules_env_module_name_module_version_index",
            "environment",
            "inmanta_module_name",
            "inmanta_module_version",
        ),
    )

    cm_version: Mapped[int] = mapped_column(Integer, primary_key=True, doc="The configuration model version")
    inmanta_module_name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The name of the inmanta module")
    inmanta_module_version: Mapped[str] = mapped_column(
        BYTEWISE_STRING, nullable=False, doc="The version of the inmanta module this model version uses"
    )
    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The environment this record belongs to")
    extras: Mapped[list[str]] = mapped_column(
        ARRAY(BYTEWISE_STRING),
        nullable=False,
        server_default=text("ARRAY[]::character varying[]"),
        doc=(
            "The extras that the agents install along with the inmanta module for this model version. Stored here rather "
            "than on the inmanta module because two model versions may use the same module version with different extras."
        ),
    )

    configurationmodel: Mapped["Configurationmodel"] = relationship(
        "Configurationmodel", back_populates="configurationmodel_modules", viewonly=True
    )
    inmanta_module: Mapped["InmantaModule"] = relationship("InmantaModule", back_populates="configurationmodel_modules")
    agent_modules: Mapped[list["AgentModules"]] = relationship(
        "AgentModules", back_populates="configurationmodel_module", viewonly=True
    )


class AgentModules(Base):
    """
    The inmanta modules each agent loads for a given model version. A module is only registered here for the agents
    that load it.

    The set of modules an agent must load can be read directly from this table.
    The set of modules an agent must install is the union of the load set (since load implies install)
    and the set of all editable installed modules for this version (stored in ConfigurationModelModules).
    """

    __tablename__ = "agent_modules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "agent_name"],
            ["agent.environment", "agent.name"],
            ondelete="CASCADE",
            name="agent_modules_environment_agent_name_fkey",
        ),
        ForeignKeyConstraint(
            ["environment", "cm_version", "inmanta_module_name"],
            [
                "configurationmodel_modules.environment",
                "configurationmodel_modules.cm_version",
                "configurationmodel_modules.inmanta_module_name",
            ],
            ondelete="CASCADE",
            name="agent_modules_environment_cm_version_inmanta_module_name_fkey",
        ),
        # The columns of the foreign key to configurationmodel_modules are a prefix of this primary key, so that
        # key's index serves that foreign key as well.
        PrimaryKeyConstraint("environment", "cm_version", "inmanta_module_name", "agent_name", name="agent_modules_pkey"),
        Index("agent_modules_environment_agent_name_index", "environment", "agent_name"),
    )

    cm_version: Mapped[int] = mapped_column(Integer, primary_key=True, doc="The configuration model version")
    inmanta_module_name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The name of the inmanta module")
    agent_name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The name of the agent")
    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The environment this record belongs to")

    agent: Mapped["Agent"] = relationship("Agent", back_populates="agent_modules", viewonly=True)
    configurationmodel_module: Mapped["ConfigurationModelModules"] = relationship(
        "ConfigurationModelModules", back_populates="agent_modules"
    )


class File(Base):
    __tablename__ = "file"
    __table_args__ = (PrimaryKeyConstraint("content_hash", name="file_pkey"),)

    content_hash: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The SHA1 hash of the file content")
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, doc="The content of the file")

    module_files: Mapped[list["ModuleFiles"]] = relationship("ModuleFiles", back_populates="file")


class InmantaUser(Base):
    __tablename__ = "inmanta_user"
    __table_args__ = (PrimaryKeyConstraint("id", name="user_pkey"), UniqueConstraint("username", name="user_username_key"))

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the user")
    username: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False, doc="The username")
    password_hash: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False, doc="The hashed password")
    auth_method: Mapped[str] = mapped_column(
        Enum("database", "oidc", name="auth_method"), nullable=False, doc="The authentication method used by this user"
    )
    is_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"), doc="Whether this user has admin privileges"
    )

    role_assignment: Mapped[list["RoleAssignment"]] = relationship("RoleAssignment", back_populates="user")


class Token(SetValidatedMixin, Base):
    """
    Registry entry for an issued, revocable authentication token, identified by its jti claim.

    Every token created through the environment_auth API is registered here. A token is accepted only while a
    matching, non-revoked row exists; revoking a token stamps revoked_at so it is rejected on every subsequent request.

    All values written to this table are server-generated, but the Enum column type and SetValidatedMixin
    still enforce them at the data layer as defense in depth. Persistence goes through TokenRepository; this
    class is a plain mapped entity.
    """

    __tablename__ = "token"

    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="token_environment_fkey"),
        PrimaryKeyConstraint("jti", name="token_pkey"),
        Index("token_environment_index", "environment"),
    )

    jti: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The unique identifier of the token (its jti claim)")
    created_by: Mapped[str | None] = mapped_column(
        BYTEWISE_STRING, doc="The user that created the token, or None when it was created by a service token"
    )
    client_types: Mapped[list[ClientType]] = mapped_column(
        ARRAY(
            bytewise_enum(
                Enum(
                    ClientType,
                    native_enum=False,
                    create_constraint=False,
                    # The column is an unbounded varchar array in the database. Without this, the type would default to a
                    # varchar of the length of the longest enum value.
                    length=None,
                    values_callable=lambda enum_cls: [m.value for m in enum_cls],
                )
            )
        ),
        nullable=False,
        server_default=text("ARRAY[]::character varying[]"),
        doc="The client types the token is valid for",
    )
    environment: Mapped[uuid.UUID | None] = mapped_column(
        UUID, doc="The environment the token is scoped to, or None when it is not scoped to an environment"
    )
    issued_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, doc="The moment the token was issued")
    expires_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), doc="The moment the token expires, or None when the token does not expire"
    )
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), doc="The moment the token was revoked, or None when it has not been revoked"
    )
    last_used: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), doc="The last time the token was used to authenticate a request, or None if it has not been used"
    )

    def to_dto(self) -> TokenDTO:
        """Project this registry entry onto its API data-transfer object."""
        return TokenDTO(
            jti=self.jti,
            created_by=self.created_by,
            client_types=self.client_types,
            environment=self.environment,
            issued_at=self.issued_at,
            expires_at=self.expires_at,
            revoked_at=self.revoked_at,
            last_used=self.last_used,
        )


class Project(Base):
    __tablename__ = "project"
    __table_args__ = (PrimaryKeyConstraint("id", name="project_pkey"), UniqueConstraint("name", name="project_name_key"))

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the project")
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)

    environment: Mapped[list["Environment"]] = relationship("Environment", back_populates="project_")


class Role(Base):
    __tablename__ = "role"
    __table_args__ = (PrimaryKeyConstraint("id", name="role_pkey"), UniqueConstraint("name", name="role_name_key"))

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the role")
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False, doc="The name of the role")

    role_assignment: Mapped[list["RoleAssignment"]] = relationship("RoleAssignment", back_populates="role")


class Schemamanager(Base):
    __tablename__ = "schemamanager"
    __table_args__ = (PrimaryKeyConstraint("name", name="schemamanager_pkey"),)

    name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The name of the schema component")
    installed_versions: Mapped[Optional[list[int]]] = mapped_column(
        ARRAY(Integer()), doc="The list of installed schema versions"
    )


class Environment(Base):
    __tablename__ = "environment"
    __table_args__: tuple[Any, ...] = (
        ForeignKeyConstraint(["project"], ["project.id"], ondelete="CASCADE", name="environment_project_fkey"),
        PrimaryKeyConstraint("id", name="environment_pkey"),
        Index("environment_name_project_index", "project", "name", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    project: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    halted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    repo_url: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING, server_default=text("''::character varying"))
    repo_branch: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING, server_default=text("''::character varying"))
    settings: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    last_version: Mapped[Optional[int]] = mapped_column(Integer, server_default=text("0"))
    description: Mapped[Optional[str]] = mapped_column(String(255, collation="C"), server_default=text("''::character varying"))
    icon: Mapped[Optional[str]] = mapped_column(String(65535, collation="C"), server_default=text("''::character varying"))
    is_marked_for_deletion: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))

    project_: Mapped["Project"] = relationship("Project", back_populates="environment")
    schedulersession: Mapped[list["SchedulerSession"]] = relationship("SchedulerSession", back_populates="environment_")
    compile: Mapped[list["Compile"]] = relationship("Compile", back_populates="environment_")
    configurationmodel: Mapped[list["Configurationmodel"]] = relationship("Configurationmodel", back_populates="environment_")
    discoveredresource: Mapped[list["Discoveredresource"]] = relationship("Discoveredresource", back_populates="environment_")
    environmentmetricsgauge: Mapped[list["Environmentmetricsgauge"]] = relationship(
        "Environmentmetricsgauge", back_populates="environment_"
    )
    environmentmetricstimer: Mapped[list["Environmentmetricstimer"]] = relationship(
        "Environmentmetricstimer", back_populates="environment_"
    )
    inmanta_module: Mapped[list["InmantaModule"]] = relationship("InmantaModule", back_populates="environment_")
    parameter: Mapped[list["Parameter"]] = relationship("Parameter", back_populates="environment_")
    resource_persistent_state: Mapped[list["ResourcePersistentState"]] = relationship(
        "ResourcePersistentState", back_populates="environment_"
    )
    resource_set: Mapped[list["ResourceSet"]] = relationship("ResourceSet", back_populates="environment_")
    role_assignment: Mapped[list["RoleAssignment"]] = relationship("RoleAssignment", back_populates="environment_")
    notification: Mapped[list["Notification"]] = relationship("Notification", back_populates="environment_")
    unknownparameter: Mapped[list["Unknownparameter"]] = relationship("Unknownparameter", back_populates="environment_")
    agent: Mapped[list["Agent"]] = relationship("Agent", back_populates="environment_")


class SchedulerSession(Base):
    __tablename__ = "schedulersession"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="agentprocess_environment_fkey"),
        PrimaryKeyConstraint("sid", name="agentprocess_pkey"),
        Index("schedulersession_env_expired_index", "environment", "expired"),
        Index("schedulersession_env_hostname_expired_index", "environment", "hostname", "expired"),
        Index("schedulersession_expired_index", "expired", postgresql_where=text("expired IS NULL")),
        Index("schedulersession_sid_expired_index", "sid", "expired", unique=True),
    )

    hostname: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    sid: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    first_seen: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    expired: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="schedulersession")


class Compile(Base):
    __tablename__ = "compile"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="compile_environment_fkey"),
        ForeignKeyConstraint(
            ["substitute_compile_id"], ["compile.id"], ondelete="CASCADE", name="compile_substitute_compile_id_fkey"
        ),
        PrimaryKeyConstraint("id", name="compile_pkey"),
        Index("compile_completed_environment_idx", "completed", "environment"),
        Index("compile_env_remote_id_index", "environment", "remote_id"),
        Index("compile_env_requested_index", "environment", "requested"),
        Index("compile_env_started_index", "environment", column("started").desc()),
        Index("compile_environment_version_index", "environment", "version"),
        Index("compile_substitute_compile_id_index", "substitute_compile_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    requested_environment_variables: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    mergeable_environment_variables: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    soft_delete: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    links: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    reinstall_project_and_venv: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
        doc="Whether the project and its venv have to be reinstalled from scratch for this compile",
    )
    started: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    completed: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    requested: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    metadata_: Mapped[Optional[dict[str, Any]]] = mapped_column(
        "metadata", JSONB, doc="Exporter metadata to be passed to the compiler"
    )
    do_export: Mapped[Optional[bool]] = mapped_column(Boolean)
    force_update: Mapped[Optional[bool]] = mapped_column(Boolean)
    success: Mapped[Optional[bool]] = mapped_column(Boolean)
    version: Mapped[Optional[int]] = mapped_column(Integer)
    remote_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID)
    handled: Mapped[Optional[bool]] = mapped_column(Boolean)
    substitute_compile_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID)
    compile_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    partial: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))
    removed_resource_sets: Mapped[Optional[list[str]]] = mapped_column(
        ARRAY(BYTEWISE_STRING), server_default=text("ARRAY[]::character varying[]")
    )
    notify_failed_compile: Mapped[Optional[bool]] = mapped_column(Boolean)
    failed_compile_message: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)
    exporter_plugin: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)
    used_environment_variables: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="compile")
    substitute_compile: Mapped[Optional["Compile"]] = relationship(
        "Compile", remote_side=[id], back_populates="substitute_compile_reverse"
    )
    substitute_compile_reverse: Mapped[list["Compile"]] = relationship(
        "Compile", remote_side=[substitute_compile_id], back_populates="substitute_compile"
    )
    notification: Mapped[list["Notification"]] = relationship("Notification", back_populates="compile")
    report: Mapped[list["Report"]] = relationship("Report", back_populates="compile_")


class Configurationmodel(Base):
    __tablename__ = "configurationmodel"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment"], ["environment.id"], ondelete="CASCADE", name="configurationmodel_environment_fkey"
        ),
        PrimaryKeyConstraint("environment", "version", name="configurationmodel_pkey"),
        Index(
            "configurationmodel_env_released_version_index", "environment", "released", column("version").desc(), unique=True
        ),
        Index("configurationmodel_env_version_total_index", "environment", column("version").desc(), "total", unique=True),
    )

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    date: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    released: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))
    version_info: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    total: Mapped[Optional[int]] = mapped_column(Integer, server_default=text("0"))
    partial_base: Mapped[Optional[int]] = mapped_column(Integer)
    pip_config: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    project_constraints: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="configurationmodel")
    resource_set: Mapped[list["ResourceSet"]] = relationship(
        "ResourceSet", secondary="resource_set_configuration_model", back_populates="configurationmodel"
    )
    dryrun: Mapped[list["Dryrun"]] = relationship("Dryrun", back_populates="configurationmodel")
    resourceaction: Mapped[list["Resourceaction"]] = relationship("Resourceaction", back_populates="configurationmodel")
    unknownparameter: Mapped[list["Unknownparameter"]] = relationship(
        "Unknownparameter", back_populates="configurationmodel", viewonly=True
    )
    configurationmodel_modules: Mapped[list["ConfigurationModelModules"]] = relationship(
        "ConfigurationModelModules", back_populates="configurationmodel", viewonly=True
    )


class Discoveredresource(Base):
    __tablename__ = "discoveredresource"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment"], ["environment.id"], ondelete="CASCADE", name="unmanagedresource_environment_fkey"
        ),
        PrimaryKeyConstraint("environment", "discovered_resource_id", name="discoveredresource_pkey"),
        Index(
            "discoveredresource_env_lower_discovered_resource_id_index",
            "environment",
            func.lower(column("discovered_resource_id")),
            "discovered_resource_id",
        ),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    discovered_resource_id: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    discovered_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    discovery_resource_id: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    resource_type: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    agent: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    resource_id_value: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="discoveredresource")


class Environmentmetricsgauge(Base):
    __tablename__ = "environmentmetricsgauge"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment"], ["environment.id"], ondelete="CASCADE", name="environmentmetricsgauge_environment_fkey"
        ),
        PrimaryKeyConstraint("environment", "timestamp", "metric_name", "category", name="environmentmetricsgauge_pkey"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    metric_name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True)
    timestamp: Mapped[datetime.datetime] = mapped_column(DateTime(True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(
        BYTEWISE_STRING,
        primary_key=True,
        server_default=text("'__None__'::character varying"),
    )

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="environmentmetricsgauge")


class Environmentmetricstimer(Base):
    __tablename__ = "environmentmetricstimer"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment"], ["environment.id"], ondelete="CASCADE", name="environmentmetricstimer_environment_fkey"
        ),
        PrimaryKeyConstraint("environment", "timestamp", "metric_name", "category", name="environmentmetricstimer_pkey"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    metric_name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True)
    timestamp: Mapped[datetime.datetime] = mapped_column(DateTime(True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    value: Mapped[float] = mapped_column(Double(53), nullable=False)
    category: Mapped[str] = mapped_column(
        BYTEWISE_STRING,
        primary_key=True,
        server_default=text("'__None__'::character varying"),
    )

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="environmentmetricstimer")


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (
        ForeignKeyConstraint(["compile_id"], ["compile.id"], ondelete="CASCADE", name="notification_compile_id_fkey"),
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="notification_environment_fkey"),
        PrimaryKeyConstraint("environment", "id", name="notification_pkey"),
        Index("notification_env_created_id_index", "environment", column("created").desc(), "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    created: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    title: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    message: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    read: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    cleared: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    severity: Mapped[Optional[str]] = mapped_column(
        Enum("message", "info", "success", "warning", "error", name="notificationseverity"),
        server_default=text("'message'::notificationseverity"),
    )
    uri: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)
    compile_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID)

    compile: Mapped[Optional["Compile"]] = relationship("Compile", back_populates="notification")
    environment_: Mapped["Environment"] = relationship("Environment", back_populates="notification")


class Parameter(Base):
    __tablename__ = "parameter"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="parameter_environment_fkey"),
        PrimaryKeyConstraint("id", name="parameter_pkey"),
        Index("parameter_env_name_resource_id_index", "environment", "name", "resource_id"),
        Index("parameter_environment_resource_id_index", "environment", "resource_id"),
        Index("parameter_metadata_index", "metadata", postgresql_using="gin", postgresql_ops={"metadata": "jsonb_path_ops"}),
        Index("parameter_updated_index", "updated"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    value: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False, server_default=text("''::character varying"))
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    source: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    expires: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    resource_id: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING, server_default=text("''::character varying"))
    updated: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    metadata_: Mapped[Optional[dict[str, Any]]] = mapped_column("metadata", JSONB, doc="Metadata for the parameter")

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="parameter")


class ResourcePersistentState(Base):
    __tablename__ = "resource_persistent_state"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment"], ["environment.id"], ondelete="CASCADE", name="resource_persistent_state_environment_fkey"
        ),
        ForeignKeyConstraint(
            ["non_compliant_diff"],
            ["resource_diff.id"],
            ondelete="RESTRICT",
            name="resource_persistent_state_non_compliant_diff_fkey",
            # This table and resource_diff reference each other, so no order in which the two can be created satisfies
            # both. Nothing creates the schema from these models, but this keeps the cycle resolvable for whatever
            # walks them: without it, metadata.sorted_tables warns that it cannot sort them and drops both constraints
            # from consideration.
            use_alter=True,
        ),
        PrimaryKeyConstraint("environment", "resource_id", name="resource_persistent_state_pkey"),
        Index(
            "resource_persistent_state_environment_resource_id_orphaned_after", "environment", "resource_id", "orphaned_after"
        ),
        Index(
            "resource_persistent_state_environment_orphaned_after_index",
            "environment",
            postgresql_where=text("orphaned_after IS NULL"),
        ),
        Index(
            "resource_persistent_state_env_lower_agent_index",
            "environment",
            func.lower(column("agent")),
            "agent",
            func.lower(column("resource_id")),
        ),
        Index(
            "resource_persistent_state_env_lower_resource_type_index",
            "environment",
            func.lower(column("resource_type")),
            "resource_type",
            func.lower(column("resource_id")),
        ),
        Index(
            "resource_persistent_state_env_lower_resource_id_value_index",
            "environment",
            func.lower(column("resource_id_value")),
            "resource_id_value",
            func.lower(column("resource_id")),
        ),
        Index(
            "resource_persistent_state_env_lower_resource_id_index",
            "environment",
            func.lower(column("resource_id")),
            "resource_id",
        ),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    resource_id: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True)
    last_non_deploying_status: Mapped[str] = mapped_column(
        Enum(
            "unavailable",
            "skipped",
            "dry",
            "deployed",
            "failed",
            "available",
            "cancelled",
            "undefined",
            "skipped_for_undefined",
            "non_compliant",
            name="non_deploying_resource_state",
        ),
        nullable=False,
        server_default=text("'available'::non_deploying_resource_state"),
    )
    resource_type: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    agent: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    resource_id_value: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    is_undefined: Mapped[bool] = mapped_column(Boolean, nullable=False)
    orphaned_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_handler_run: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    blocked: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    created: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    last_handler_run_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    last_success: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    last_produced_events: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    last_deployed_attribute_hash: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)
    last_deployed_version: Mapped[Optional[int]] = mapped_column(Integer)
    current_intent_attribute_hash: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)
    is_deploying: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))
    last_handler_run_compliant: Mapped[Optional[bool]] = mapped_column(Boolean)
    non_compliant_diff: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID, doc="The diff that made this resource non-compliant, or None if it is not non-compliant"
    )

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="resource_persistent_state")

    @hybrid_property
    def is_orphan(self) -> bool:
        """
        Is this resource not present in the latest released version of the model?
        Kept for backwards compatibility.
        """
        return self.orphaned_after is not None

    @is_orphan.inplace.expression
    @classmethod
    def _is_orphan_expression(cls) -> Case[Any]:
        return case(
            (cls.orphaned_after.is_not(None), True),
            else_=False,
        )

    @hybrid_property
    def compliance(self) -> Compliance | None:
        """
        Compliance status of this resource
        """
        return get_compliance_status(
            self.orphaned_after,
            self.is_undefined,
            self.last_deployed_attribute_hash,
            self.current_intent_attribute_hash,
            self.last_handler_run_compliant,
        )

    @compliance.inplace.expression
    @classmethod
    def _compliance_expression(cls) -> Case[Any]:
        return case(
            (cls.orphaned_after.is_not(None), None),
            (cls.is_undefined, Compliance.UNDEFINED.name),
            (
                or_(
                    cls.last_deployed_attribute_hash.is_(None),
                    cls.current_intent_attribute_hash.is_distinct_from(cls.last_deployed_attribute_hash),
                ),
                Compliance.HAS_UPDATE.name,
            ),
            (cls.last_handler_run_compliant.is_(True), Compliance.COMPLIANT.name),
            else_=Compliance.NON_COMPLIANT.name,
        )


class ResourceDiff(Base):
    __tablename__ = "resource_diff"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "resource_id"],
            ["resource_persistent_state.environment", "resource_persistent_state.resource_id"],
            ondelete="CASCADE",
            name="resource_diff_environment_resource_id_fkey",
        ),
        PrimaryKeyConstraint("id", name="resource_diff_pkey"),
        Index("resource_diff_environment_created", "environment", "created"),
        Index("resource_diff_environment_resource_id", "environment", "resource_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID, primary_key=True, server_default=text("gen_random_uuid()"), doc="The id of this diff"
    )
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False, doc="The environment this diff belongs to")
    resource_id: Mapped[str] = mapped_column(
        BYTEWISE_STRING, nullable=False, doc="The id of the resource this diff was observed on"
    )
    diff: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, doc="The current and desired value of each attribute that differs"
    )
    created: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, doc="The moment this diff was observed")


class ResourceSet(Base):
    __tablename__ = "resource_set"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="resource_set_environment_fkey"),
        PrimaryKeyConstraint("environment", "id", name="resource_set_pkey"),
        Index("resource_set_environment_name_id_index", "environment", "name", "id"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    name: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)

    configurationmodel: Mapped[list["Configurationmodel"]] = relationship(
        "Configurationmodel", secondary="resource_set_configuration_model", back_populates="resource_set"
    )
    environment_: Mapped["Environment"] = relationship("Environment", back_populates="resource_set")
    resource: Mapped[list["Resource"]] = relationship("Resource", back_populates="resource_set_")


class RoleAssignment(Base):
    __tablename__ = "role_assignment"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="role_assignment_environment_fkey"),
        ForeignKeyConstraint(["role_id"], ["role.id"], ondelete="RESTRICT", name="role_assignment_role_id_fkey"),
        ForeignKeyConstraint(["user_id"], ["inmanta_user.id"], ondelete="CASCADE", name="role_assignment_user_id_fkey"),
        PrimaryKeyConstraint("user_id", "environment", "role_id", name="role_assignment_pkey"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the user")
    environment: Mapped[uuid.UUID] = mapped_column(
        UUID, primary_key=True, doc="The environment this role assignment belongs to"
    )
    role_id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the assigned role")

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="role_assignment")
    role: Mapped["Role"] = relationship("Role", back_populates="role_assignment")
    user: Mapped["InmantaUser"] = relationship("InmantaUser", back_populates="role_assignment")


class Scheduler(Environment):
    __tablename__ = "scheduler"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="scheduler_environment_fkey"),
        PrimaryKeyConstraint("environment", name="scheduler_pkey"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    last_processed_model_version: Mapped[Optional[int]] = mapped_column(Integer)


class Dryrun(Base):
    __tablename__ = "dryrun"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "model"],
            ["configurationmodel.environment", "configurationmodel.version"],
            ondelete="CASCADE",
            name="dryrun_environment_model_fkey",
        ),
        PrimaryKeyConstraint("id", name="dryrun_pkey"),
        Index("dryrun_env_model_index", "environment", "model"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    model: Mapped[int] = mapped_column(Integer, nullable=False)
    date: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    total: Mapped[Optional[int]] = mapped_column(Integer, server_default=text("0"))
    resource_filter: Mapped[Optional[dict[str, object]]] = mapped_column(JSONB)
    context: Mapped[Optional[dict[str, object]]] = mapped_column(JSONB)

    configurationmodel: Mapped["Configurationmodel"] = relationship("Configurationmodel", back_populates="dryrun")
    dryrun_resource: Mapped[list["DryrunResource"]] = relationship("DryrunResource", back_populates="dryrun")


class DryrunResource(Base):
    __tablename__ = "dryrun_resource"
    __table_args__ = (
        ForeignKeyConstraint(["dryrun_id"], ["dryrun.id"], ondelete="CASCADE", name="dryrun_resource_dryrun_id_fkey"),
        PrimaryKeyConstraint("dryrun_id", "resource_id", name="dryrun_resource_pkey"),
    )

    dryrun_id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The dry run this result belongs to")
    resource_id: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The id of the resource, without version")
    changes: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"), doc="The changes the handler reported"
    )
    diff_status: Mapped[Optional[str]] = mapped_column(
        BYTEWISE_STRING, doc="Why the resource was not dry-run, or None when its handler ran"
    )

    dryrun: Mapped["Dryrun"] = relationship("Dryrun", back_populates="dryrun_resource")


class Report(Base):
    __tablename__ = "report"
    __table_args__ = (
        ForeignKeyConstraint(["compile"], ["compile.id"], ondelete="CASCADE", name="report_compile_fkey"),
        PrimaryKeyConstraint("id", name="report_pkey"),
        Index("report_compile_index", "compile"),
        Index("report_started_compile_returncode", "compile", "returncode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    started: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    command: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    compile: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    completed: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    errstream: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING, server_default=text("''::character varying"))
    outstream: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING, server_default=text("''::character varying"))
    returncode: Mapped[Optional[int]] = mapped_column(Integer)

    compile_: Mapped["Compile"] = relationship("Compile", back_populates="report")


class Resource(Base):
    __tablename__ = "resource"
    __table_args__ = (
        ForeignKeyConstraint(
            ["resource_set", "environment"],
            ["resource_set.id", "resource_set.environment"],
            ondelete="CASCADE",
            name="resource_resource_set_id_environment_fkey",
        ),
        PrimaryKeyConstraint("environment", "resource_set", "resource_id", name="resource_pkey"),
        Index(
            "resource_attributes_index", "attributes", postgresql_using="gin", postgresql_ops={"attributes": "jsonb_path_ops"}
        ),
        Index("resource_requires_index", text("(attributes->'requires')"), postgresql_using="gin"),
        Index("resource_env_attr_hash_index", "environment", "attribute_hash"),
        Index("resource_environment_agent_idx", "environment", "agent"),
        Index("resource_environment_resource_id_index", "environment", "resource_id"),
        Index("resource_environment_resource_id_value_index", "environment", "resource_id_value"),
        Index("resource_environment_resource_set_id_index", "environment", "resource_set"),
        Index("resource_environment_resource_type_index", "environment", "resource_type"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    resource_id: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True)
    agent: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    resource_type: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    resource_id_value: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    resource_set: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    attributes: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    attribute_hash: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING)
    is_undefined: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))

    resource_set_: Mapped["ResourceSet"] = relationship("ResourceSet", back_populates="resource")
    # Manually added field
    state: Mapped["ResourcePersistentState"] = relationship(
        "ResourcePersistentState",
        primaryjoin=lambda: and_(
            Resource.resource_id == foreign(ResourcePersistentState.resource_id),
            Resource.environment == foreign(ResourcePersistentState.environment),
        ),
        viewonly=True,
        doc="The persistent state of this resource",
    )


class ResourceSetConfigurationModel(Base):
    __tablename__ = "resource_set_configuration_model"
    # v202509180 renamed the resource_set_id column of this table to resource_set, but not the foreign key and the
    # index on it, so both keep the old column in their name.
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "model"],
            ["configurationmodel.environment", "configurationmodel.version"],
            ondelete="CASCADE",
            name="resource_set_configuration_model_environment_model_fkey",
        ),
        ForeignKeyConstraint(
            ["environment", "resource_set"],
            ["resource_set.environment", "resource_set.id"],
            name="resource_set_configuration_mod_environment_resource_set_id_fkey",
        ),
        PrimaryKeyConstraint("environment", "model", "resource_set", name="resource_set_configuration_model_pkey"),
        Index("resource_set_configuration_model_environment_resource_set_id_index", "environment", "resource_set"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The environment this resource set belongs to")
    model: Mapped[int] = mapped_column(Integer, primary_key=True, doc="The configuration model version")
    resource_set: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the resource set")


class Resourceaction(Base):
    __tablename__ = "resourceaction"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "version"],
            ["configurationmodel.environment", "configurationmodel.version"],
            ondelete="CASCADE",
            name="resourceaction_environment_version_fkey",
        ),
        PrimaryKeyConstraint("action_id", name="resourceaction_pkey"),
        Index("resourceaction_environment_action_started_index", "environment", "action", column("started").desc()),
        Index("resourceaction_environment_version_started_index", "environment", "version", column("started").desc()),
        Index("resourceaction_started_index", "started"),
    )

    action_id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    action: Mapped[str] = mapped_column(
        Enum("store", "push", "pull", "deploy", "dryrun", "getfact", "other", name="resourceaction_type"), nullable=False
    )
    started: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    resource_version_ids: Mapped[list[str]] = mapped_column(ARRAY(BYTEWISE_STRING), nullable=False)
    finished: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    messages: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(ARRAY(JSONB()))
    status: Mapped[Optional[str]] = mapped_column(
        Enum(
            "unavailable",
            "skipped",
            "dry",
            "deployed",
            "failed",
            "deploying",
            "available",
            "cancelled",
            "undefined",
            "skipped_for_undefined",
            "non_compliant",
            name="resourcestate",
        ),
        server_default=text("'available'::resourcestate"),
    )
    changes: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    change: Mapped[Optional[str]] = mapped_column(Enum("nochange", "created", "purged", "updated", name="change"))

    configurationmodel: Mapped["Configurationmodel"] = relationship("Configurationmodel", back_populates="resourceaction")
    resourceaction_resource: Mapped[list["ResourceactionResource"]] = relationship(
        "ResourceactionResource", back_populates="resource_action"
    )


class Unknownparameter(Base):
    __tablename__ = "unknownparameter"
    __table_args__ = (
        ForeignKeyConstraint(
            ["environment", "version"],
            ["configurationmodel.environment", "configurationmodel.version"],
            ondelete="CASCADE",
            name="unknownparameter_environment_version_fkey",
        ),
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="unknownparameter_environment_fkey"),
        PrimaryKeyConstraint("id", name="unknownparameter_pkey"),
        Index("unknownparameter_env_version_index", "environment", "version"),
        Index("unknownparameter_resolved_index", "resolved"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    environment: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    source: Mapped[str] = mapped_column(BYTEWISE_STRING, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(BYTEWISE_STRING, server_default=text("''::character varying"))
    metadata_: Mapped[Optional[dict[str, Any]]] = mapped_column("metadata", JSONB, doc="Metadata for the unknown parameter")
    resolved: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))

    configurationmodel: Mapped["Configurationmodel"] = relationship(
        "Configurationmodel", back_populates="unknownparameter", viewonly=True
    )
    environment_: Mapped["Environment"] = relationship("Environment", back_populates="unknownparameter", viewonly=True)


class Agent(Base):
    __tablename__ = "agent"
    __table_args__ = (
        ForeignKeyConstraint(["environment"], ["environment.id"], ondelete="CASCADE", name="agent_environment_fkey"),
        PrimaryKeyConstraint("environment", "name", name="agent_pkey"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    name: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True)
    paused: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text("false"))
    unpause_on_resume: Mapped[Optional[bool]] = mapped_column(Boolean)

    environment_: Mapped["Environment"] = relationship("Environment", back_populates="agent")
    agent_modules: Mapped[list["AgentModules"]] = relationship("AgentModules", back_populates="agent", viewonly=True)


class ResourceactionResource(Base):
    __tablename__ = "resourceaction_resource"
    __table_args__ = (
        ForeignKeyConstraint(
            ["resource_action_id"],
            ["resourceaction.action_id"],
            ondelete="CASCADE",
            name="resourceaction_resource_resource_action_id_fkey",
        ),
        PrimaryKeyConstraint(
            "environment", "resource_id", "resource_version", "resource_action_id", name="resourceaction_resource_pkey"
        ),
        Index("resourceaction_resource_environment_resource_version_index", "environment", "resource_version"),
        Index("resourceaction_resource_resource_action_id_index", "resource_action_id"),
    )

    environment: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The environment this record belongs to")
    resource_action_id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, doc="The id of the resource action")
    resource_id: Mapped[str] = mapped_column(BYTEWISE_STRING, primary_key=True, doc="The id of the resource")
    resource_version: Mapped[int] = mapped_column(Integer, primary_key=True, doc="The version of the resource")

    resource_action: Mapped["Resourceaction"] = relationship("Resourceaction", back_populates="resourceaction_resource")
