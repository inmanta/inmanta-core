package policy

# Define roles
roles := ["read-only", "noc", "operator", "environment-admin", "environment-expert-admin"]

# Write the information about the endpoint into a variable
# to make the policy easier to read.
endpoint_data := data.endpoints[input.request.endpoint_id]

# The names of the parameters in the request that can contain the environment.
# The environment_param is a list if the environment can be provided using several parameters.
environment_params := [endpoint_data.environment_param] if {
    is_string(endpoint_data.environment_param)
} else := endpoint_data.environment_param if {
    is_array(endpoint_data.environment_param)
} else := []

# The environments provided in the request
request_environments := {env |
    some param in environment_params
    env := input.request.parameters[param]
    env != null
}

# The environment used in the request. Null if no environment was provided
# or if the request contains different environments.
request_environment := env if {
    count(request_environments) == 1
    some env in request_environments
} else := null

# An environment-scoped token is only valid for the environment it is scoped to.
token_valid_for_request_environment if {
    not input.token["urn:inmanta:env"]
}

token_valid_for_request_environment if {
    input.token["urn:inmanta:env"] == request_environment
}

# Don't allow anything that is not explicitly allowed.
default allow := false

### General rules ###

# Every user can change their own password, using a token that is not scoped to an environment.
allow if {
    input.request.endpoint_id == "PATCH /api/v2/user/<username>/password"
    input.token.sub == input.request.parameters.username
    not input.token["urn:inmanta:env"]
}

# Label for the endpoints that expose support archives. These archives contain server-wide
# troubleshooting information and are therefore restricted to global admins only (see below).
download_support_archive_label := "support.support-archive.read"

# Label for the endpoints used for the communication between the internal components of the Inmanta server.
# These endpoints are not intended to be called by end-users.
internal_api_label := "internal_api"

# Any authenticated user is allowed read-only access on the environment independent endpoints,
# except for the endpoints that expose support archives and the internal endpoints.
allow if {
    endpoint_data.read_only
    endpoint_data.environment_param == null
    endpoint_data.auth_label != download_support_archive_label
    endpoint_data.auth_label != internal_api_label
}

# Any authenticated user can use the file storage.
allow if {
    input.request.endpoint_id == "PUT /api/v1/file/<id>"
}


### Role: read-only ###

# Users with the read-only role can execute all read-only endpoints on that environment.

read_only_labels := {
    "agent.read",
    "compile-report.read",
    "compiler.status.read",
    "desired-state.read",
    "discovered-resources.read",
    "docs.read",
    "dryrun.read",
    "environment.read",
    "environment.setting.read",
    "fact.read",
    "file.read",
    "graphql.read",
    "metrics.read",
    "notification.read",
    "parameter.read",
    "pip-config.read",
    "project.read",
    "resource.read",
    "status.read",
    "lsm.callback.read",
    "lsm.catalog.read",
    "lsm.docs.read",
    "lsm.instance.read",
    "lsm.order.read",
}

allow if {
    "read-only" in input.token["urn:inmanta:roles"][request_environment]
    token_valid_for_request_environment
    endpoint_data.auth_label in read_only_labels
}


## Role: noc ###

# Can do all operations in an environment that do not alter the desired state or modify the settings.

noc_specific_labels := {
    "deploy",
    "dryrun.write",
    "agent.pause-resume",
    "environment.halt-resume",
    "notification.write",
}
all_noc_labels := read_only_labels | noc_specific_labels

allow if {
    "noc" in input.token["urn:inmanta:roles"][request_environment]
    token_valid_for_request_environment
    endpoint_data.auth_label in all_noc_labels
}

allow if {
    # noc users can trigger a compile, but they cannot update the model source.
    "noc" in input.token["urn:inmanta:roles"][request_environment]
    token_valid_for_request_environment
    input.request.endpoint_id in ["GET /api/v1/notify/<id>", "POST /api/v1/notify/<id>"]
    not input.request.parameters["update"]
}


### Role: operator ###

# Can create, update and delete service instances.

operator_specific_labels := {
    "lsm.instance.write",
    "lsm.order.write",
}
all_operator_labels := read_only_labels | operator_specific_labels

allow if {
    "operator" in input.token["urn:inmanta:roles"][request_environment]
    token_valid_for_request_environment
    endpoint_data.auth_label in all_operator_labels
}


### Role: environment-admin ###

# Can do everything in a specific environment except for expert mode actions.

admin_specific_labels := {
    "desired-state.write",
    "environment.modify",
    "environment.setting.write",
    "lsm.callback.write",
    "lsm.catalog.write",
    "lsm.instance.migrate",
    "compiler.execute",
}

all_admin_labels := all_noc_labels | all_operator_labels | admin_specific_labels

allow if {
    "environment-admin" in input.token["urn:inmanta:roles"][request_environment]
    token_valid_for_request_environment
    endpoint_data.auth_label in all_admin_labels
}


### Role: environment-expert-admin ###

# Can do everything in a specific environment including expert mode actions.

expert_admin_specific_labels := {
    "lsm.expert.write",
    "environment.clear",
    "environment.delete",
    "token",
}

all_expert_admin_labels := all_admin_labels | expert_admin_specific_labels

allow if {
    "environment-expert-admin" in input.token["urn:inmanta:roles"][request_environment]
    token_valid_for_request_environment
    endpoint_data.auth_label in all_expert_admin_labels
}


### Role: global admin ###

# Allow access to everything. This admin role is not scoped to a specific environment.
# Users with this privilege can also create/delete project and environments and add/delete users, etc.
# A token that is scoped to an environment only gets this access on that environment.

allow if {
    input.token["urn:inmanta:is_admin"] == true
    token_valid_for_request_environment
}

