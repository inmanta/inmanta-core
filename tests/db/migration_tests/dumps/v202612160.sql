--
-- PostgreSQL database dump
--

-- Dumped from database version 16.2 (Ubuntu 16.2-1.pgdg20.04+1)
-- Dumped by pg_dump version 16.2 (Ubuntu 16.2-1.pgdg20.04+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
--SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: auth_method; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.auth_method AS ENUM (
    'database',
    'oidc'
);


--
-- Name: change; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.change AS ENUM (
    'nochange',
    'created',
    'purged',
    'updated'
);


--
-- Name: non_deploying_resource_state; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.non_deploying_resource_state AS ENUM (
    'unavailable',
    'skipped',
    'dry',
    'deployed',
    'failed',
    'available',
    'cancelled',
    'undefined',
    'skipped_for_undefined',
    'non_compliant'
);


--
-- Name: notificationseverity; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.notificationseverity AS ENUM (
    'message',
    'info',
    'success',
    'warning',
    'error'
);


--
-- Name: resource_id_version_pair; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.resource_id_version_pair AS (
	resource_id character varying,
	version integer
);


--
-- Name: resourceaction_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.resourceaction_type AS ENUM (
    'store',
    'push',
    'pull',
    'deploy',
    'dryrun',
    'getfact',
    'other'
);


--
-- Name: resourcestate; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.resourcestate AS ENUM (
    'unavailable',
    'skipped',
    'dry',
    'deployed',
    'failed',
    'deploying',
    'available',
    'cancelled',
    'undefined',
    'skipped_for_undefined',
    'non_compliant'
);


--
-- Name: versionstate; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.versionstate AS ENUM (
    'success',
    'failed',
    'deploying',
    'pending'
);


SET default_tablespace = '';

--SET default_table_access_method = heap;

--
-- Name: agent; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent (
    environment uuid NOT NULL,
    name character varying NOT NULL COLLATE pg_catalog."C",
    paused boolean DEFAULT false,
    unpause_on_resume boolean
);


--
-- Name: agent_modules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_modules (
    cm_version integer NOT NULL,
    agent_name character varying NOT NULL COLLATE pg_catalog."C",
    inmanta_module_name character varying NOT NULL COLLATE pg_catalog."C",
    environment uuid NOT NULL
);


--
-- Name: compile; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.compile (
    id uuid NOT NULL,
    environment uuid NOT NULL,
    started timestamp with time zone,
    completed timestamp with time zone,
    requested timestamp with time zone,
    metadata jsonb,
    requested_environment_variables jsonb NOT NULL,
    do_export boolean,
    force_update boolean,
    success boolean,
    version integer,
    remote_id uuid,
    handled boolean,
    substitute_compile_id uuid,
    compile_data jsonb,
    partial boolean DEFAULT false,
    removed_resource_sets character varying[] DEFAULT ARRAY[]::character varying[] COLLATE pg_catalog."C",
    notify_failed_compile boolean,
    failed_compile_message character varying COLLATE pg_catalog."C",
    exporter_plugin character varying COLLATE pg_catalog."C",
    mergeable_environment_variables jsonb DEFAULT '{}'::jsonb NOT NULL,
    used_environment_variables jsonb,
    soft_delete boolean DEFAULT false NOT NULL,
    links jsonb DEFAULT '{}'::jsonb NOT NULL,
    reinstall_project_and_venv boolean DEFAULT false NOT NULL
);


--
-- Name: configurationmodel; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.configurationmodel (
    version integer NOT NULL,
    environment uuid NOT NULL,
    date timestamp with time zone,
    released boolean DEFAULT false,
    version_info jsonb,
    total integer DEFAULT 0,
    partial_base integer,
    pip_config jsonb,
    project_constraints character varying COLLATE pg_catalog."C"
);


--
-- Name: configurationmodel_modules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.configurationmodel_modules (
    environment uuid NOT NULL,
    cm_version integer NOT NULL,
    inmanta_module_name character varying NOT NULL COLLATE pg_catalog."C",
    inmanta_module_version character varying NOT NULL COLLATE pg_catalog."C",
    extras character varying[] DEFAULT ARRAY[]::character varying[] NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: discoveredresource; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.discoveredresource (
    environment uuid NOT NULL,
    discovered_resource_id character varying NOT NULL COLLATE pg_catalog."C",
    "values" jsonb NOT NULL,
    discovered_at timestamp with time zone NOT NULL,
    discovery_resource_id character varying NOT NULL COLLATE pg_catalog."C",
    resource_type character varying NOT NULL COLLATE pg_catalog."C",
    resource_id_value character varying NOT NULL COLLATE pg_catalog."C",
    agent character varying NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: dryrun; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dryrun (
    id uuid NOT NULL,
    environment uuid NOT NULL,
    model integer NOT NULL,
    date timestamp with time zone,
    total integer DEFAULT 0,
    resource_filter jsonb,
    context jsonb
);


--
-- Name: dryrun_resource; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dryrun_resource (
    dryrun_id uuid NOT NULL,
    resource_id character varying NOT NULL COLLATE pg_catalog."C",
    changes jsonb DEFAULT '{}'::jsonb NOT NULL,
    diff_status character varying COLLATE pg_catalog."C"
);


--
-- Name: environment; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.environment (
    id uuid NOT NULL,
    name character varying NOT NULL COLLATE pg_catalog."C",
    project uuid NOT NULL,
    repo_url character varying DEFAULT ''::character varying COLLATE pg_catalog."C",
    repo_branch character varying DEFAULT ''::character varying COLLATE pg_catalog."C",
    settings jsonb DEFAULT '{}'::jsonb,
    last_version integer DEFAULT 0,
    halted boolean DEFAULT false NOT NULL,
    description character varying(255) DEFAULT ''::character varying COLLATE pg_catalog."C",
    icon character varying(65535) DEFAULT ''::character varying COLLATE pg_catalog."C",
    is_marked_for_deletion boolean DEFAULT false
);


--
-- Name: environmentmetricsgauge; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.environmentmetricsgauge (
    environment uuid NOT NULL,
    metric_name character varying NOT NULL COLLATE pg_catalog."C",
    "timestamp" timestamp with time zone NOT NULL,
    count integer NOT NULL,
    category character varying DEFAULT '__None__'::character varying NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: environmentmetricstimer; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.environmentmetricstimer (
    environment uuid NOT NULL,
    metric_name character varying NOT NULL COLLATE pg_catalog."C",
    "timestamp" timestamp with time zone NOT NULL,
    count integer NOT NULL,
    value double precision NOT NULL,
    category character varying DEFAULT '__None__'::character varying NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: file; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.file (
    content_hash character varying NOT NULL COLLATE pg_catalog."C",
    content bytea NOT NULL
);


--
-- Name: inmanta_module; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inmanta_module (
    name character varying NOT NULL COLLATE pg_catalog."C",
    version character varying NOT NULL COLLATE pg_catalog."C",
    environment uuid NOT NULL,
    requirements character varying[] DEFAULT ARRAY[]::character varying[] NOT NULL COLLATE pg_catalog."C",
    editable_install boolean
);


--
-- Name: inmanta_user; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inmanta_user (
    id uuid NOT NULL,
    username character varying NOT NULL COLLATE pg_catalog."C",
    password_hash character varying NOT NULL COLLATE pg_catalog."C",
    auth_method public.auth_method NOT NULL,
    is_admin boolean DEFAULT false NOT NULL
);


--
-- Name: module_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.module_files (
    inmanta_module_name character varying NOT NULL COLLATE pg_catalog."C",
    inmanta_module_version character varying NOT NULL COLLATE pg_catalog."C",
    environment uuid NOT NULL,
    file_content_hash character varying NOT NULL COLLATE pg_catalog."C",
    path character varying NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: notification; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification (
    id uuid NOT NULL,
    environment uuid NOT NULL,
    created timestamp with time zone NOT NULL,
    title character varying NOT NULL COLLATE pg_catalog."C",
    message character varying NOT NULL COLLATE pg_catalog."C",
    severity public.notificationseverity DEFAULT 'message'::public.notificationseverity,
    uri character varying COLLATE pg_catalog."C",
    read boolean DEFAULT false NOT NULL,
    cleared boolean DEFAULT false NOT NULL,
    compile_id uuid
);


--
-- Name: parameter; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.parameter (
    id uuid NOT NULL,
    name character varying NOT NULL COLLATE pg_catalog."C",
    value character varying DEFAULT ''::character varying NOT NULL COLLATE pg_catalog."C",
    environment uuid NOT NULL,
    resource_id character varying DEFAULT ''::character varying COLLATE pg_catalog."C",
    source character varying NOT NULL COLLATE pg_catalog."C",
    updated timestamp with time zone,
    metadata jsonb,
    expires boolean DEFAULT true NOT NULL
);


--
-- Name: project; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.project (
    id uuid NOT NULL,
    name character varying NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: report; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.report (
    id uuid NOT NULL,
    started timestamp with time zone NOT NULL,
    completed timestamp with time zone,
    command character varying NOT NULL COLLATE pg_catalog."C",
    name character varying NOT NULL COLLATE pg_catalog."C",
    errstream character varying DEFAULT ''::character varying COLLATE pg_catalog."C",
    outstream character varying DEFAULT ''::character varying COLLATE pg_catalog."C",
    returncode integer,
    compile uuid NOT NULL
);


--
-- Name: resource; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resource (
    environment uuid NOT NULL,
    resource_id character varying NOT NULL COLLATE pg_catalog."C",
    agent character varying NOT NULL COLLATE pg_catalog."C",
    attributes jsonb,
    attribute_hash character varying COLLATE pg_catalog."C",
    resource_type character varying NOT NULL COLLATE pg_catalog."C",
    resource_id_value character varying NOT NULL COLLATE pg_catalog."C",
    is_undefined boolean DEFAULT false,
    resource_set uuid NOT NULL
);


--
-- Name: resource_diff; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resource_diff (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    environment uuid NOT NULL,
    resource_id character varying NOT NULL COLLATE pg_catalog."C",
    diff jsonb NOT NULL,
    created timestamp with time zone NOT NULL
);


--
-- Name: resource_persistent_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resource_persistent_state (
    environment uuid NOT NULL,
    resource_id character varying NOT NULL COLLATE pg_catalog."C",
    last_handler_run_at timestamp with time zone,
    last_success timestamp with time zone,
    last_produced_events timestamp with time zone,
    last_deployed_attribute_hash character varying COLLATE pg_catalog."C",
    last_deployed_version integer,
    last_non_deploying_status public.non_deploying_resource_state DEFAULT 'available'::public.non_deploying_resource_state NOT NULL,
    resource_type character varying NOT NULL COLLATE pg_catalog."C",
    agent character varying NOT NULL COLLATE pg_catalog."C",
    resource_id_value character varying NOT NULL COLLATE pg_catalog."C",
    current_intent_attribute_hash character varying COLLATE pg_catalog."C",
    is_undefined boolean NOT NULL,
    last_handler_run character varying NOT NULL COLLATE pg_catalog."C",
    blocked character varying NOT NULL COLLATE pg_catalog."C",
    is_deploying boolean DEFAULT false,
    created timestamp with time zone NOT NULL,
    last_handler_run_compliant boolean,
    non_compliant_diff uuid,
    orphaned_after integer
);


--
-- Name: resource_set; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resource_set (
    environment uuid NOT NULL,
    id uuid NOT NULL,
    name character varying COLLATE pg_catalog."C"
);


--
-- Name: resource_set_configuration_model; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resource_set_configuration_model (
    environment uuid NOT NULL,
    model integer NOT NULL,
    resource_set uuid NOT NULL
);


--
-- Name: resourceaction; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resourceaction (
    action_id uuid NOT NULL,
    action public.resourceaction_type NOT NULL,
    started timestamp with time zone NOT NULL,
    finished timestamp with time zone,
    messages jsonb[],
    status public.resourcestate DEFAULT 'available'::public.resourcestate,
    changes jsonb DEFAULT '{}'::jsonb,
    change public.change,
    environment uuid NOT NULL,
    version integer NOT NULL,
    resource_version_ids character varying[] NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: resourceaction_resource; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resourceaction_resource (
    environment uuid NOT NULL,
    resource_action_id uuid NOT NULL,
    resource_id character varying NOT NULL COLLATE pg_catalog."C",
    resource_version integer NOT NULL
);


--
-- Name: role; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.role (
    id uuid NOT NULL,
    name character varying NOT NULL COLLATE pg_catalog."C"
);


--
-- Name: role_assignment; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.role_assignment (
    user_id uuid NOT NULL,
    environment uuid NOT NULL,
    role_id uuid NOT NULL
);


--
-- Name: scheduler; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduler (
    environment uuid NOT NULL,
    last_processed_model_version integer
);


--
-- Name: schedulersession; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schedulersession (
    hostname character varying NOT NULL COLLATE pg_catalog."C",
    environment uuid NOT NULL,
    first_seen timestamp with time zone,
    expired timestamp with time zone,
    sid uuid NOT NULL
);


--
-- Name: schemamanager; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schemamanager (
    name character varying NOT NULL COLLATE pg_catalog."C",
    installed_versions integer[]
);


--
-- Name: token; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.token (
    jti uuid NOT NULL,
    created_by character varying COLLATE pg_catalog."C",
    client_types character varying[] DEFAULT ARRAY[]::character varying[] NOT NULL COLLATE pg_catalog."C",
    environment uuid,
    issued_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone,
    last_used timestamp with time zone,
    revoked_at timestamp with time zone
);


--
-- Name: unknownparameter; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.unknownparameter (
    id uuid NOT NULL,
    name character varying NOT NULL COLLATE pg_catalog."C",
    environment uuid NOT NULL,
    source character varying NOT NULL COLLATE pg_catalog."C",
    resource_id character varying DEFAULT ''::character varying COLLATE pg_catalog."C",
    version integer NOT NULL,
    metadata jsonb,
    resolved boolean DEFAULT false
);


--
-- Data for Name: agent; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.agent (environment, name, paused, unpause_on_resume) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	$__scheduler	f	\N
87b7caf6-8a9c-47ea-88d1-086e48633655	$__scheduler	f	\N
ca1a4517-9665-4152-8de9-a63680b1bd05	$__scheduler	f	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	localhost	f	\N
87b7caf6-8a9c-47ea-88d1-086e48633655	localhost	f	\N
87b7caf6-8a9c-47ea-88d1-086e48633655	internal	f	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	agent3	f	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	agent2	f	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	agent1	t	t
6991a89d-9da8-47a4-a862-cb6322eefea8	$__scheduler	t	t
11dc7433-98c9-4e06-9e39-16517ce38075	$__scheduler	f	\N
\.


--
-- Data for Name: agent_modules; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.agent_modules (cm_version, agent_name, inmanta_module_name, environment) FROM stdin;
1	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
1	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
1	internal	std	87b7caf6-8a9c-47ea-88d1-086e48633655
1	localhost	fs	87b7caf6-8a9c-47ea-88d1-086e48633655
2	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
2	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
3	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
3	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
4	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
4	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
5	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
5	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
6	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
6	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
7	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
7	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
8	localhost	fs	db3f3b05-7d6e-4134-bfae-d934043f2587
8	localhost	std	db3f3b05-7d6e-4134-bfae-d934043f2587
\.


--
-- Data for Name: compile; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.compile (id, environment, started, completed, requested, metadata, requested_environment_variables, do_export, force_update, success, version, remote_id, handled, substitute_compile_id, compile_data, partial, removed_resource_sets, notify_failed_compile, failed_compile_message, exporter_plugin, mergeable_environment_variables, used_environment_variables, soft_delete, links, reinstall_project_and_venv) FROM stdin;
19f62ee5-f666-4b7b-9f28-a203c9a5a0ab	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:57:54.599463+01	2026-12-16 09:58:11.505232+01	2026-12-16 09:57:54.588598+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	t	t	1	71ed691f-c682-43c5-a0db-11bfcc5ea1b2	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{}	f	{}	f
e6745710-c09b-4fc9-8930-ba713e6ff691	87b7caf6-8a9c-47ea-88d1-086e48633655	2026-12-16 09:58:11.782792+01	2026-12-16 09:58:49.329503+01	2026-12-16 09:58:11.767491+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	t	t	1	79bc2ebc-feaf-4417-bda8-adcbf50bbab7	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{}	f	{}	f
d2f34673-79fc-4bb6-9b30-5c359dd48d16	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:49.498755+01	2026-12-16 09:58:50.062542+01	2026-12-16 09:58:49.489437+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	f	t	2	876f31e1-b16d-4701-bbe9-07e0b33972a1	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{}	f	{}	f
2319b247-d85e-416d-a815-d2d4f60d9d31	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:50.165052+01	2026-12-16 09:58:50.728015+01	2026-12-16 09:58:50.144912+01	{}	{"add_one_resource": "true"}	t	f	t	3	7a0f3873-602f-4a6b-9ad2-fd2905d53275	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{"add_one_resource": "true"}	f	{}	f
6ec69482-8daf-4d5c-b401-d0a8c37db9e1	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:50.919017+01	2026-12-16 09:58:51.49914+01	2026-12-16 09:58:50.913653+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	f	t	4	2f12ccfd-10a8-4afd-9788-6bcfba04b12f	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{}	f	{}	f
bf7a124c-3203-4d34-b386-6b847586a23c	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:51.600976+01	2026-12-16 09:58:52.183861+01	2026-12-16 09:58:51.581771+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	f	t	5	7bdd2ef9-135e-4112-a017-32ccf4fdf0a9	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{}	f	{}	f
35b272a2-b894-4598-81cc-6435bf5ff34c	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:52.287681+01	2026-12-16 09:59:03.349959+01	2026-12-16 09:58:52.232753+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	t	t	6	17b89139-5e7d-4078-b545-c83e38294ecd	t	\N	{"errors": []}	f	{}	\N	\N	\N	{}	{}	f	{}	f
8d535a7a-7d89-484b-adc7-672b1d298080	11dc7433-98c9-4e06-9e39-16517ce38075	2026-12-16 09:59:04.369281+01	2026-12-16 09:59:04.370955+01	2026-12-16 09:59:04.360789+01	{"type": "api", "message": "Recompile trigger through API call"}	{}	t	t	f	\N	ceeda00a-d507-4307-b9e9-73b6e0c75b03	t	\N	\N	f	{}	\N	\N	\N	{}	{}	f	{}	f
\.


--
-- Data for Name: configurationmodel; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.configurationmodel (version, environment, date, released, version_info, total, partial_base, pip_config, project_constraints) FROM stdin;
3	6991a89d-9da8-47a4-a862-cb6322eefea8	2026-12-16 09:59:04.233071+01	f	\N	7	\N	\N	\N
1	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:11.48731+01	t	{"export_metadata": {"type": "api", "message": "Recompile trigger through API call", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	1	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	
1	87b7caf6-8a9c-47ea-88d1-086e48633655	2026-12-16 09:58:49.313211+01	t	{"export_metadata": {"type": "api", "message": "Recompile trigger through API call", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	2	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	inmanta-module-std<8
2	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:50.041465+01	f	{"export_metadata": {"type": "api", "message": "Recompile trigger through API call", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	1	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	
3	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:50.711728+01	t	{"export_metadata": {"type": "manual", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	2	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	
4	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:51.489328+01	t	{"export_metadata": {"type": "api", "message": "Recompile trigger through API call", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	1	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	
5	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:58:52.17521+01	f	{"export_metadata": {"type": "api", "message": "Recompile trigger through API call", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	1	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	
6	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:59:03.338352+01	f	{"export_metadata": {"type": "api", "message": "Recompile trigger through API call", "cli-user": "hugo", "hostname": "hugo-Latitude-5421", "inmanta:compile:state": "success"}}	1	\N	{"pre": null, "index-url": null, "extra-index-url": [], "use-system-config": true}	
7	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:59:03.402268+01	t	\N	3	6	\N	\N
8	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:59:03.576125+01	t	\N	2	7	\N	\N
1	6991a89d-9da8-47a4-a862-cb6322eefea8	2026-12-16 09:59:03.884299+01	t	\N	6	\N	\N	\N
2	6991a89d-9da8-47a4-a862-cb6322eefea8	2026-12-16 09:59:04.071601+01	t	\N	9	\N	\N	\N
\.


--
-- Data for Name: configurationmodel_modules; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.configurationmodel_modules (environment, cm_version, inmanta_module_name, inmanta_module_version, extras) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	1	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	1	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	1	fs	1.2.1	{}
87b7caf6-8a9c-47ea-88d1-086e48633655	1	mitogen	0.2.5	{}
87b7caf6-8a9c-47ea-88d1-086e48633655	1	std	7.0.0	{}
87b7caf6-8a9c-47ea-88d1-086e48633655	1	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	2	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	2	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	2	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	3	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	3	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	3	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	4	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	4	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	4	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	5	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	5	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	5	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	6	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	6	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	6	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	7	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	7	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	7	std	9.0.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	8	fs	1.2.1	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	8	mitogen	0.2.5	{}
db3f3b05-7d6e-4134-bfae-d934043f2587	8	std	9.0.1	{}
\.


--
-- Data for Name: discoveredresource; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.discoveredresource (environment, discovered_resource_id, "values", discovered_at, discovery_resource_id, resource_type, resource_id_value, agent) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	discovery::Discovered[myagent,name=discovered]	{}	2026-12-16 09:59:04.237343+01	discovery::Discovery[discovery,name=discoverer]	discovery::Discovered	discovered	myagent
db3f3b05-7d6e-4134-bfae-d934043f2587	discovery::deep::submod::Dis-co-ve-red[my-agent,name=NameWithSpecial!,[::#&^@chars]	{}	2026-12-16 09:59:04.237363+01	discovery::Discovery[discovery,name=discoverer]	discovery::deep::submod::Dis-co-ve-red	NameWithSpecial!,[::#&^@chars	my-agent
\.


--
-- Data for Name: dryrun; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.dryrun (id, environment, model, date, total, resource_filter, context) FROM stdin;
91bf8774-1a1e-4048-ad43-1e6a760b2392	6991a89d-9da8-47a4-a862-cb6322eefea8	1	2026-12-16 09:59:04.049231+01	6	\N	\N
\.


--
-- Data for Name: dryrun_resource; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.dryrun_resource (dryrun_id, resource_id, changes, diff_status) FROM stdin;
91bf8774-1a1e-4048-ad43-1e6a760b2392	test::Resource[agent1,key=key4]	{}	undefined
91bf8774-1a1e-4048-ad43-1e6a760b2392	test::Fail[agent1,key=key2]	{"value": {"current": null, "desired": "val2"}, "purged": {"current": true, "desired": false}}	\N
91bf8774-1a1e-4048-ad43-1e6a760b2392	test::Resource[agent1,key=key1]	{}	\N
91bf8774-1a1e-4048-ad43-1e6a760b2392	test::Resource[agent1,key=key3]	{"value": {"current": null, "desired": "val3"}, "purged": {"current": true, "desired": false}}	\N
91bf8774-1a1e-4048-ad43-1e6a760b2392	test::Resource[agent1,key=key5]	{"value": {"current": null, "desired": "val5"}, "purged": {"current": true, "desired": false}}	\N
91bf8774-1a1e-4048-ad43-1e6a760b2392	test::Resource[agent1,key=key6]	{}	\N
\.


--
-- Data for Name: environment; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.environment (id, name, project, repo_url, repo_branch, settings, last_version, halted, description, icon, is_marked_for_deletion) FROM stdin;
ca1a4517-9665-4152-8de9-a63680b1bd05	dev-2	d893f89d-3f5b-477a-a680-cdb65d411c17			{"settings": {"auto_deploy": {"value": true, "protected": false, "protected_by": null}, "server_compile": {"value": true, "protected": false, "protected_by": null}, "auto_full_compile": {"value": "", "protected": false, "protected_by": null}, "recompile_backoff": {"value": 0.1, "protected": false, "protected_by": null}, "autostart_on_start": {"value": true, "protected": false, "protected_by": null}, "protected_environment": {"value": false, "protected": false, "protected_by": null}, "notification_retention": {"value": 365, "protected": false, "protected_by": null}, "redeploy_failed_on_export": {"value": false, "protected": false, "protected_by": null}, "available_versions_to_keep": {"value": 100, "protected": false, "protected_by": null}, "environment_metrics_retention": {"value": 336, "protected": false, "protected_by": null}, "reset_deploy_progress_on_start": {"value": false, "protected": false, "protected_by": null}, "resource_action_logs_retention": {"value": 7, "protected": false, "protected_by": null}, "autostart_agent_deploy_interval": {"value": "600", "protected": false, "protected_by": null}, "autostart_agent_repair_interval": {"value": "86400", "protected": false, "protected_by": null}}}	0	f			f
db3f3b05-7d6e-4134-bfae-d934043f2587	dev-1	d893f89d-3f5b-477a-a680-cdb65d411c17			{"settings": {"auto_deploy": {"value": false, "protected": false, "protected_by": null}, "server_compile": {"value": true, "protected": false, "protected_by": null}, "auto_full_compile": {"value": "", "protected": false, "protected_by": null}, "recompile_backoff": {"value": 0.1, "protected": false, "protected_by": null}, "autostart_on_start": {"value": true, "protected": false, "protected_by": null}, "protected_environment": {"value": false, "protected": false, "protected_by": null}, "notification_retention": {"value": 365, "protected": false, "protected_by": null}, "redeploy_failed_on_export": {"value": false, "protected": false, "protected_by": null}, "available_versions_to_keep": {"value": 100, "protected": false, "protected_by": null}, "environment_metrics_retention": {"value": 336, "protected": false, "protected_by": null}, "reset_deploy_progress_on_start": {"value": false, "protected": false, "protected_by": null}, "resource_action_logs_retention": {"value": 7, "protected": false, "protected_by": null}, "autostart_agent_deploy_interval": {"value": "0", "protected": false, "protected_by": null}, "autostart_agent_repair_interval": {"value": "600", "protected": false, "protected_by": null}}}	8	f			f
11dc7433-98c9-4e06-9e39-16517ce38075	dev-4	d893f89d-3f5b-477a-a680-cdb65d411c17			{"settings": {"auto_deploy": {"value": true, "protected": false, "protected_by": null}, "server_compile": {"value": true, "protected": false, "protected_by": null}, "auto_full_compile": {"value": "", "protected": false, "protected_by": null}, "recompile_backoff": {"value": 0.1, "protected": false, "protected_by": null}, "autostart_on_start": {"value": true, "protected": false, "protected_by": null}, "protected_environment": {"value": false, "protected": false, "protected_by": null}, "notification_retention": {"value": 365, "protected": false, "protected_by": null}, "redeploy_failed_on_export": {"value": false, "protected": false, "protected_by": null}, "available_versions_to_keep": {"value": 100, "protected": false, "protected_by": null}, "environment_metrics_retention": {"value": 336, "protected": false, "protected_by": null}, "reset_deploy_progress_on_start": {"value": false, "protected": false, "protected_by": null}, "resource_action_logs_retention": {"value": 7, "protected": false, "protected_by": null}, "autostart_agent_deploy_interval": {"value": "600", "protected": false, "protected_by": null}, "autostart_agent_repair_interval": {"value": "86400", "protected": false, "protected_by": null}}}	0	f			f
87b7caf6-8a9c-47ea-88d1-086e48633655	dev-1-twin	d893f89d-3f5b-477a-a680-cdb65d411c17			{"settings": {"auto_deploy": {"value": false, "protected": false, "protected_by": null}, "server_compile": {"value": true, "protected": false, "protected_by": null}, "auto_full_compile": {"value": "", "protected": false, "protected_by": null}, "recompile_backoff": {"value": 0.1, "protected": false, "protected_by": null}, "autostart_on_start": {"value": true, "protected": false, "protected_by": null}, "protected_environment": {"value": false, "protected": false, "protected_by": null}, "notification_retention": {"value": 365, "protected": false, "protected_by": null}, "redeploy_failed_on_export": {"value": false, "protected": false, "protected_by": null}, "available_versions_to_keep": {"value": 100, "protected": false, "protected_by": null}, "environment_metrics_retention": {"value": 336, "protected": false, "protected_by": null}, "reset_deploy_progress_on_start": {"value": false, "protected": false, "protected_by": null}, "resource_action_logs_retention": {"value": 7, "protected": false, "protected_by": null}, "autostart_agent_deploy_interval": {"value": "0", "protected": false, "protected_by": null}, "autostart_agent_repair_interval": {"value": "600", "protected": false, "protected_by": null}}}	1	f			f
6991a89d-9da8-47a4-a862-cb6322eefea8	dev-3	d893f89d-3f5b-477a-a680-cdb65d411c17			{"settings": {"auto_deploy": {"value": false, "protected": false, "protected_by": null}, "server_compile": {"value": true, "protected": false, "protected_by": null}, "auto_full_compile": {"value": "", "protected": false, "protected_by": null}, "recompile_backoff": {"value": 0.1, "protected": false, "protected_by": null}, "autostart_on_start": {"value": true, "protected": false, "protected_by": null}, "protected_environment": {"value": false, "protected": false, "protected_by": null}, "notification_retention": {"value": 365, "protected": false, "protected_by": null}, "redeploy_failed_on_export": {"value": false, "protected": false, "protected_by": null}, "available_versions_to_keep": {"value": 100, "protected": false, "protected_by": null}, "environment_metrics_retention": {"value": 336, "protected": false, "protected_by": null}, "reset_deploy_progress_on_start": {"value": false, "protected": false, "protected_by": null}, "resource_action_logs_retention": {"value": 7, "protected": false, "protected_by": null}, "autostart_agent_deploy_interval": {"value": "0", "protected": false, "protected_by": null}, "autostart_agent_repair_interval": {"value": "600", "protected": false, "protected_by": null}}}	3	t			f
\.


--
-- Data for Name: environmentmetricsgauge; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.environmentmetricsgauge (environment, metric_name, "timestamp", count, category) FROM stdin;
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	2	unavailable
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	1	unavailable
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	skipped
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	skipped
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	dry
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	dry
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	dry
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	deployed
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	deployed
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	deployed
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	failed
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	failed
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	failed
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	deploying
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	deploying
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	deploying
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	available
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	available
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	available
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	cancelled
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	cancelled
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	cancelled
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	undefined
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	undefined
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	undefined
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	skipped_for_undefined
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	skipped_for_undefined
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	skipped_for_undefined
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	non_compliant
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.resource_count	2026-12-16 09:58:54.329106+01	0	non_compliant
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	unavailable
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.resource_count	2026-12-16 09:58:54.329106+01	0	non_compliant
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.resource_count	2026-12-16 09:58:54.329106+01	0	skipped
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.agent_count	2026-12-16 09:58:54.329106+01	0	down
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.agent_count	2026-12-16 09:58:54.329106+01	0	paused
87b7caf6-8a9c-47ea-88d1-086e48633655	resource.agent_count	2026-12-16 09:58:54.329106+01	2	up
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.agent_count	2026-12-16 09:58:54.329106+01	0	down
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.agent_count	2026-12-16 09:58:54.329106+01	0	paused
ca1a4517-9665-4152-8de9-a63680b1bd05	resource.agent_count	2026-12-16 09:58:54.329106+01	0	up
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.agent_count	2026-12-16 09:58:54.329106+01	0	down
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.agent_count	2026-12-16 09:58:54.329106+01	0	paused
db3f3b05-7d6e-4134-bfae-d934043f2587	resource.agent_count	2026-12-16 09:58:54.329106+01	1	up
\.


--
-- Data for Name: environmentmetricstimer; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.environmentmetricstimer (environment, metric_name, "timestamp", count, value, category) FROM stdin;
87b7caf6-8a9c-47ea-88d1-086e48633655	orchestrator.compile_waiting_time	2026-12-16 09:58:54.329106+01	1	0.015301	__None__
db3f3b05-7d6e-4134-bfae-d934043f2587	orchestrator.compile_waiting_time	2026-12-16 09:58:54.329106+01	6	0.11982	__None__
87b7caf6-8a9c-47ea-88d1-086e48633655	orchestrator.compile_time	2026-12-16 09:58:54.329106+01	1	37.546711	__None__
db3f3b05-7d6e-4134-bfae-d934043f2587	orchestrator.compile_time	2026-12-16 09:58:54.329106+01	5	19.195527	__None__
\.


--
-- Data for Name: file; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.file (content_hash, content) FROM stdin;
7110eda4d09e062aa5e4a390b0a572ac0d2c0220	\\x31323334
a94a8fe5ccb19ba61c4c0873d391e987982fbbd3	\\x74657374
\.


--
-- Data for Name: inmanta_module; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.inmanta_module (name, version, environment, requirements, editable_install) FROM stdin;
mitogen	0.2.5	db3f3b05-7d6e-4134-bfae-d934043f2587	{}	f
std	9.0.1	db3f3b05-7d6e-4134-bfae-d934043f2587	{}	f
fs	1.2.1	db3f3b05-7d6e-4134-bfae-d934043f2587	{}	f
mitogen	0.2.5	87b7caf6-8a9c-47ea-88d1-086e48633655	{}	f
std	7.0.0	87b7caf6-8a9c-47ea-88d1-086e48633655	{}	f
fs	1.2.1	87b7caf6-8a9c-47ea-88d1-086e48633655	{}	f
\.


--
-- Data for Name: inmanta_user; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.inmanta_user (id, username, password_hash, auth_method, is_admin) FROM stdin;
\.


--
-- Data for Name: module_files; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.module_files (inmanta_module_name, inmanta_module_version, environment, file_content_hash, path) FROM stdin;
\.


--
-- Data for Name: notification; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.notification (id, environment, created, title, message, severity, uri, read, cleared, compile_id) FROM stdin;
1bb48a64-32fa-4de2-aae1-a3b78f09e33c	11dc7433-98c9-4e06-9e39-16517ce38075	2026-12-16 09:59:04.372399+01	Compilation failed	An exporting compile has failed	error	/api/v2/compilereport/8d535a7a-7d89-484b-adc7-672b1d298080	f	f	8d535a7a-7d89-484b-adc7-672b1d298080
\.


--
-- Data for Name: parameter; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.parameter (id, name, value, environment, resource_id, source, updated, metadata, expires) FROM stdin;
b299298a-0651-456c-b1e7-4e547b0d90ea	fact1	value1	db3f3b05-7d6e-4134-bfae-d934043f2587	std::testing::NullResource[localhost,name=test1]	fact	2026-12-16 09:58:51.566394+01	{}	f
a200882a-bccd-4e71-be6c-422fdbc0888f	fact2	value2	db3f3b05-7d6e-4134-bfae-d934043f2587	std::testing::NullResource[localhost,name=test2]	fact	2026-12-16 09:58:51.56941+01	{}	t
3ec742c3-1227-4519-b1a0-fbf817e82abb	fact3	value3	db3f3b05-7d6e-4134-bfae-d934043f2587	std::testing::NullResource[localhost,name=test3]	fact	2026-12-16 09:58:51.572077+01	{}	t
22c4b1f2-8c76-4ed9-8b38-f09f02cef69c	parameter1	value1	db3f3b05-7d6e-4134-bfae-d934043f2587		fact	2026-12-16 09:58:51.574655+01	{}	f
0e19e88c-3d9f-434d-915e-230648fb7cc8	parameter2	value2	db3f3b05-7d6e-4134-bfae-d934043f2587		fact	2026-12-16 09:58:51.577065+01	{}	f
1c9180a4-364e-4d00-854f-34652fb0a94a	parameter3	value3	db3f3b05-7d6e-4134-bfae-d934043f2587		fact	2026-12-16 09:58:51.579437+01	{}	f
\.


--
-- Data for Name: project; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.project (id, name) FROM stdin;
d893f89d-3f5b-477a-a680-cdb65d411c17	project-test-a
\.


--
-- Data for Name: report; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.report (id, started, completed, command, name, errstream, outstream, returncode, compile) FROM stdin;
ad7790b3-0a12-4ad0-a83e-af0499592339	2026-12-16 09:57:54.600229+01	2026-12-16 09:57:54.603369+01		Init		Using extra environment variables during compile \n	0	19f62ee5-f666-4b7b-9f28-a203c9a5a0ab
5c8d037c-8890-4e7a-be08-ddcda0b11fec	2026-12-16 09:57:54.603825+01	2026-12-16 09:57:54.618999+01		Venv check		Creating new venv at /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env-py3.14\n	0	19f62ee5-f666-4b7b-9f28-a203c9a5a0ab
d5e153b6-688a-47e2-a02c-7095ec5d54c6	2026-12-16 09:58:51.601399+01	2026-12-16 09:58:51.603722+01		Init		Using extra environment variables during compile \n	0	bf7a124c-3203-4d34-b386-6b847586a23c
467d0358-a8f6-475e-bafb-06d0fedd2d68	2026-12-16 09:57:54.621167+01	2026-12-16 09:57:54.935469+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m pip uninstall -y inmanta inmanta-service-orchestrator inmanta-core	Uninstall inmanta packages from the compiler venv	WARNING: Skipping inmanta as it is not installed.\nWARNING: Skipping inmanta-service-orchestrator as it is not installed.\n	Found existing installation: inmanta-core 20.1.0.dev0\nNot uninstalling inmanta-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\nCan't uninstall 'inmanta-core'. No files were found to uninstall.\n	0	19f62ee5-f666-4b7b-9f28-a203c9a5a0ab
c2f69b22-9700-48da-be52-41fb0c77a4f4	2026-12-16 09:57:54.935812+01	2026-12-16 09:58:10.9691+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv -X project update	Updating modules		inmanta.module           DEBUG   Module versions before installation:\n                                 std: 8.7.5\ninmanta.pip              DEBUG   Content of constraints files:\n                                     /tmp/tmpm43fno05:\n                                 Pip command: /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m pip install --upgrade --upgrade-strategy eager -c /tmp/tmpm43fno05 inmanta-module-fs inmanta-module-std inmanta-module-mitogen inmanta-module-std inmanta-core==20.1.0.dev0\ninmanta.pip              DEBUG   Looking in indexes: https://artifacts.internal.inmanta.com/inmanta/dev\ninmanta.pip              DEBUG   Collecting inmanta-module-fs\ninmanta.pip              DEBUG   Using cached inmanta_module_fs-1.2.1-py3-none-any.whl (13 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-module-std in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (8.7.5)\ninmanta.pip              DEBUG   Collecting inmanta-module-std\ninmanta.pip              DEBUG   Using cached inmanta_module_std-9.0.1-py3-none-any.whl (24 kB)\ninmanta.pip              DEBUG   Collecting inmanta-module-mitogen\ninmanta.pip              DEBUG   Using cached inmanta_module_mitogen-0.2.5-py3-none-any.whl (18 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-core==20.1.0.dev0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (20.1.0.dev0)\ninmanta.pip              DEBUG   Requirement already satisfied: asyncpg~=0.25 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.32.0)\ninmanta.pip              DEBUG   Requirement already satisfied: build~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.6.1)\ninmanta.pip              DEBUG   Requirement already satisfied: click-plugins~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.1.1.2)\ninmanta.pip              DEBUG   Requirement already satisfied: click<8.6,>=8.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (8.5.0)\ninmanta.pip              DEBUG   Collecting click<8.6,>=8.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached click-8.5.1-py3-none-any.whl (126 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: colorlog~=6.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.12.0)\ninmanta.pip              DEBUG   Requirement already satisfied: cookiecutter<3,>=1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.7.1)\ninmanta.pip              DEBUG   Requirement already satisfied: crontab<2.0,>=0.23 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.0.5)\ninmanta.pip              DEBUG   Requirement already satisfied: cryptography<51,>=36 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (50.0.2)\ninmanta.pip              DEBUG   Requirement already satisfied: docstring-parser<0.19,>=0.10 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.18.0)\ninmanta.pip              DEBUG   Requirement already satisfied: email-validator<3,>=1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.3.0)\ninmanta.pip              DEBUG   Collecting email-validator<3,>=1 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached email_validator-2.4.0-py3-none-any.whl (36 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: jinja2~=3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.1.6)\ninmanta.pip              DEBUG   Requirement already satisfied: more-itertools<12,>=8 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (11.1.0)\ninmanta.pip              DEBUG   Collecting more-itertools<12,>=8 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached more_itertools-11.2.1-py3-none-any.whl (74 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: packaging<26.4,>=21.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (26.3)\ninmanta.pip              DEBUG   Requirement already satisfied: pip>=21.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (26.2.1)\ninmanta.pip              DEBUG   Collecting pip>=21.3 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pip-26.3.1-py3-none-any.whl (2.0 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: ply~=3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.11)\ninmanta.pip              DEBUG   Requirement already satisfied: pydantic!=2.9.2,~=2.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.14.1)\ninmanta.pip              DEBUG   Collecting pydantic!=2.9.2,~=2.5 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pydantic-2.14.4-py3-none-any.whl (494 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: PyJWT~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.15.1)\ninmanta.pip              DEBUG   Requirement already satisfied: pynacl~=1.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.6.2)\ninmanta.pip              DEBUG   Requirement already satisfied: python-dateutil~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.9.0.post0)\ninmanta.pip              DEBUG   Requirement already satisfied: pyyaml~=6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.0.3)\ninmanta.pip              DEBUG   Collecting pyyaml~=6.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pyyaml-6.0.5-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl (820 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: texttable~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.7.0)\ninmanta.pip              DEBUG   Collecting texttable~=1.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached texttable-1.7.5-py2.py3-none-any.whl (11 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: tornado>6.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.5.10)\ninmanta.pip              DEBUG   Collecting tornado>6.5 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached tornado-6.6.2-cp311-abi3-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl (542 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: typing_inspect~=0.9 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: ruamel.yaml~=0.17 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.19.1)\ninmanta.pip              DEBUG   Requirement already satisfied: toml~=0.10 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.10.2)\ninmanta.pip              DEBUG   Requirement already satisfied: setproctitle~=1.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.3.8)\ninmanta.pip              DEBUG   Requirement already satisfied: SQLAlchemy~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.1.4)\ninmanta.pip              DEBUG   Collecting SQLAlchemy~=2.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached sqlalchemy-2.1.10-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl (4.7 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: strawberry-sqlalchemy-mapper<0.10,>=0.8 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: graphql-core<3.4,>=3.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.3.0)\ninmanta.pip              DEBUG   Collecting graphql-core<3.4,>=3.3 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached graphql_core-3.3.2-py3-none-any.whl (366 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: jsonpath-ng~=1.7 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.9.1)\ninmanta.pip              DEBUG   Collecting jsonpath-ng~=1.7 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached jsonpath_ng-1.18.0-py3-none-any.whl (85 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: requests[use_chardet_on_py3] in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.34.2)\ninmanta.pip              DEBUG   Requirement already satisfied: pyproject_hooks in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from build~=1.0->inmanta-core==20.1.0.dev0) (1.3.3)\ninmanta.pip              DEBUG   Requirement already satisfied: binaryornot>=0.4.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (0.6.0)\ninmanta.pip              DEBUG   Requirement already satisfied: python-slugify>=4.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (9.1.3)\ninmanta.pip              DEBUG   Collecting python-slugify>=4.0.0 (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached python_slugify-9.2.1-py3-none-any.whl (17 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: arrow in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (1.4.0)\ninmanta.pip              DEBUG   Requirement already satisfied: rich in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (15.0.0)\ninmanta.pip              DEBUG   Requirement already satisfied: cffi>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cryptography<51,>=36->inmanta-core==20.1.0.dev0) (2.1.1)\ninmanta.pip              DEBUG   Requirement already satisfied: dnspython>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from email-validator<3,>=1->inmanta-core==20.1.0.dev0) (2.9.0)\ninmanta.pip              DEBUG   Collecting dnspython>=2.0.0 (from email-validator<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached dnspython-2.9.2-py3-none-any.whl (360 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: idna>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from email-validator<3,>=1->inmanta-core==20.1.0.dev0) (3.20)\ninmanta.pip              DEBUG   Collecting idna>=2.0.0 (from email-validator<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached idna-3.22-py3-none-any.whl (70 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: MarkupSafe>=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from jinja2~=3.0->inmanta-core==20.1.0.dev0) (3.0.4)\ninmanta.pip              DEBUG   Requirement already satisfied: annotated-types>=0.6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (0.8.0)\ninmanta.pip              DEBUG   Collecting pydantic-core==2.50.5 (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pydantic_core-2.50.5-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl (2.3 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: typing-extensions>=4.16.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (4.16.0)\ninmanta.pip              DEBUG   Requirement already satisfied: typing-inspection>=0.4.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (0.4.4)\ninmanta.pip              DEBUG   Collecting typing-inspection>=0.4.4 (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached typing_inspection-0.4.5-py3-none-any.whl (14 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: six>=1.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from python-dateutil~=2.0->inmanta-core==20.1.0.dev0) (1.17.0)\ninmanta.pip              DEBUG   Requirement already satisfied: greenlet>=3.0.0rc1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (3.5.6)\ninmanta.pip              DEBUG   Requirement already satisfied: sentinel<1.1,>=0.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (1.0.0)\ninmanta.pip              DEBUG   Requirement already satisfied: sqlakeyset<3.0.0,>=2.0.1695177552 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (2.0.1787969905)\ninmanta.pip              DEBUG   Collecting sqlakeyset<3.0.0,>=2.0.1695177552 (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached sqlakeyset-2.0.1796008381-py3-none-any.whl (27 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: strawberry-graphql>=0.288.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (0.333.0)\ninmanta.pip              DEBUG   Collecting strawberry-graphql>=0.288.0 (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached strawberry_graphql-0.345.4-py3-none-any.whl (406 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: mypy-extensions>=0.3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from typing_inspect~=0.9->inmanta-core==20.1.0.dev0) (1.1.0)\ninmanta.pip              DEBUG   Collecting mypy-extensions>=0.3.0 (from typing_inspect~=0.9->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached mypy_extensions-1.2.0-py3-none-any.whl (5.1 kB)\ninmanta.pip              DEBUG   Collecting mitogen (from inmanta-module-mitogen)\ninmanta.pip              DEBUG   Using cached mitogen-0.3.55-py2.py3-none-any.whl (294 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: pycparser in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cffi>=2.0.0->cryptography<51,>=36->inmanta-core==20.1.0.dev0) (3.11)\ninmanta.pip              DEBUG   Collecting pycparser (from cffi>=2.0.0->cryptography<51,>=36->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pycparser-3.12-py3-none-any.whl (62 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: text-unidecode>=1.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from python-slugify>=4.0.0->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (1.3)\ninmanta.pip              DEBUG   Requirement already satisfied: charset_normalizer<4,>=2 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (3.5.2)\ninmanta.pip              DEBUG   Collecting charset_normalizer<4,>=2 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached charset_normalizer-3.5.3-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl (257 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: urllib3<3,>=1.26 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (2.8.0)\ninmanta.pip              DEBUG   Collecting urllib3<3,>=1.26 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached urllib3-2.8.1-py3-none-any.whl (137 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: certifi>=2023.5.7 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (2026.7.22)\ninmanta.pip              DEBUG   Collecting certifi>=2023.5.7 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached certifi-2026.11.20-py3-none-any.whl (127 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: cross-web>=0.6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-graphql>=0.288.0->strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (0.7.0)\ninmanta.pip              DEBUG   Collecting cross-web>=0.6.0 (from strawberry-graphql>=0.288.0->strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached cross_web-0.9.0-py3-none-any.whl (27 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: tzdata in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from arrow->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (2026.5)\ninmanta.pip              DEBUG   Collecting tzdata (from arrow->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached tzdata-2026.6-py2.py3-none-any.whl (348 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: chardet<8,>=3.0.2 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (7.6.0)\ninmanta.pip              DEBUG   Collecting chardet<8,>=3.0.2 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached chardet-7.7.0-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl (1.7 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: markdown-it-py>=2.2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (4.2.0)\ninmanta.pip              DEBUG   Collecting markdown-it-py>=2.2.0 (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached markdown_it_py-4.3.0-py3-none-any.whl (96 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: pygments<3.0.0,>=2.13.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (2.21.0)\ninmanta.pip              DEBUG   Requirement already satisfied: mdurl~=0.1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from markdown-it-py>=2.2.0->rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (0.1.2)\ninmanta.pip              DEBUG   Installing collected packages: texttable, urllib3, tzdata, typing-inspection, tornado, SQLAlchemy, pyyaml, python-slugify, pydantic-core, pycparser, pip, mypy-extensions, more-itertools, mitogen, markdown-it-py, jsonpath-ng, idna, graphql-core, dnspython, cross-web, click, charset_normalizer, chardet, certifi, strawberry-graphql, sqlakeyset, pydantic, email-validator, inmanta-module-std, inmanta-module-mitogen, inmanta-module-fs\ninmanta.pip              DEBUG   Attempting uninstall: texttable\ninmanta.pip              DEBUG   Found existing installation: texttable 1.7.0\ninmanta.pip              DEBUG   Not uninstalling texttable at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'texttable'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: urllib3\ninmanta.pip              DEBUG   Found existing installation: urllib3 2.8.0\ninmanta.pip              DEBUG   Not uninstalling urllib3 at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'urllib3'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: tzdata\ninmanta.pip              DEBUG   Found existing installation: tzdata 2026.5\ninmanta.pip              DEBUG   Not uninstalling tzdata at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'tzdata'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: typing-inspection\ninmanta.pip              DEBUG   Found existing installation: typing-inspection 0.4.4\ninmanta.pip              DEBUG   Not uninstalling typing-inspection at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'typing-inspection'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: tornado\ninmanta.pip              DEBUG   Found existing installation: tornado 6.5.10\ninmanta.pip              DEBUG   Not uninstalling tornado at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'tornado'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: SQLAlchemy\ninmanta.pip              DEBUG   Found existing installation: SQLAlchemy 2.1.4\ninmanta.pip              DEBUG   Not uninstalling sqlalchemy at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'SQLAlchemy'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pyyaml\ninmanta.pip              DEBUG   Found existing installation: PyYAML 6.0.3\ninmanta.pip              DEBUG   Not uninstalling pyyaml at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'PyYAML'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: python-slugify\ninmanta.pip              DEBUG   Found existing installation: python-slugify 9.1.3\ninmanta.pip              DEBUG   Not uninstalling python-slugify at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'python-slugify'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pydantic-core\ninmanta.pip              DEBUG   Found existing installation: pydantic_core 2.50.1\ninmanta.pip              DEBUG   Not uninstalling pydantic-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pydantic_core'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pycparser\ninmanta.pip              DEBUG   Found existing installation: pycparser 3.11\ninmanta.pip              DEBUG   Not uninstalling pycparser at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pycparser'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pip\ninmanta.pip              DEBUG   Found existing installation: pip 26.2.1\ninmanta.pip              DEBUG   Not uninstalling pip at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pip'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: mypy-extensions\ninmanta.pip              DEBUG   Found existing installation: mypy_extensions 1.1.0\ninmanta.pip              DEBUG   Not uninstalling mypy-extensions at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'mypy_extensions'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: more-itertools\ninmanta.pip              DEBUG   Found existing installation: more-itertools 11.1.0\ninmanta.pip              DEBUG   Not uninstalling more-itertools at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'more-itertools'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: markdown-it-py\ninmanta.pip              DEBUG   Found existing installation: markdown-it-py 4.2.0\ninmanta.pip              DEBUG   Not uninstalling markdown-it-py at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'markdown-it-py'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: jsonpath-ng\ninmanta.pip              DEBUG   Found existing installation: jsonpath-ng 1.9.1\ninmanta.pip              DEBUG   Not uninstalling jsonpath-ng at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'jsonpath-ng'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: idna\ninmanta.pip              DEBUG   Found existing installation: idna 3.20\ninmanta.pip              DEBUG   Not uninstalling idna at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'idna'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: graphql-core\ninmanta.pip              DEBUG   Found existing installation: graphql-core 3.3.0\ninmanta.pip              DEBUG   Not uninstalling graphql-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'graphql-core'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: dnspython\ninmanta.pip              DEBUG   Found existing installation: dnspython 2.9.0\ninmanta.pip              DEBUG   Not uninstalling dnspython at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'dnspython'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: cross-web\ninmanta.pip              DEBUG   Found existing installation: cross-web 0.7.0\ninmanta.pip              DEBUG   Not uninstalling cross-web at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'cross-web'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: click\ninmanta.pip              DEBUG   Found existing installation: click 8.5.0\ninmanta.pip              DEBUG   Not uninstalling click at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'click'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: charset_normalizer\ninmanta.pip              DEBUG   Found existing installation: charset-normalizer 3.5.2\ninmanta.pip              DEBUG   Not uninstalling charset-normalizer at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'charset-normalizer'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: chardet\ninmanta.pip              DEBUG   Found existing installation: chardet 7.6.0\ninmanta.pip              DEBUG   Not uninstalling chardet at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'chardet'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: certifi\ninmanta.pip              DEBUG   Found existing installation: certifi 2026.7.22\ninmanta.pip              DEBUG   Not uninstalling certifi at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'certifi'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: strawberry-graphql\ninmanta.pip              DEBUG   Found existing installation: strawberry-graphql 0.333.0\ninmanta.pip              DEBUG   Not uninstalling strawberry-graphql at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'strawberry-graphql'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: sqlakeyset\ninmanta.pip              DEBUG   Found existing installation: sqlakeyset 2.0.1787969905\ninmanta.pip              DEBUG   Not uninstalling sqlakeyset at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'sqlakeyset'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pydantic\ninmanta.pip              DEBUG   Found existing installation: pydantic 2.14.1\ninmanta.pip              DEBUG   Not uninstalling pydantic at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pydantic'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: email-validator\ninmanta.pip              DEBUG   Found existing installation: email-validator 2.3.0\ninmanta.pip              DEBUG   Not uninstalling email-validator at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'email-validator'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: inmanta-module-std\ninmanta.pip              DEBUG   Found existing installation: inmanta-module-std 8.7.5\ninmanta.pip              DEBUG   Not uninstalling inmanta-module-std at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'inmanta-module-std'. No files were found to uninstall.\ninmanta.pip              DEBUG   \ninmanta.pip              DEBUG   Successfully installed SQLAlchemy-2.1.10 certifi-2026.11.20 chardet-7.7.0 charset_normalizer-3.5.3 click-8.5.1 cross-web-0.9.0 dnspython-2.9.2 email-validator-2.4.0 graphql-core-3.3.2 idna-3.22 inmanta-module-fs-1.2.1 inmanta-module-mitogen-0.2.5 inmanta-module-std-9.0.1 jsonpath-ng-1.18.0 markdown-it-py-4.3.0 mitogen-0.3.55 more-itertools-11.2.1 mypy-extensions-1.2.0 pip-26.3.1 pycparser-3.12 pydantic-2.14.4 pydantic-core-2.50.5 python-slugify-9.2.1 pyyaml-6.0.5 sqlakeyset-2.0.1796008381 strawberry-graphql-0.345.4 texttable-1.7.5 tornado-6.6.2 typing-inspection-0.4.5 tzdata-2026.6 urllib3-2.8.1\ninmanta.module           DEBUG   Successfully installed modules for project\n                                 + fs: 1.2.1\n                                 + mitogen: 0.2.5\n                                 + std: 9.0.1\n                                 - std: 8.7.5\n	0	19f62ee5-f666-4b7b-9f28-a203c9a5a0ab
42d362aa-a285-408c-ba81-767183050383	2026-12-16 09:58:10.969448+01	2026-12-16 09:58:11.504793+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv export -X -e db3f3b05-7d6e-4134-bfae-d934043f2587 --server_address localhost --server_port 53731 --metadata {"type": "api", "message": "Recompile trigger through API call"} --export-compile-data --export-compile-data-file /tmp/tmp84acm55b --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.005 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.018 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 9.0.1\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: Reference[any] | any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::validate(condition: bool, error: string)\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int) -> list\ncompiler       DEBUG   Found plugin std::dict_keys(dct: dict[string, any]) -> string[]\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: (Reference[any] | any)[], index: int) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string?) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int?) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: Reference[any] | any, no_unknown: bool) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: Reference[any] | any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::json_loads(s: string) -> any\ncompiler       DEBUG   Found plugin std::json_dumps(obj: any) -> string\ncompiler       DEBUG   Found plugin std::format(__string: string, *args: any, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::create_int_reference(value: Reference[any] | any) -> Reference[int]\ncompiler       DEBUG   Found plugin std::create_environment_reference(name: Reference[string] | string) -> Reference[string]\ncompiler       DEBUG   Found plugin std::create_fact_reference(resource: std::Resource, fact_name: string) -> Reference[string]\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.010 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nexporter       INFO    Ignored 1 resources of type std::AgentConfig because they requested to be ignored\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.007 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 1 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 1 files are new and need to be uploaded\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/file/7110eda4d09e062aa5e4a390b0a572ac0d2c0220\nexporter       DEBUG   Uploaded file with hash 7110eda4d09e062aa5e4a390b0a572ac0d2c0220\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 1\nexporter       DEBUG   Committing resources took 0.022 seconds\ncompiler       DEBUG   The entire export command took 0.071 seconds\n	0	19f62ee5-f666-4b7b-9f28-a203c9a5a0ab
70c89778-5d5f-4f87-bee9-e5382af52399	2026-12-16 09:58:51.604018+01	2026-12-16 09:58:51.604794+01		Venv check		Found existing venv\n	0	bf7a124c-3203-4d34-b386-6b847586a23c
f4ad7202-a6df-42a4-822d-44430ab06a7e	2026-12-16 09:58:11.785316+01	2026-12-16 09:58:11.790556+01		Init		Using extra environment variables during compile \n	0	e6745710-c09b-4fc9-8930-ba713e6ff691
b80f3efd-993d-4bec-b780-5eb6f470c444	2026-12-16 09:58:11.790826+01	2026-12-16 09:58:11.80202+01		Venv check		Creating new venv at /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env-py3.14\n	0	e6745710-c09b-4fc9-8930-ba713e6ff691
b33aa90b-23ce-4e0c-9b12-67f7d571648b	2026-12-16 09:58:11.803626+01	2026-12-16 09:58:12.15193+01	/tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env/bin/python -m pip uninstall -y inmanta inmanta-service-orchestrator inmanta-core	Uninstall inmanta packages from the compiler venv	WARNING: Skipping inmanta as it is not installed.\nWARNING: Skipping inmanta-service-orchestrator as it is not installed.\n	Found existing installation: inmanta-core 20.1.0.dev0\nNot uninstalling inmanta-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\nCan't uninstall 'inmanta-core'. No files were found to uninstall.\n	0	e6745710-c09b-4fc9-8930-ba713e6ff691
10cfcafe-f1d0-43c1-b96e-2c47efe7be5a	2026-12-16 09:58:51.605085+01	2026-12-16 09:58:52.183396+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv export -X -e db3f3b05-7d6e-4134-bfae-d934043f2587 --server_address localhost --server_port 53731 --metadata {"type": "api", "message": "Recompile trigger through API call"} --export-compile-data --export-compile-data-file /tmp/tmphzt1dz_7 --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.005 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.023 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 9.0.1\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: Reference[any] | any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::validate(condition: bool, error: string)\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int) -> list\ncompiler       DEBUG   Found plugin std::dict_keys(dct: dict[string, any]) -> string[]\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: (Reference[any] | any)[], index: int) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string?) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int?) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: Reference[any] | any, no_unknown: bool) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: Reference[any] | any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::json_loads(s: string) -> any\ncompiler       DEBUG   Found plugin std::json_dumps(obj: any) -> string\ncompiler       DEBUG   Found plugin std::format(__string: string, *args: any, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::create_int_reference(value: Reference[any] | any) -> Reference[int]\ncompiler       DEBUG   Found plugin std::create_environment_reference(name: Reference[string] | string) -> Reference[string]\ncompiler       DEBUG   Found plugin std::create_fact_reference(resource: std::Resource, fact_name: string) -> Reference[string]\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.013 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nexporter       INFO    Ignored 1 resources of type std::AgentConfig because they requested to be ignored\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.010 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 1 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 0 files are new and need to be uploaded\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 5\nexporter       DEBUG   Committing resources took 0.011 seconds\ncompiler       DEBUG   The entire export command took 0.070 seconds\n	0	bf7a124c-3203-4d34-b386-6b847586a23c
aa2a1db0-d122-4452-9a20-35676589277b	2026-12-16 09:58:52.289754+01	2026-12-16 09:58:52.298955+01		Init		Using extra environment variables during compile \n	0	35b272a2-b894-4598-81cc-6435bf5ff34c
1ab3b18c-9234-46e8-ad7e-c2b2c111c023	2026-12-16 09:58:52.30029+01	2026-12-16 09:58:52.302729+01		Venv check		Found existing venv\n	0	35b272a2-b894-4598-81cc-6435bf5ff34c
a2ea5a79-7610-4415-9e6d-913ed02e4f36	2026-12-16 09:58:52.306881+01	2026-12-16 09:58:52.688814+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m pip uninstall -y inmanta inmanta-service-orchestrator inmanta-core	Uninstall inmanta packages from the compiler venv	WARNING: Skipping inmanta as it is not installed.\nWARNING: Skipping inmanta-service-orchestrator as it is not installed.\n	Found existing installation: inmanta-core 20.1.0.dev0\nNot uninstalling inmanta-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env\nCan't uninstall 'inmanta-core'. No files were found to uninstall.\n	0	35b272a2-b894-4598-81cc-6435bf5ff34c
f88aeb12-146b-4816-9d04-63aa50f127a3	2026-12-16 09:58:49.503117+01	2026-12-16 09:58:50.061955+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv export -X -e db3f3b05-7d6e-4134-bfae-d934043f2587 --server_address localhost --server_port 53731 --metadata {"type": "api", "message": "Recompile trigger through API call"} --export-compile-data --export-compile-data-file /tmp/tmp5sd5rshe --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.005 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.017 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 9.0.1\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: Reference[any] | any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::validate(condition: bool, error: string)\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int) -> list\ncompiler       DEBUG   Found plugin std::dict_keys(dct: dict[string, any]) -> string[]\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: (Reference[any] | any)[], index: int) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string?) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int?) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: Reference[any] | any, no_unknown: bool) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: Reference[any] | any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::json_loads(s: string) -> any\ncompiler       DEBUG   Found plugin std::json_dumps(obj: any) -> string\ncompiler       DEBUG   Found plugin std::format(__string: string, *args: any, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::create_int_reference(value: Reference[any] | any) -> Reference[int]\ncompiler       DEBUG   Found plugin std::create_environment_reference(name: Reference[string] | string) -> Reference[string]\ncompiler       DEBUG   Found plugin std::create_fact_reference(resource: std::Resource, fact_name: string) -> Reference[string]\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.010 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nexporter       INFO    Ignored 1 resources of type std::AgentConfig because they requested to be ignored\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.008 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 1 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 0 files are new and need to be uploaded\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 2\nexporter       DEBUG   Committing resources took 0.023 seconds\ncompiler       DEBUG   The entire export command took 0.072 seconds\n	0	d2f34673-79fc-4bb6-9b30-5c359dd48d16
06f9dde4-2e16-43eb-bc73-b23244516625	2026-12-16 09:59:02.830749+01	2026-12-16 09:59:03.349505+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv export -X -e db3f3b05-7d6e-4134-bfae-d934043f2587 --server_address localhost --server_port 53731 --metadata {"type": "api", "message": "Recompile trigger through API call"} --export-compile-data --export-compile-data-file /tmp/tmp2no2afr8 --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.005 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.018 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 9.0.1\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: Reference[any] | any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::validate(condition: bool, error: string)\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int) -> list\ncompiler       DEBUG   Found plugin std::dict_keys(dct: dict[string, any]) -> string[]\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: (Reference[any] | any)[], index: int) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string?) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int?) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: Reference[any] | any, no_unknown: bool) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: Reference[any] | any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::json_loads(s: string) -> any\ncompiler       DEBUG   Found plugin std::json_dumps(obj: any) -> string\ncompiler       DEBUG   Found plugin std::format(__string: string, *args: any, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::create_int_reference(value: Reference[any] | any) -> Reference[int]\ncompiler       DEBUG   Found plugin std::create_environment_reference(name: Reference[string] | string) -> Reference[string]\ncompiler       DEBUG   Found plugin std::create_fact_reference(resource: std::Resource, fact_name: string) -> Reference[string]\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.010 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nexporter       INFO    Ignored 1 resources of type std::AgentConfig because they requested to be ignored\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.008 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 1 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 0 files are new and need to be uploaded\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 6\nexporter       DEBUG   Committing resources took 0.010 seconds\ncompiler       DEBUG   The entire export command took 0.060 seconds\n	0	35b272a2-b894-4598-81cc-6435bf5ff34c
29cfbfae-ad5c-41f0-b363-d8190949ea66	2026-12-16 09:58:50.165486+01	2026-12-16 09:58:50.167606+01		Init		Using extra environment variables during compile add_one_resource='true'\n	0	2319b247-d85e-416d-a815-d2d4f60d9d31
8b9f215b-b2cc-4331-9422-7423c41a55da	2026-12-16 09:58:50.167803+01	2026-12-16 09:58:50.16822+01		Venv check		Found existing venv\n	0	2319b247-d85e-416d-a815-d2d4f60d9d31
1965bd7d-fcbc-41a6-a811-2542d60702da	2026-12-16 09:58:50.168399+01	2026-12-16 09:58:50.727292+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv export -X -e db3f3b05-7d6e-4134-bfae-d934043f2587 --server_address localhost --server_port 53731 --metadata {} --export-compile-data --export-compile-data-file /tmp/tmpf9p9f_ia --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.006 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.021 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 9.0.1\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: Reference[any] | any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::validate(condition: bool, error: string)\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int) -> list\ncompiler       DEBUG   Found plugin std::dict_keys(dct: dict[string, any]) -> string[]\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: (Reference[any] | any)[], index: int) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string?) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int?) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: Reference[any] | any, no_unknown: bool) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: Reference[any] | any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::json_loads(s: string) -> any\ncompiler       DEBUG   Found plugin std::json_dumps(obj: any) -> string\ncompiler       DEBUG   Found plugin std::format(__string: string, *args: any, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::create_int_reference(value: Reference[any] | any) -> Reference[int]\ncompiler       DEBUG   Found plugin std::create_environment_reference(name: Reference[string] | string) -> Reference[string]\ncompiler       DEBUG   Found plugin std::create_fact_reference(resource: std::Resource, fact_name: string) -> Reference[string]\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.011 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nexporter       INFO    Ignored 1 resources of type std::AgentConfig because they requested to be ignored\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.009 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 2 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 1 files are new and need to be uploaded\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/file/a94a8fe5ccb19ba61c4c0873d391e987982fbbd3\nexporter       DEBUG   Uploaded file with hash a94a8fe5ccb19ba61c4c0873d391e987982fbbd3\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     fs::File[localhost,path=/tmp/test_orphan],v=0 not in any resource set\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 3\nexporter       DEBUG   Committing resources took 0.020 seconds\ncompiler       DEBUG   The entire export command took 0.078 seconds\n	0	2319b247-d85e-416d-a815-d2d4f60d9d31
7a443211-5cef-49e0-8e64-067140aad9f2	2026-12-16 09:58:12.152282+01	2026-12-16 09:58:48.624633+01	/tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env/bin/python -m inmanta.app -vvv -X project update	Updating modules		inmanta.module           DEBUG   Module versions before installation:\n                                 std: 8.7.5\ninmanta.pip              DEBUG   Content of constraints files:\n                                     /tmp/tmp0t5rvwbl:\n                                 Pip command: /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env/bin/python -m pip install --upgrade --upgrade-strategy eager -c /tmp/tmp0t5rvwbl inmanta-module-fs inmanta-module-mitogen inmanta-module-std<8 inmanta-module-std inmanta-core==20.1.0.dev0\ninmanta.pip              DEBUG   Looking in indexes: https://artifacts.internal.inmanta.com/inmanta/dev\ninmanta.pip              DEBUG   Collecting inmanta-module-fs\ninmanta.pip              DEBUG   Using cached inmanta_module_fs-1.2.1-py3-none-any.whl (13 kB)\ninmanta.pip              DEBUG   Collecting inmanta-module-mitogen\ninmanta.pip              DEBUG   Using cached inmanta_module_mitogen-0.2.5-py3-none-any.whl (18 kB)\ninmanta.pip              DEBUG   Collecting inmanta-module-std<8\ninmanta.pip              DEBUG   Using cached inmanta_module_std-7.0.0-py3-none-any.whl (19 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-core==20.1.0.dev0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (20.1.0.dev0)\ninmanta.pip              DEBUG   Requirement already satisfied: asyncpg~=0.25 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.32.0)\ninmanta.pip              DEBUG   Requirement already satisfied: build~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.6.1)\ninmanta.pip              DEBUG   Requirement already satisfied: click-plugins~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.1.1.2)\ninmanta.pip              DEBUG   Requirement already satisfied: click<8.6,>=8.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (8.5.0)\ninmanta.pip              DEBUG   Collecting click<8.6,>=8.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached click-8.5.1-py3-none-any.whl (126 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: colorlog~=6.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.12.0)\ninmanta.pip              DEBUG   Requirement already satisfied: cookiecutter<3,>=1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.7.1)\ninmanta.pip              DEBUG   Requirement already satisfied: crontab<2.0,>=0.23 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.0.5)\ninmanta.pip              DEBUG   Requirement already satisfied: cryptography<51,>=36 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (50.0.2)\ninmanta.pip              DEBUG   Requirement already satisfied: docstring-parser<0.19,>=0.10 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.18.0)\ninmanta.pip              DEBUG   Requirement already satisfied: email-validator<3,>=1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.3.0)\ninmanta.pip              DEBUG   Collecting email-validator<3,>=1 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached email_validator-2.4.0-py3-none-any.whl (36 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: jinja2~=3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.1.6)\ninmanta.pip              DEBUG   Requirement already satisfied: more-itertools<12,>=8 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (11.1.0)\ninmanta.pip              DEBUG   Collecting more-itertools<12,>=8 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached more_itertools-11.2.1-py3-none-any.whl (74 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: packaging<26.4,>=21.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (26.3)\ninmanta.pip              DEBUG   Requirement already satisfied: pip>=21.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (26.2.1)\ninmanta.pip              DEBUG   Collecting pip>=21.3 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pip-26.3.1-py3-none-any.whl (2.0 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: ply~=3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.11)\ninmanta.pip              DEBUG   Requirement already satisfied: pydantic!=2.9.2,~=2.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.14.1)\ninmanta.pip              DEBUG   Collecting pydantic!=2.9.2,~=2.5 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pydantic-2.14.4-py3-none-any.whl (494 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: PyJWT~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.15.1)\ninmanta.pip              DEBUG   Requirement already satisfied: pynacl~=1.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.6.2)\ninmanta.pip              DEBUG   Requirement already satisfied: python-dateutil~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.9.0.post0)\ninmanta.pip              DEBUG   Requirement already satisfied: pyyaml~=6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.0.3)\ninmanta.pip              DEBUG   Collecting pyyaml~=6.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pyyaml-6.0.5-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl (820 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: texttable~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.7.0)\ninmanta.pip              DEBUG   Collecting texttable~=1.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached texttable-1.7.5-py2.py3-none-any.whl (11 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: tornado>6.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.5.10)\ninmanta.pip              DEBUG   Collecting tornado>6.5 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached tornado-6.6.2-cp311-abi3-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl (542 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: typing_inspect~=0.9 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: ruamel.yaml~=0.17 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.19.1)\ninmanta.pip              DEBUG   Requirement already satisfied: toml~=0.10 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.10.2)\ninmanta.pip              DEBUG   Requirement already satisfied: setproctitle~=1.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.3.8)\ninmanta.pip              DEBUG   Requirement already satisfied: SQLAlchemy~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.1.4)\ninmanta.pip              DEBUG   Collecting SQLAlchemy~=2.0 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached sqlalchemy-2.1.10-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl (4.7 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: strawberry-sqlalchemy-mapper<0.10,>=0.8 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: graphql-core<3.4,>=3.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.3.0)\ninmanta.pip              DEBUG   Collecting graphql-core<3.4,>=3.3 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached graphql_core-3.3.2-py3-none-any.whl (366 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: jsonpath-ng~=1.7 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.9.1)\ninmanta.pip              DEBUG   Collecting jsonpath-ng~=1.7 (from inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached jsonpath_ng-1.18.0-py3-none-any.whl (85 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: requests[use_chardet_on_py3] in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.34.2)\ninmanta.pip              DEBUG   Requirement already satisfied: pyproject_hooks in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from build~=1.0->inmanta-core==20.1.0.dev0) (1.3.3)\ninmanta.pip              DEBUG   Requirement already satisfied: binaryornot>=0.4.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (0.6.0)\ninmanta.pip              DEBUG   Requirement already satisfied: python-slugify>=4.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (9.1.3)\ninmanta.pip              DEBUG   Collecting python-slugify>=4.0.0 (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached python_slugify-9.2.1-py3-none-any.whl (17 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: arrow in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (1.4.0)\ninmanta.pip              DEBUG   Requirement already satisfied: rich in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (15.0.0)\ninmanta.pip              DEBUG   Requirement already satisfied: cffi>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cryptography<51,>=36->inmanta-core==20.1.0.dev0) (2.1.1)\ninmanta.pip              DEBUG   Requirement already satisfied: dnspython>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from email-validator<3,>=1->inmanta-core==20.1.0.dev0) (2.9.0)\ninmanta.pip              DEBUG   Collecting dnspython>=2.0.0 (from email-validator<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached dnspython-2.9.2-py3-none-any.whl (360 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: idna>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from email-validator<3,>=1->inmanta-core==20.1.0.dev0) (3.20)\ninmanta.pip              DEBUG   Collecting idna>=2.0.0 (from email-validator<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached idna-3.22-py3-none-any.whl (70 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: MarkupSafe>=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from jinja2~=3.0->inmanta-core==20.1.0.dev0) (3.0.4)\ninmanta.pip              DEBUG   Requirement already satisfied: annotated-types>=0.6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (0.8.0)\ninmanta.pip              DEBUG   Collecting pydantic-core==2.50.5 (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pydantic_core-2.50.5-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl (2.3 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: typing-extensions>=4.16.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (4.16.0)\ninmanta.pip              DEBUG   Requirement already satisfied: typing-inspection>=0.4.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (0.4.4)\ninmanta.pip              DEBUG   Collecting typing-inspection>=0.4.4 (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached typing_inspection-0.4.5-py3-none-any.whl (14 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: six>=1.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from python-dateutil~=2.0->inmanta-core==20.1.0.dev0) (1.17.0)\ninmanta.pip              DEBUG   Requirement already satisfied: greenlet>=3.0.0rc1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (3.5.6)\ninmanta.pip              DEBUG   Requirement already satisfied: sentinel<1.1,>=0.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (1.0.0)\ninmanta.pip              DEBUG   Requirement already satisfied: sqlakeyset<3.0.0,>=2.0.1695177552 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (2.0.1787969905)\ninmanta.pip              DEBUG   Collecting sqlakeyset<3.0.0,>=2.0.1695177552 (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached sqlakeyset-2.0.1796008381-py3-none-any.whl (27 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: strawberry-graphql>=0.288.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (0.333.0)\ninmanta.pip              DEBUG   Collecting strawberry-graphql>=0.288.0 (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached strawberry_graphql-0.345.4-py3-none-any.whl (406 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: mypy-extensions>=0.3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from typing_inspect~=0.9->inmanta-core==20.1.0.dev0) (1.1.0)\ninmanta.pip              DEBUG   Collecting mypy-extensions>=0.3.0 (from typing_inspect~=0.9->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached mypy_extensions-1.2.0-py3-none-any.whl (5.1 kB)\ninmanta.pip              DEBUG   Collecting mitogen (from inmanta-module-mitogen)\ninmanta.pip              DEBUG   Using cached mitogen-0.3.55-py2.py3-none-any.whl (294 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: pycparser in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cffi>=2.0.0->cryptography<51,>=36->inmanta-core==20.1.0.dev0) (3.11)\ninmanta.pip              DEBUG   Collecting pycparser (from cffi>=2.0.0->cryptography<51,>=36->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached pycparser-3.12-py3-none-any.whl (62 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: text-unidecode>=1.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from python-slugify>=4.0.0->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (1.3)\ninmanta.pip              DEBUG   Requirement already satisfied: charset_normalizer<4,>=2 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (3.5.2)\ninmanta.pip              DEBUG   Collecting charset_normalizer<4,>=2 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached charset_normalizer-3.5.3-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl (257 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: urllib3<3,>=1.26 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (2.8.0)\ninmanta.pip              DEBUG   Collecting urllib3<3,>=1.26 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached urllib3-2.8.1-py3-none-any.whl (137 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: certifi>=2023.5.7 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (2026.7.22)\ninmanta.pip              DEBUG   Collecting certifi>=2023.5.7 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached certifi-2026.11.20-py3-none-any.whl (127 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: cross-web>=0.6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-graphql>=0.288.0->strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (0.7.0)\ninmanta.pip              DEBUG   Collecting cross-web>=0.6.0 (from strawberry-graphql>=0.288.0->strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached cross_web-0.9.0-py3-none-any.whl (27 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: tzdata in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from arrow->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (2026.5)\ninmanta.pip              DEBUG   Collecting tzdata (from arrow->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached tzdata-2026.6-py2.py3-none-any.whl (348 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: chardet<8,>=3.0.2 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (7.6.0)\ninmanta.pip              DEBUG   Collecting chardet<8,>=3.0.2 (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached chardet-7.7.0-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl (1.7 MB)\ninmanta.pip              DEBUG   Requirement already satisfied: markdown-it-py>=2.2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (4.2.0)\ninmanta.pip              DEBUG   Collecting markdown-it-py>=2.2.0 (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0)\ninmanta.pip              DEBUG   Using cached markdown_it_py-4.3.0-py3-none-any.whl (96 kB)\ninmanta.pip              DEBUG   Requirement already satisfied: pygments<3.0.0,>=2.13.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (2.21.0)\ninmanta.pip              DEBUG   Requirement already satisfied: mdurl~=0.1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from markdown-it-py>=2.2.0->rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (0.1.2)\ninmanta.pip              DEBUG   Installing collected packages: texttable, urllib3, tzdata, typing-inspection, tornado, SQLAlchemy, pyyaml, python-slugify, pydantic-core, pycparser, pip, mypy-extensions, more-itertools, mitogen, markdown-it-py, jsonpath-ng, idna, graphql-core, dnspython, cross-web, click, charset_normalizer, chardet, certifi, strawberry-graphql, sqlakeyset, pydantic, email-validator, inmanta-module-std, inmanta-module-mitogen, inmanta-module-fs\ninmanta.pip              DEBUG   Attempting uninstall: texttable\ninmanta.pip              DEBUG   Found existing installation: texttable 1.7.0\ninmanta.pip              DEBUG   Not uninstalling texttable at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'texttable'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: urllib3\ninmanta.pip              DEBUG   Found existing installation: urllib3 2.8.0\ninmanta.pip              DEBUG   Not uninstalling urllib3 at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'urllib3'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: tzdata\ninmanta.pip              DEBUG   Found existing installation: tzdata 2026.5\ninmanta.pip              DEBUG   Not uninstalling tzdata at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'tzdata'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: typing-inspection\ninmanta.pip              DEBUG   Found existing installation: typing-inspection 0.4.4\ninmanta.pip              DEBUG   Not uninstalling typing-inspection at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'typing-inspection'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: tornado\ninmanta.pip              DEBUG   Found existing installation: tornado 6.5.10\ninmanta.pip              DEBUG   Not uninstalling tornado at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'tornado'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: SQLAlchemy\ninmanta.pip              DEBUG   Found existing installation: SQLAlchemy 2.1.4\ninmanta.pip              DEBUG   Not uninstalling sqlalchemy at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'SQLAlchemy'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pyyaml\ninmanta.pip              DEBUG   Found existing installation: PyYAML 6.0.3\ninmanta.pip              DEBUG   Not uninstalling pyyaml at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'PyYAML'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: python-slugify\ninmanta.pip              DEBUG   Found existing installation: python-slugify 9.1.3\ninmanta.pip              DEBUG   Not uninstalling python-slugify at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'python-slugify'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pydantic-core\ninmanta.pip              DEBUG   Found existing installation: pydantic_core 2.50.1\ninmanta.pip              DEBUG   Not uninstalling pydantic-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pydantic_core'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pycparser\ninmanta.pip              DEBUG   Found existing installation: pycparser 3.11\ninmanta.pip              DEBUG   Not uninstalling pycparser at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pycparser'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pip\ninmanta.pip              DEBUG   Found existing installation: pip 26.2.1\ninmanta.pip              DEBUG   Not uninstalling pip at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pip'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: mypy-extensions\ninmanta.pip              DEBUG   Found existing installation: mypy_extensions 1.1.0\ninmanta.pip              DEBUG   Not uninstalling mypy-extensions at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'mypy_extensions'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: more-itertools\ninmanta.pip              DEBUG   Found existing installation: more-itertools 11.1.0\ninmanta.pip              DEBUG   Not uninstalling more-itertools at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'more-itertools'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: markdown-it-py\ninmanta.pip              DEBUG   Found existing installation: markdown-it-py 4.2.0\ninmanta.pip              DEBUG   Not uninstalling markdown-it-py at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'markdown-it-py'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: jsonpath-ng\ninmanta.pip              DEBUG   Found existing installation: jsonpath-ng 1.9.1\ninmanta.pip              DEBUG   Not uninstalling jsonpath-ng at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'jsonpath-ng'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: idna\ninmanta.pip              DEBUG   Found existing installation: idna 3.20\ninmanta.pip              DEBUG   Not uninstalling idna at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'idna'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: graphql-core\ninmanta.pip              DEBUG   Found existing installation: graphql-core 3.3.0\ninmanta.pip              DEBUG   Not uninstalling graphql-core at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'graphql-core'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: dnspython\ninmanta.pip              DEBUG   Found existing installation: dnspython 2.9.0\ninmanta.pip              DEBUG   Not uninstalling dnspython at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'dnspython'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: cross-web\ninmanta.pip              DEBUG   Found existing installation: cross-web 0.7.0\ninmanta.pip              DEBUG   Not uninstalling cross-web at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'cross-web'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: click\ninmanta.pip              DEBUG   Found existing installation: click 8.5.0\ninmanta.pip              DEBUG   Not uninstalling click at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'click'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: charset_normalizer\ninmanta.pip              DEBUG   Found existing installation: charset-normalizer 3.5.2\ninmanta.pip              DEBUG   Not uninstalling charset-normalizer at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'charset-normalizer'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: chardet\ninmanta.pip              DEBUG   Found existing installation: chardet 7.6.0\ninmanta.pip              DEBUG   Not uninstalling chardet at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'chardet'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: certifi\ninmanta.pip              DEBUG   Found existing installation: certifi 2026.7.22\ninmanta.pip              DEBUG   Not uninstalling certifi at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'certifi'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: strawberry-graphql\ninmanta.pip              DEBUG   Found existing installation: strawberry-graphql 0.333.0\ninmanta.pip              DEBUG   Not uninstalling strawberry-graphql at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'strawberry-graphql'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: sqlakeyset\ninmanta.pip              DEBUG   Found existing installation: sqlakeyset 2.0.1787969905\ninmanta.pip              DEBUG   Not uninstalling sqlakeyset at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'sqlakeyset'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: pydantic\ninmanta.pip              DEBUG   Found existing installation: pydantic 2.14.1\ninmanta.pip              DEBUG   Not uninstalling pydantic at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'pydantic'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: email-validator\ninmanta.pip              DEBUG   Found existing installation: email-validator 2.3.0\ninmanta.pip              DEBUG   Not uninstalling email-validator at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'email-validator'. No files were found to uninstall.\ninmanta.pip              DEBUG   Attempting uninstall: inmanta-module-std\ninmanta.pip              DEBUG   Found existing installation: inmanta-module-std 8.7.5\ninmanta.pip              DEBUG   Not uninstalling inmanta-module-std at /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages, outside environment /tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env\ninmanta.pip              DEBUG   Can't uninstall 'inmanta-module-std'. No files were found to uninstall.\ninmanta.pip              DEBUG   \ninmanta.pip              DEBUG   Successfully installed SQLAlchemy-2.1.10 certifi-2026.11.20 chardet-7.7.0 charset_normalizer-3.5.3 click-8.5.1 cross-web-0.9.0 dnspython-2.9.2 email-validator-2.4.0 graphql-core-3.3.2 idna-3.22 inmanta-module-fs-1.2.1 inmanta-module-mitogen-0.2.5 inmanta-module-std-7.0.0 jsonpath-ng-1.18.0 markdown-it-py-4.3.0 mitogen-0.3.55 more-itertools-11.2.1 mypy-extensions-1.2.0 pip-26.3.1 pycparser-3.12 pydantic-2.14.4 pydantic-core-2.50.5 python-slugify-9.2.1 pyyaml-6.0.5 sqlakeyset-2.0.1796008381 strawberry-graphql-0.345.4 texttable-1.7.5 tornado-6.6.2 typing-inspection-0.4.5 tzdata-2026.6 urllib3-2.8.1\ninmanta.module           DEBUG   Successfully installed modules for project\n                                 + fs: 1.2.1\n                                 + mitogen: 0.2.5\n                                 + std: 7.0.0\n                                 - std: 8.7.5\n	0	e6745710-c09b-4fc9-8930-ba713e6ff691
fbf644ab-bcde-4508-ac13-d2655c22bc10	2026-12-16 09:58:48.62514+01	2026-12-16 09:58:49.32909+01	/tmp/tmpjn53_3lm/server/87b7caf6-8a9c-47ea-88d1-086e48633655/compiler/.env/bin/python -m inmanta.app -vvv export -X -e 87b7caf6-8a9c-47ea-88d1-086e48633655 --server_address localhost --server_port 53731 --metadata {"type": "api", "message": "Recompile trigger through API call"} --export-compile-data --export-compile-data-file /tmp/tmpaic2apaa --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.005 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.185 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 7.0.0\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int, offset: int) -> list\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: list, index: int) -> any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: list) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: list) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_token(client_types: string[]) -> string\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: any, no_unknown: bool) -> any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.009 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.009 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 1 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 0 files are new and need to be uploaded\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     std::AgentConfig[internal,agentname=localhost],v=0 not in any resource set\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 1\nexporter       DEBUG   Committing resources took 0.017 seconds\ncompiler       DEBUG   The entire export command took 0.232 seconds\n	0	e6745710-c09b-4fc9-8930-ba713e6ff691
bf02796a-fd0b-4663-aa09-eb801814d65f	2026-12-16 09:58:49.499189+01	2026-12-16 09:58:49.501896+01		Init		Using extra environment variables during compile \n	0	d2f34673-79fc-4bb6-9b30-5c359dd48d16
ec38a59b-44f6-4d67-b9c4-048e0b1f5665	2026-12-16 09:58:50.919416+01	2026-12-16 09:58:50.921672+01		Init		Using extra environment variables during compile \n	0	6ec69482-8daf-4d5c-b401-d0a8c37db9e1
217a5595-56dc-4044-be4b-2cea477ddf63	2026-12-16 09:58:49.502328+01	2026-12-16 09:58:49.50291+01		Venv check		Found existing venv\n	0	d2f34673-79fc-4bb6-9b30-5c359dd48d16
1e89ddc7-d397-47be-bdde-5a5a195bfc8c	2026-12-16 09:59:04.369569+01	2026-12-16 09:59:04.37072+01		Init		Using extra environment variables during compile \nFailed to compile: no project found in /tmp/tmpjn53_3lm/server/11dc7433-98c9-4e06-9e39-16517ce38075/compiler and no repository set.\n	1	8d535a7a-7d89-484b-adc7-672b1d298080
286cb593-88d9-44a6-9990-e2d18565b694	2026-12-16 09:58:50.921942+01	2026-12-16 09:58:50.922422+01		Venv check		Found existing venv\n	0	6ec69482-8daf-4d5c-b401-d0a8c37db9e1
01d4d35f-a159-4320-9a23-c66d905addc4	2026-12-16 09:58:50.922635+01	2026-12-16 09:58:51.498685+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv export -X -e db3f3b05-7d6e-4134-bfae-d934043f2587 --server_address localhost --server_port 53731 --metadata {"type": "api", "message": "Recompile trigger through API call"} --export-compile-data --export-compile-data-file /tmp/tmppp8ihd3b --no-ssl	Recompiling configuration model	\n=================================== SUCCESS ===================================\n	compiler       INFO    Not setting up telemetry\ncompiler       DEBUG   Starting compile\ncompiler       DEBUG   Parsing took 0.006 seconds\ncompiler       DEBUG   Compiler cache observed 4 hits and 0 misses (100%)\ncompiler       DEBUG   Plugin loading took 0.020 seconds\ncompiler       INFO    The following modules are currently installed:\ncompiler       INFO    V2 modules:\ncompiler       INFO      fs: 1.2.1\ncompiler       INFO      mitogen: 0.2.5\ncompiler       INFO      std: 9.0.1\ncompiler       DEBUG   Found plugin std::unique_file(prefix: string, seed: string, suffix: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::template(path: string, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::generate_password(pw_id: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::password(pw_id: string) -> string\ncompiler       DEBUG   Found plugin std::print(message: Reference[any] | any) -> any\ncompiler       DEBUG   Found plugin std::replace(string: string, old: string, new: string) -> string\ncompiler       DEBUG   Found plugin std::equals(arg1: any, arg2: any, desc: string) -> any\ncompiler       DEBUG   Found plugin std::assert(expression: bool, message: string) -> any\ncompiler       DEBUG   Found plugin std::validate(condition: bool, error: string)\ncompiler       DEBUG   Found plugin std::select(objects: list, attr: string) -> list\ncompiler       DEBUG   Found plugin std::item(objects: list, index: int) -> list\ncompiler       DEBUG   Found plugin std::key_sort(items: list, key: any) -> list\ncompiler       DEBUG   Found plugin std::timestamp(dummy: any) -> int\ncompiler       DEBUG   Found plugin std::capitalize(string: string) -> string\ncompiler       DEBUG   Found plugin std::upper(string: string) -> string\ncompiler       DEBUG   Found plugin std::lower(string: string) -> string\ncompiler       DEBUG   Found plugin std::limit(string: string, length: int) -> string\ncompiler       DEBUG   Found plugin std::type(obj: any) -> any\ncompiler       DEBUG   Found plugin std::sequence(i: int, start: int) -> list\ncompiler       DEBUG   Found plugin std::dict_keys(dct: dict[string, any]) -> string[]\ncompiler       DEBUG   Found plugin std::inlineif(conditional: bool, a: any, b: any) -> any\ncompiler       DEBUG   Found plugin std::at(objects: (Reference[any] | any)[], index: int) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::attr(obj: any, attr: string) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::isset(value: any) -> bool\ncompiler       DEBUG   Found plugin std::objid(value: any) -> string\ncompiler       DEBUG   Found plugin std::count(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::len(item_list: (Reference[any] | any)[]) -> int\ncompiler       DEBUG   Found plugin std::unique(item_list: list) -> bool\ncompiler       DEBUG   Found plugin std::flatten(item_list: list) -> list\ncompiler       DEBUG   Found plugin std::split(string_list: string, delim: string) -> list\ncompiler       DEBUG   Found plugin std::source(path: string) -> string\ncompiler       DEBUG   Found plugin std::file(path: string) -> string\ncompiler       DEBUG   Found plugin std::familyof(member: std::OS, family: string) -> bool\ncompiler       DEBUG   Found plugin std::getfact(resource: any, fact_name: string, default_value: any) -> any\ncompiler       DEBUG   Found plugin std::environment() -> string\ncompiler       DEBUG   Found plugin std::environment_name() -> string\ncompiler       DEBUG   Found plugin std::environment_server() -> string\ncompiler       DEBUG   Found plugin std::server_ca() -> string\ncompiler       DEBUG   Found plugin std::server_ssl() -> bool\ncompiler       DEBUG   Found plugin std::server_port() -> int\ncompiler       DEBUG   Found plugin std::get_env(name: string, default_value: string?) -> string\ncompiler       DEBUG   Found plugin std::get_env_int(name: string, default_value: int?) -> int\ncompiler       DEBUG   Found plugin std::is_instance(obj: any, cls: string) -> bool\ncompiler       DEBUG   Found plugin std::length(value: string) -> int\ncompiler       DEBUG   Found plugin std::filter(values: list, not_item: std::Entity) -> list\ncompiler       DEBUG   Found plugin std::dict_get(dct: dict[string, any], key: string) -> string\ncompiler       DEBUG   Found plugin std::contains(dct: dict[string, any], key: string) -> bool\ncompiler       DEBUG   Found plugin std::getattr(entity: std::Entity, attribute_name: string, default_value: Reference[any] | any, no_unknown: bool) -> Reference[any] | any\ncompiler       DEBUG   Found plugin std::invert(value: bool) -> bool\ncompiler       DEBUG   Found plugin std::list_files(path: string) -> list\ncompiler       DEBUG   Found plugin std::is_unknown(value: Reference[any] | any) -> bool\ncompiler       DEBUG   Found plugin std::validate_type(fq_type_name: string, value: any, validation_parameters: dict[string, any]) -> bool\ncompiler       DEBUG   Found plugin std::is_base64_encoded(s: string) -> bool\ncompiler       DEBUG   Found plugin std::hostname(fqdn: string) -> string\ncompiler       DEBUG   Found plugin std::prefixlength_to_netmask(prefixlen: int) -> std::ipv4_address\ncompiler       DEBUG   Found plugin std::prefixlen(addr: std::ipv_any_interface) -> int\ncompiler       DEBUG   Found plugin std::network_address(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::netmask(addr: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ipindex(addr: std::ipv_any_network, position: int, keep_prefix: bool) -> string\ncompiler       DEBUG   Found plugin std::add_to_ip(addr: std::ipv_any_address, n: int) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::ip_address_from_interface(ip_interface: std::ipv_any_interface) -> std::ipv_any_address\ncompiler       DEBUG   Found plugin std::json_loads(s: string) -> any\ncompiler       DEBUG   Found plugin std::json_dumps(obj: any) -> string\ncompiler       DEBUG   Found plugin std::format(__string: string, *args: any, **kwargs: any) -> string\ncompiler       DEBUG   Found plugin std::create_int_reference(value: Reference[any] | any) -> Reference[int]\ncompiler       DEBUG   Found plugin std::create_environment_reference(name: Reference[string] | string) -> Reference[string]\ncompiler       DEBUG   Found plugin std::create_fact_reference(resource: std::Resource, fact_name: string) -> Reference[string]\ncompiler       DEBUG   Found plugin fs::source(path: string) -> string\ncompiler       DEBUG   Found plugin fs::file(path: string) -> string\ncompiler       DEBUG   Found plugin fs::list_files(path: string) -> list\ncompiler       DEBUG   Compilation took 0.011 seconds\ncompiler       DEBUG   Compile done\nexporter       DEBUG   Start transport for client compiler\nasyncio        DEBUG   Using selector: EpollSelector\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/reserve_version\nexporter       INFO    Ignored 1 resources of type std::AgentConfig because they requested to be ignored\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v2/protected_environment_settings\nexporter       DEBUG   Generating resources from the compiled model took 0.009 seconds\nexporter       INFO    Sending resources and handler source to server\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Uploading 1 files\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server POST http://localhost:53731/api/v1/file\nexporter       INFO    Only 0 files are new and need to be uploaded\nexporter       INFO    Sending resource updates to server\nexporter       DEBUG     fs::File[localhost,path=/tmp/test],v=0 not in any resource set\nasyncio        DEBUG   Using selector: EpollSelector\nexporter       DEBUG   Getting config in section compiler_rest_transport\nexporter       DEBUG   Calling server PUT http://localhost:53731/api/v1/version\nexporter       INFO    Committed resources with version 4\nexporter       DEBUG   Committing resources took 0.015 seconds\ncompiler       DEBUG   The entire export command took 0.070 seconds\n	0	6ec69482-8daf-4d5c-b401-d0a8c37db9e1
4a1d006d-566f-4f19-90dd-aaf746c0c0e4	2026-12-16 09:58:52.689211+01	2026-12-16 09:59:02.830047+01	/tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m inmanta.app -vvv -X project update	Updating modules		inmanta.module           DEBUG   Module versions before installation:\n                                 std: 9.0.1\n                                 mitogen: 0.2.5\n                                 fs: 1.2.1\ninmanta.pip              DEBUG   Content of constraints files:\n                                     /tmp/tmp3kuohf0y:\n                                 Pip command: /tmp/tmpjn53_3lm/server/db3f3b05-7d6e-4134-bfae-d934043f2587/compiler/.env/bin/python -m pip install --upgrade --upgrade-strategy eager -c /tmp/tmp3kuohf0y inmanta-module-fs inmanta-module-std inmanta-module-mitogen inmanta-module-std inmanta-core==20.1.0.dev0\ninmanta.pip              DEBUG   Looking in indexes: https://artifacts.internal.inmanta.com/inmanta/dev\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-module-fs in ./.env/lib/python3.14/site-packages (1.2.1)\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-module-std in ./.env/lib/python3.14/site-packages (9.0.1)\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-module-mitogen in ./.env/lib/python3.14/site-packages (0.2.5)\ninmanta.pip              DEBUG   Requirement already satisfied: inmanta-core==20.1.0.dev0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (20.1.0.dev0)\ninmanta.pip              DEBUG   Requirement already satisfied: asyncpg~=0.25 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.32.0)\ninmanta.pip              DEBUG   Requirement already satisfied: build~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.6.1)\ninmanta.pip              DEBUG   Requirement already satisfied: click-plugins~=1.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.1.1.2)\ninmanta.pip              DEBUG   Requirement already satisfied: click<8.6,>=8.0 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (8.5.1)\ninmanta.pip              DEBUG   Requirement already satisfied: colorlog~=6.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.12.0)\ninmanta.pip              DEBUG   Requirement already satisfied: cookiecutter<3,>=1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.7.1)\ninmanta.pip              DEBUG   Requirement already satisfied: crontab<2.0,>=0.23 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.0.5)\ninmanta.pip              DEBUG   Requirement already satisfied: cryptography<51,>=36 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (50.0.2)\ninmanta.pip              DEBUG   Requirement already satisfied: docstring-parser<0.19,>=0.10 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.18.0)\ninmanta.pip              DEBUG   Requirement already satisfied: email-validator<3,>=1 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.4.0)\ninmanta.pip              DEBUG   Requirement already satisfied: jinja2~=3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.1.6)\ninmanta.pip              DEBUG   Requirement already satisfied: more-itertools<12,>=8 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (11.2.1)\ninmanta.pip              DEBUG   Requirement already satisfied: packaging<26.4,>=21.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (26.3)\ninmanta.pip              DEBUG   Requirement already satisfied: pip>=21.3 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (26.3.1)\ninmanta.pip              DEBUG   Requirement already satisfied: ply~=3.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.11)\ninmanta.pip              DEBUG   Requirement already satisfied: pydantic!=2.9.2,~=2.5 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.14.4)\ninmanta.pip              DEBUG   Requirement already satisfied: PyJWT~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.15.1)\ninmanta.pip              DEBUG   Requirement already satisfied: pynacl~=1.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.6.2)\ninmanta.pip              DEBUG   Requirement already satisfied: python-dateutil~=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.9.0.post0)\ninmanta.pip              DEBUG   Requirement already satisfied: pyyaml~=6.0 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.0.5)\ninmanta.pip              DEBUG   Requirement already satisfied: texttable~=1.0 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.7.5)\ninmanta.pip              DEBUG   Requirement already satisfied: tornado>6.5 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (6.6.2)\ninmanta.pip              DEBUG   Requirement already satisfied: typing_inspect~=0.9 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: ruamel.yaml~=0.17 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.19.1)\ninmanta.pip              DEBUG   Requirement already satisfied: toml~=0.10 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.10.2)\ninmanta.pip              DEBUG   Requirement already satisfied: setproctitle~=1.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.3.8)\ninmanta.pip              DEBUG   Requirement already satisfied: SQLAlchemy~=2.0 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.1.10)\ninmanta.pip              DEBUG   Requirement already satisfied: strawberry-sqlalchemy-mapper<0.10,>=0.8 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: graphql-core<3.4,>=3.3 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (3.3.2)\ninmanta.pip              DEBUG   Requirement already satisfied: jsonpath-ng~=1.7 in ./.env/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (1.18.0)\ninmanta.pip              DEBUG   Requirement already satisfied: requests[use_chardet_on_py3] in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from inmanta-core==20.1.0.dev0) (2.34.2)\ninmanta.pip              DEBUG   Requirement already satisfied: pyproject_hooks in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from build~=1.0->inmanta-core==20.1.0.dev0) (1.3.3)\ninmanta.pip              DEBUG   Requirement already satisfied: binaryornot>=0.4.4 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (0.6.0)\ninmanta.pip              DEBUG   Requirement already satisfied: python-slugify>=4.0.0 in ./.env/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (9.2.1)\ninmanta.pip              DEBUG   Requirement already satisfied: arrow in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (1.4.0)\ninmanta.pip              DEBUG   Requirement already satisfied: rich in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (15.0.0)\ninmanta.pip              DEBUG   Requirement already satisfied: cffi>=2.0.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from cryptography<51,>=36->inmanta-core==20.1.0.dev0) (2.1.1)\ninmanta.pip              DEBUG   Requirement already satisfied: dnspython>=2.0.0 in ./.env/lib/python3.14/site-packages (from email-validator<3,>=1->inmanta-core==20.1.0.dev0) (2.9.2)\ninmanta.pip              DEBUG   Requirement already satisfied: idna>=2.0.0 in ./.env/lib/python3.14/site-packages (from email-validator<3,>=1->inmanta-core==20.1.0.dev0) (3.22)\ninmanta.pip              DEBUG   Requirement already satisfied: MarkupSafe>=2.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from jinja2~=3.0->inmanta-core==20.1.0.dev0) (3.0.4)\ninmanta.pip              DEBUG   Requirement already satisfied: annotated-types>=0.6.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (0.8.0)\ninmanta.pip              DEBUG   Requirement already satisfied: pydantic-core==2.50.5 in ./.env/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (2.50.5)\ninmanta.pip              DEBUG   Requirement already satisfied: typing-extensions>=4.16.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (4.16.0)\ninmanta.pip              DEBUG   Requirement already satisfied: typing-inspection>=0.4.4 in ./.env/lib/python3.14/site-packages (from pydantic!=2.9.2,~=2.5->inmanta-core==20.1.0.dev0) (0.4.5)\ninmanta.pip              DEBUG   Requirement already satisfied: six>=1.5 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from python-dateutil~=2.0->inmanta-core==20.1.0.dev0) (1.17.0)\ninmanta.pip              DEBUG   Requirement already satisfied: greenlet>=3.0.0rc1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (3.5.6)\ninmanta.pip              DEBUG   Requirement already satisfied: sentinel<1.1,>=0.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (1.0.0)\ninmanta.pip              DEBUG   Requirement already satisfied: sqlakeyset<3.0.0,>=2.0.1695177552 in ./.env/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (2.0.1796008381)\ninmanta.pip              DEBUG   Requirement already satisfied: strawberry-graphql>=0.288.0 in ./.env/lib/python3.14/site-packages (from strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (0.345.4)\ninmanta.pip              DEBUG   Requirement already satisfied: mypy-extensions>=0.3.0 in ./.env/lib/python3.14/site-packages (from typing_inspect~=0.9->inmanta-core==20.1.0.dev0) (1.2.0)\ninmanta.pip              DEBUG   Requirement already satisfied: mitogen in ./.env/lib/python3.14/site-packages (from inmanta-module-mitogen) (0.3.55)\ninmanta.pip              DEBUG   Requirement already satisfied: pycparser in ./.env/lib/python3.14/site-packages (from cffi>=2.0.0->cryptography<51,>=36->inmanta-core==20.1.0.dev0) (3.12)\ninmanta.pip              DEBUG   Requirement already satisfied: text-unidecode>=1.3 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from python-slugify>=4.0.0->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (1.3)\ninmanta.pip              DEBUG   Requirement already satisfied: charset_normalizer<4,>=2 in ./.env/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (3.5.3)\ninmanta.pip              DEBUG   Requirement already satisfied: urllib3<3,>=1.26 in ./.env/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (2.8.1)\ninmanta.pip              DEBUG   Requirement already satisfied: certifi>=2023.5.7 in ./.env/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (2026.11.20)\ninmanta.pip              DEBUG   Requirement already satisfied: cross-web>=0.6.0 in ./.env/lib/python3.14/site-packages (from strawberry-graphql>=0.288.0->strawberry-sqlalchemy-mapper<0.10,>=0.8->inmanta-core==20.1.0.dev0) (0.9.0)\ninmanta.pip              DEBUG   Requirement already satisfied: tzdata in ./.env/lib/python3.14/site-packages (from arrow->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (2026.6)\ninmanta.pip              DEBUG   Requirement already satisfied: chardet<8,>=3.0.2 in ./.env/lib/python3.14/site-packages (from requests[use_chardet_on_py3]->inmanta-core==20.1.0.dev0) (7.7.0)\ninmanta.pip              DEBUG   Requirement already satisfied: markdown-it-py>=2.2.0 in ./.env/lib/python3.14/site-packages (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (4.3.0)\ninmanta.pip              DEBUG   Requirement already satisfied: pygments<3.0.0,>=2.13.0 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (2.21.0)\ninmanta.pip              DEBUG   Requirement already satisfied: mdurl~=0.1 in /home/hugo/.virtualenvs/core314/lib/python3.14/site-packages (from markdown-it-py>=2.2.0->rich->cookiecutter<3,>=1->inmanta-core==20.1.0.dev0) (0.1.2)\ninmanta.module           DEBUG   Successfully installed modules for project\n	0	35b272a2-b894-4598-81cc-6435bf5ff34c
\.


--
-- Data for Name: resource; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resource (environment, resource_id, agent, attributes, attribute_hash, resource_type, resource_id_value, is_undefined, resource_set) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	95e9a7c1-6060-4020-81e2-34e44da87937
87b7caf6-8a9c-47ea-88d1-086e48633655	std::AgentConfig[internal,agentname=localhost]	internal	{"uri": "local:", "purged": false, "mutators": [], "requires": [], "agentname": "localhost", "autostart": true, "references": [], "send_event": false, "report_only": false, "receive_events": true, "purge_on_delete": false}	7ecdc9fdf36cb2fd358f08900eed405b	std::AgentConfig	localhost	f	1a2b26d7-0036-4fb6-b382-25720c71d059
87b7caf6-8a9c-47ea-88d1-086e48633655	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": ["std::AgentConfig[internal,agentname=localhost]"], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	1a2b26d7-0036-4fb6-b382-25720c71d059
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	40ffda51-8455-437e-9acc-28aa4fbb0589
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test_orphan]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3", "path": "/tmp/test_orphan", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28a6be28c87f4e90c3d19f772cc6eb93	fs::File	/tmp/test_orphan	f	58b30d0d-fd1e-42d6-8b6d-aeb2957376d7
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	58b30d0d-fd1e-42d6-8b6d-aeb2957376d7
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	8fb5ae5f-2300-43e1-8c29-a24ec1331e90
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	d688768d-d1ca-412e-93c1-784d6b5bf723
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	0457ccc3-cf53-43c3-b0a7-cf7b60ca53c1
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	9f02468b-b7f9-4e5e-a7dd-b3a47876fed5
db3f3b05-7d6e-4134-bfae-d934043f2587	test::Resource[agent3,key=key3]	agent3	{"key": "key2", "purged": false, "requires": [], "send_event": false}	15902cc7b9aabf14eb50594bc15db266	test::Resource	key3	f	4b320dcc-481e-4edd-82e6-513b8214640d
db3f3b05-7d6e-4134-bfae-d934043f2587	test::Resource[agent2,key=key2]	agent2	{"key": "key2", "purged": false, "requires": [], "send_event": false}	509af84c7d978674472e11ce2cad1b8b	test::Resource	key2	f	e4340efe-6662-4fcc-b691-4073a8f9d0fa
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	localhost	{"via": {"name": "", "method_name": "local"}, "hash": "7110eda4d09e062aa5e4a390b0a572ac0d2c0220", "path": "/tmp/test", "group": "root", "owner": "root", "purged": false, "content": null, "mutators": [], "requires": [], "references": [], "send_event": true, "permissions": 644, "report_only": false, "receive_events": true, "purge_on_delete": false}	28b181a98279db3c2d85305e0c4d43c6	fs::File	/tmp/test	f	b2af7b0b-c062-4b82-b62a-f39de7cb8311
db3f3b05-7d6e-4134-bfae-d934043f2587	test::Resource[agent2,key=key2]	agent2	{"key": "key2", "purged": false, "requires": [], "send_event": false}	509af84c7d978674472e11ce2cad1b8b	test::Resource	key2	f	14ccde45-49cd-4cb6-92d1-865d8c2a17f4
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key1]	agent1	{"key": "key1", "value": "val1", "purged": false, "requires": [], "send_event": true}	84b23b0667021387d0c1651fae901e68	test::Resource	key1	f	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Fail[agent1,key=key2]	agent1	{"key": "key2", "value": "val2", "purged": false, "requires": [], "send_event": true}	fa7087083326c953261c388f13f3df3c	test::Fail	key2	f	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key3]	agent1	{"key": "key3", "value": "val3", "purged": false, "requires": ["test::Fail[agent1,key=key2]"], "send_event": true}	c455b56fd58fef5ebaa9bb23407c7776	test::Resource	key3	f	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key4]	agent1	{"key": "key4", "value": "val4", "purged": false, "requires": [], "send_event": true}	bb59a85a5232ca7dea81b07886770794	test::Resource	key4	t	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key5]	agent1	{"key": "key5", "value": "val5", "purged": false, "requires": ["test::Resource[agent1,key=key4]"], "send_event": true}	ec4c49c4764331f6a32c32375920547e	test::Resource	key5	f	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key6]	agent1	{"key": "key6", "value": "val6", "purged": false, "requires": [], "send_event": true}	e0526e715e0780667151d80df5b87059	test::Resource	key6	f	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key1]	agent1	{"key": "key1", "value": "val1", "purged": false, "requires": [], "send_event": true}	84b23b0667021387d0c1651fae901e68	test::Resource	key1	f	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Fail[agent1,key=key2]	agent1	{"key": "key2", "value": "val2", "purged": false, "requires": [], "send_event": true}	fa7087083326c953261c388f13f3df3c	test::Fail	key2	f	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key3]	agent1	{"key": "key3", "value": "val3", "purged": false, "requires": ["test::Fail[agent1,key=key2]"], "send_event": true}	c455b56fd58fef5ebaa9bb23407c7776	test::Resource	key3	f	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key4]	agent1	{"key": "key4", "value": "val4", "purged": false, "requires": [], "send_event": true}	bb59a85a5232ca7dea81b07886770794	test::Resource	key4	t	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key5]	agent1	{"key": "key5", "value": "val5", "purged": false, "requires": ["test::Resource[agent1,key=key4]"], "send_event": true}	ec4c49c4764331f6a32c32375920547e	test::Resource	key5	f	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key7]	agent1	{"key": "key7", "value": "val7", "purged": false, "requires": [], "send_event": true}	d44ba2dab14d6d9d3897c96167c6e4f8	test::Resource	key7	f	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key8]	agent1	{"key": "key8", "value": "val8", "purged": false, "requires": [], "send_event": true}	920faf6f55781fcff425670046dc957e	test::Resource	key8	f	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key1]	agent1	{"key": "key1", "value": "val1", "purged": false, "requires": [], "send_event": true}	84b23b0667021387d0c1651fae901e68	test::Resource	key1	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Fail[agent1,key=key2]	agent1	{"key": "key2", "value": "val2", "purged": false, "requires": [], "send_event": true}	fa7087083326c953261c388f13f3df3c	test::Fail	key2	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key3]	agent1	{"key": "key3", "value": "val3", "purged": false, "requires": ["test::Fail[agent1,key=key2]"], "send_event": true}	c455b56fd58fef5ebaa9bb23407c7776	test::Resource	key3	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key4]	agent1	{"key": "key4", "value": "val4", "purged": false, "requires": [], "send_event": true}	bb59a85a5232ca7dea81b07886770794	test::Resource	key4	t	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key5]	agent1	{"key": "key5", "value": "val5", "purged": false, "requires": ["test::Resource[agent1,key=key4]"], "send_event": true}	ec4c49c4764331f6a32c32375920547e	test::Resource	key5	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key7]	agent1	{"key": "key7", "value": "val7", "purged": false, "requires": [], "send_event": true}	d44ba2dab14d6d9d3897c96167c6e4f8	test::Resource	key7	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key10]	agent1	{"key": "key10", "value": "val10", "purged": false, "requires": [], "send_event": true, "report_only": true}	a060d3943ce7843d7df5937d47b21669	test::Resource	key10	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key11]	agent1	{"key": "key11", "value": "val11", "purged": false, "requires": [], "send_event": true, "report_only": true}	c31940c3067584e6fcf87bcd660834be	test::Resource	key11	f	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
\.


--
-- Data for Name: resource_diff; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resource_diff (id, environment, resource_id, diff, created) FROM stdin;
1472b131-4c74-48e8-806a-bec2335732ea	6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key10]	{"value": {"current": null, "desired": "val10"}, "purged": {"current": true, "desired": false}}	2026-12-16 09:59:04.101877+01
9ba393f1-5deb-4c25-8bfd-2ea12083cada	6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key11]	{"value": {"current": null, "desired": "val11"}, "purged": {"current": true, "desired": false}}	2026-12-16 09:59:04.111421+01
\.


--
-- Data for Name: resource_persistent_state; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resource_persistent_state (environment, resource_id, last_handler_run_at, last_success, last_produced_events, last_deployed_attribute_hash, last_deployed_version, last_non_deploying_status, resource_type, agent, resource_id_value, current_intent_attribute_hash, is_undefined, last_handler_run, blocked, is_deploying, created, last_handler_run_compliant, non_compliant_diff, orphaned_after) FROM stdin;
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Fail[agent1,key=key2]	2026-12-16 09:59:03.924903+01	\N	2026-12-16 09:59:03.924903+01	fa7087083326c953261c388f13f3df3c	1	failed	test::Fail	agent1	key2	fa7087083326c953261c388f13f3df3c	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:59:03.900567+01	f	\N	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test]	2026-12-16 09:58:11.666489+01	\N	2026-12-16 09:58:11.666489+01	28b181a98279db3c2d85305e0c4d43c6	1	unavailable	fs::File	localhost	/tmp/test	28b181a98279db3c2d85305e0c4d43c6	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:58:11.608712+01	f	\N	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key10]	2026-12-16 09:59:04.101877+01	\N	2026-12-16 09:59:04.101877+01	a060d3943ce7843d7df5937d47b21669	2	non_compliant	test::Resource	agent1	key10	a060d3943ce7843d7df5937d47b21669	f	SUCCESSFUL	NOT_BLOCKED	f	2026-12-16 09:59:04.086322+01	f	1472b131-4c74-48e8-806a-bec2335732ea	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key3]	2026-12-16 09:59:03.928691+01	\N	2026-12-16 09:59:03.928691+01	c455b56fd58fef5ebaa9bb23407c7776	1	skipped	test::Resource	agent1	key3	c455b56fd58fef5ebaa9bb23407c7776	f	SKIPPED	NOT_BLOCKED	f	2026-12-16 09:59:03.900567+01	f	\N	\N
87b7caf6-8a9c-47ea-88d1-086e48633655	std::AgentConfig[internal,agentname=localhost]	2026-12-16 09:58:49.363483+01	\N	2026-12-16 09:58:49.363483+01	7ecdc9fdf36cb2fd358f08900eed405b	1	unavailable	std::AgentConfig	internal	localhost	7ecdc9fdf36cb2fd358f08900eed405b	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:58:49.355669+01	f	\N	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key1]	2026-12-16 09:59:03.933456+01	2026-12-16 09:59:03.929496+01	2026-12-16 09:59:03.933456+01	84b23b0667021387d0c1651fae901e68	1	deployed	test::Resource	agent1	key1	84b23b0667021387d0c1651fae901e68	f	SUCCESSFUL	NOT_BLOCKED	f	2026-12-16 09:59:03.900567+01	t	\N	\N
87b7caf6-8a9c-47ea-88d1-086e48633655	fs::File[localhost,path=/tmp/test]	2026-12-16 09:58:49.367413+01	\N	2026-12-16 09:58:49.367413+01	28b181a98279db3c2d85305e0c4d43c6	1	unavailable	fs::File	localhost	/tmp/test	28b181a98279db3c2d85305e0c4d43c6	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:58:49.355669+01	f	\N	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key7]	2026-12-16 09:59:04.106179+01	2026-12-16 09:59:04.1033+01	2026-12-16 09:59:04.106179+01	d44ba2dab14d6d9d3897c96167c6e4f8	2	deployed	test::Resource	agent1	key7	d44ba2dab14d6d9d3897c96167c6e4f8	f	SUCCESSFUL	NOT_BLOCKED	f	2026-12-16 09:59:04.086322+01	t	\N	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	fs::File[localhost,path=/tmp/test_orphan]	2026-12-16 09:58:50.803475+01	\N	2026-12-16 09:58:50.803475+01	28a6be28c87f4e90c3d19f772cc6eb93	3	unavailable	fs::File	localhost	/tmp/test_orphan	28a6be28c87f4e90c3d19f772cc6eb93	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:58:50.796922+01	f	\N	3
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key11]	2026-12-16 09:59:04.111421+01	\N	2026-12-16 09:59:04.111421+01	c31940c3067584e6fcf87bcd660834be	2	non_compliant	test::Resource	agent1	key11	c31940c3067584e6fcf87bcd660834be	f	SUCCESSFUL	NOT_BLOCKED	f	2026-12-16 09:59:04.086322+01	f	9ba393f1-5deb-4c25-8bfd-2ea12083cada	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	test::Resource[agent2,key=key2]	2026-12-16 09:59:03.439949+01	\N	2026-12-16 09:59:03.439949+01	509af84c7d978674472e11ce2cad1b8b	7	unavailable	test::Resource	agent2	key2	509af84c7d978674472e11ce2cad1b8b	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:59:03.433073+01	f	\N	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	test::Resource[agent3,key=key3]	2026-12-16 09:59:03.442239+01	\N	2026-12-16 09:59:03.442239+01	15902cc7b9aabf14eb50594bc15db266	7	unavailable	test::Resource	agent3	key3	15902cc7b9aabf14eb50594bc15db266	f	FAILED	NOT_BLOCKED	f	2026-12-16 09:59:03.433073+01	f	\N	7
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key4]	\N	\N	\N	\N	\N	available	test::Resource	agent1	key4	bb59a85a5232ca7dea81b07886770794	t	NEW	BLOCKED	f	2026-12-16 09:59:03.900567+01	\N	\N	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key5]	\N	\N	\N	\N	\N	available	test::Resource	agent1	key5	ec4c49c4764331f6a32c32375920547e	f	NEW	BLOCKED	f	2026-12-16 09:59:03.900567+01	\N	\N	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key6]	2026-12-16 09:59:03.937519+01	2026-12-16 09:59:03.93432+01	2026-12-16 09:59:03.937519+01	e0526e715e0780667151d80df5b87059	1	deployed	test::Resource	agent1	key6	e0526e715e0780667151d80df5b87059	f	SUCCESSFUL	NOT_BLOCKED	f	2026-12-16 09:59:03.900567+01	t	\N	1
6991a89d-9da8-47a4-a862-cb6322eefea8	test::Resource[agent1,key=key9]	2026-12-16 09:59:04.097905+01	2026-12-16 09:59:04.089939+01	2026-12-16 09:59:04.097905+01	a2101e55beec503a0c2501581a60b24e	2	deployed	test::Resource	agent1	key9	a2101e55beec503a0c2501581a60b24e	f	SUCCESSFUL	NOT_BLOCKED	f	2026-12-16 09:59:04.086322+01	t	\N	\N
\.


--
-- Data for Name: resource_set; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resource_set (environment, id, name) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	95e9a7c1-6060-4020-81e2-34e44da87937	\N
87b7caf6-8a9c-47ea-88d1-086e48633655	1a2b26d7-0036-4fb6-b382-25720c71d059	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	40ffda51-8455-437e-9acc-28aa4fbb0589	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	58b30d0d-fd1e-42d6-8b6d-aeb2957376d7	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	8fb5ae5f-2300-43e1-8c29-a24ec1331e90	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	d688768d-d1ca-412e-93c1-784d6b5bf723	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	0457ccc3-cf53-43c3-b0a7-cf7b60ca53c1	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	9f02468b-b7f9-4e5e-a7dd-b3a47876fed5	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	4b320dcc-481e-4edd-82e6-513b8214640d	set-b
db3f3b05-7d6e-4134-bfae-d934043f2587	e4340efe-6662-4fcc-b691-4073a8f9d0fa	set-a
db3f3b05-7d6e-4134-bfae-d934043f2587	b2af7b0b-c062-4b82-b62a-f39de7cb8311	\N
db3f3b05-7d6e-4134-bfae-d934043f2587	14ccde45-49cd-4cb6-92d1-865d8c2a17f4	set-a
6991a89d-9da8-47a4-a862-cb6322eefea8	21aeef85-2163-441a-a372-79b2f77ebaed	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8	\N
6991a89d-9da8-47a4-a862-cb6322eefea8	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc	\N
\.


--
-- Data for Name: resource_set_configuration_model; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resource_set_configuration_model (environment, model, resource_set) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	1	95e9a7c1-6060-4020-81e2-34e44da87937
87b7caf6-8a9c-47ea-88d1-086e48633655	1	1a2b26d7-0036-4fb6-b382-25720c71d059
db3f3b05-7d6e-4134-bfae-d934043f2587	2	40ffda51-8455-437e-9acc-28aa4fbb0589
db3f3b05-7d6e-4134-bfae-d934043f2587	3	58b30d0d-fd1e-42d6-8b6d-aeb2957376d7
db3f3b05-7d6e-4134-bfae-d934043f2587	4	8fb5ae5f-2300-43e1-8c29-a24ec1331e90
db3f3b05-7d6e-4134-bfae-d934043f2587	5	d688768d-d1ca-412e-93c1-784d6b5bf723
db3f3b05-7d6e-4134-bfae-d934043f2587	6	0457ccc3-cf53-43c3-b0a7-cf7b60ca53c1
db3f3b05-7d6e-4134-bfae-d934043f2587	7	9f02468b-b7f9-4e5e-a7dd-b3a47876fed5
db3f3b05-7d6e-4134-bfae-d934043f2587	7	4b320dcc-481e-4edd-82e6-513b8214640d
db3f3b05-7d6e-4134-bfae-d934043f2587	7	e4340efe-6662-4fcc-b691-4073a8f9d0fa
db3f3b05-7d6e-4134-bfae-d934043f2587	8	b2af7b0b-c062-4b82-b62a-f39de7cb8311
db3f3b05-7d6e-4134-bfae-d934043f2587	8	14ccde45-49cd-4cb6-92d1-865d8c2a17f4
6991a89d-9da8-47a4-a862-cb6322eefea8	1	21aeef85-2163-441a-a372-79b2f77ebaed
6991a89d-9da8-47a4-a862-cb6322eefea8	2	532bf132-6e44-4cc8-a9fd-5dd6bfb697f8
6991a89d-9da8-47a4-a862-cb6322eefea8	3	8ea225a8-864a-45e4-ac6b-5004dc0b2dfc
\.


--
-- Data for Name: resourceaction; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resourceaction (action_id, action, started, finished, messages, status, changes, change, environment, version, resource_version_ids) FROM stdin;
9c6a883e-eb7a-4b97-9f8d-b4e6063fdc01	store	2026-12-16 09:58:11.487261+01	2026-12-16 09:58:11.494102+01	{"{\\"msg\\": \\"Successfully stored version 1\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 1}, \\"timestamp\\": \\"2026-12-16T09:58:11.494119+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	1	{"fs::File[localhost,path=/tmp/test],v=1"}
315c0580-ebb1-4fb1-86a8-0b0b722375fc	deploy	2026-12-16 09:58:11.632843+01	2026-12-16 09:58:11.666489+01	{"{\\"msg\\": \\"Unable to deserialize fs::File[localhost,path=/tmp/test],v=1: No resource class registered for entity fs::File\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"cause\\": \\"No resource class registered for entity fs::File\\", \\"resource_id\\": \\"fs::File[localhost,path=/tmp/test],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:58:11.664014+01:00\\"}"}	unavailable	\N	nochange	db3f3b05-7d6e-4134-bfae-d934043f2587	1	{"fs::File[localhost,path=/tmp/test],v=1"}
04f40876-aeb8-4640-9c8e-aab3c8fa8e2f	store	2026-12-16 09:58:49.313163+01	2026-12-16 09:58:49.321052+01	{"{\\"msg\\": \\"Successfully stored version 1\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 1}, \\"timestamp\\": \\"2026-12-16T09:58:49.321074+01:00\\"}"}	\N	\N	\N	87b7caf6-8a9c-47ea-88d1-086e48633655	1	{"std::AgentConfig[internal,agentname=localhost],v=1","fs::File[localhost,path=/tmp/test],v=1"}
c1353555-632b-442d-b25c-d27dd68be7fc	deploy	2026-12-16 09:58:49.361804+01	2026-12-16 09:58:49.363483+01	{"{\\"msg\\": \\"Unable to deserialize std::AgentConfig[internal,agentname=localhost],v=1: No resource class registered for entity std::AgentConfig\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"cause\\": \\"No resource class registered for entity std::AgentConfig\\", \\"resource_id\\": \\"std::AgentConfig[internal,agentname=localhost],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:58:49.362897+01:00\\"}"}	unavailable	\N	nochange	87b7caf6-8a9c-47ea-88d1-086e48633655	1	{"std::AgentConfig[internal,agentname=localhost],v=1"}
45e31145-f0e6-4a4f-aeba-1b4e63f98d72	deploy	2026-12-16 09:58:49.366205+01	2026-12-16 09:58:49.367413+01	{"{\\"msg\\": \\"Unable to deserialize fs::File[localhost,path=/tmp/test],v=1: No resource class registered for entity fs::File\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"cause\\": \\"No resource class registered for entity fs::File\\", \\"resource_id\\": \\"fs::File[localhost,path=/tmp/test],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:58:49.366944+01:00\\"}"}	unavailable	\N	nochange	87b7caf6-8a9c-47ea-88d1-086e48633655	1	{"fs::File[localhost,path=/tmp/test],v=1"}
00f0a452-2248-46b0-9f79-854ea1ffe3a5	store	2026-12-16 09:58:50.041417+01	2026-12-16 09:58:50.049919+01	{"{\\"msg\\": \\"Successfully stored version 2\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 2}, \\"timestamp\\": \\"2026-12-16T09:58:50.049946+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	2	{"fs::File[localhost,path=/tmp/test],v=2"}
08ab6c72-737e-42e9-b918-f6e258902fc5	store	2026-12-16 09:58:50.711662+01	2026-12-16 09:58:50.715125+01	{"{\\"msg\\": \\"Successfully stored version 3\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 3}, \\"timestamp\\": \\"2026-12-16T09:58:50.715151+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	3	{"fs::File[localhost,path=/tmp/test_orphan],v=3","fs::File[localhost,path=/tmp/test],v=3"}
74e30c74-900f-45c1-83ca-dcbd32215a4d	deploy	2026-12-16 09:58:50.801321+01	2026-12-16 09:58:50.803475+01	{"{\\"msg\\": \\"Unable to deserialize fs::File[localhost,path=/tmp/test_orphan],v=3: No resource class registered for entity fs::File\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"cause\\": \\"No resource class registered for entity fs::File\\", \\"resource_id\\": \\"fs::File[localhost,path=/tmp/test_orphan],v=3\\"}, \\"timestamp\\": \\"2026-12-16T09:58:50.802960+01:00\\"}"}	unavailable	\N	nochange	db3f3b05-7d6e-4134-bfae-d934043f2587	3	{"fs::File[localhost,path=/tmp/test_orphan],v=3"}
69954e19-7fed-4611-973e-07d746c9b882	store	2026-12-16 09:58:51.48927+01	2026-12-16 09:58:51.492499+01	{"{\\"msg\\": \\"Successfully stored version 4\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 4}, \\"timestamp\\": \\"2026-12-16T09:58:51.492524+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	4	{"fs::File[localhost,path=/tmp/test],v=4"}
ce77cb9a-6e75-4d3d-83f5-7a401822834b	store	2026-12-16 09:58:52.175164+01	2026-12-16 09:58:52.177267+01	{"{\\"msg\\": \\"Successfully stored version 5\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 5}, \\"timestamp\\": \\"2026-12-16T09:58:52.177276+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	5	{"fs::File[localhost,path=/tmp/test],v=5"}
96aaa5e0-18e2-45a5-9909-47f55e825a1c	store	2026-12-16 09:59:03.338306+01	2026-12-16 09:59:03.340287+01	{"{\\"msg\\": \\"Successfully stored version 6\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 6}, \\"timestamp\\": \\"2026-12-16T09:59:03.340297+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	6	{"fs::File[localhost,path=/tmp/test],v=6"}
8ad7cf81-45ce-47d9-8c16-055b3457ab9a	store	2026-12-16 09:59:03.402172+01	2026-12-16 09:59:03.412126+01	{"{\\"msg\\": \\"Successfully stored version 7\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 7}, \\"timestamp\\": \\"2026-12-16T09:59:03.412144+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	7	{"fs::File[localhost,path=/tmp/test],v=7","test::Resource[agent3,key=key3],v=7","test::Resource[agent2,key=key2],v=7"}
f9b2e3ae-ca0d-4fa2-9270-7eaa0f1064fa	deploy	2026-12-16 09:59:03.438202+01	2026-12-16 09:59:03.439949+01	{"{\\"msg\\": \\"Unable to deserialize test::Resource[agent2,key=key2],v=7: Resource with id test::Resource[agent2,key=key2],v=7 does not have field value\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"cause\\": \\"Resource with id test::Resource[agent2,key=key2],v=7 does not have field value\\", \\"resource_id\\": \\"test::Resource[agent2,key=key2],v=7\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.439378+01:00\\"}"}	unavailable	\N	nochange	db3f3b05-7d6e-4134-bfae-d934043f2587	7	{"test::Resource[agent2,key=key2],v=7"}
44f8ea3d-4e75-4526-bbab-baeeeea498ca	deploy	2026-12-16 09:59:03.440013+01	2026-12-16 09:59:03.442239+01	{"{\\"msg\\": \\"Unable to deserialize test::Resource[agent3,key=key3],v=7: Resource with id test::Resource[agent3,key=key3],v=7 does not have field value\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"cause\\": \\"Resource with id test::Resource[agent3,key=key3],v=7 does not have field value\\", \\"resource_id\\": \\"test::Resource[agent3,key=key3],v=7\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.441578+01:00\\"}"}	unavailable	\N	nochange	db3f3b05-7d6e-4134-bfae-d934043f2587	7	{"test::Resource[agent3,key=key3],v=7"}
1b87b86b-3e1a-40f8-87ea-d1b1317607a7	store	2026-12-16 09:59:03.575739+01	2026-12-16 09:59:03.612924+01	{"{\\"msg\\": \\"Successfully stored version 8\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 8}, \\"timestamp\\": \\"2026-12-16T09:59:03.612971+01:00\\"}"}	\N	\N	\N	db3f3b05-7d6e-4134-bfae-d934043f2587	8	{"test::Resource[agent2,key=key2],v=8","fs::File[localhost,path=/tmp/test],v=8"}
07eb7e62-4d0d-4c2e-a125-1a468fc94354	store	2026-12-16 09:59:03.884088+01	2026-12-16 09:59:03.892535+01	{"{\\"msg\\": \\"Successfully stored version 1\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 1}, \\"timestamp\\": \\"2026-12-16T09:59:03.892570+01:00\\"}"}	\N	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Fail[agent1,key=key2],v=1","test::Resource[agent1,key=key5],v=1","test::Resource[agent1,key=key1],v=1","test::Resource[agent1,key=key6],v=1","test::Resource[agent1,key=key3],v=1","test::Resource[agent1,key=key4],v=1"}
e32dd262-faf0-4e96-8c72-8b8ba158a9bb	deploy	2026-12-16 09:59:03.915133+01	2026-12-16 09:59:03.924903+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: 554de9ec-6c1e-4247-8396-daad27a5af8d).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 1, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Fail\\", \\"attribute_value\\": \\"key2\\"}, \\"deploy_id\\": \\"554de9ec-6c1e-4247-8396-daad27a5af8d\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.923510+01:00\\"}","{\\"msg\\": \\"An error occurred during deployment of test::Fail[agent1,key=key2] (exception: Exception(''))\\", \\"args\\": [], \\"level\\": \\"ERROR\\", \\"kwargs\\": {\\"exception\\": \\"Exception('')\\", \\"traceback\\": \\"Traceback (most recent call last):\\\\n  File \\\\\\"/home/hugo/work/inmanta/github-repos/inmanta-core-10824-c/src/inmanta/agent/handler.py\\\\\\", line 966, in execute\\\\n    self.do_changes(ctx, resource, changes)\\\\n    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^\\\\n  File \\\\\\"/home/hugo/work/inmanta/github-repos/inmanta-core-10824-c/tests/conftest.py\\\\\\", line 2616, in do_changes\\\\n    raise Exception()\\\\nException\\\\n\\", \\"resource_id\\": \\"test::Fail[agent1,key=key2]\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.924343+01:00\\"}","{\\"msg\\": \\"End run for resource test::Fail[agent1,key=key2],v=1. (deploy_id: 554de9ec-6c1e-4247-8396-daad27a5af8d) - duration: 0.0013 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Fail[agent1,key=key2],v=1\\", \\"duration\\": 0.0012977123260498047, \\"deploy_id\\": \\"554de9ec-6c1e-4247-8396-daad27a5af8d\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.924858+01:00\\"}"}	failed	{"test::Fail[agent1,key=key2],v=1": {"value": {"current": null, "desired": "val2"}, "purged": {"current": true, "desired": false}}}	nochange	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Fail[agent1,key=key2],v=1"}
df16d6e5-7597-4b07-876e-ed3a33af217b	deploy	2026-12-16 09:59:03.927778+01	2026-12-16 09:59:03.928691+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: d0e9451d-bdab-4a58-b53d-cb391d0194f7).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 1, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key3\\"}, \\"deploy_id\\": \\"d0e9451d-bdab-4a58-b53d-cb391d0194f7\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.928482+01:00\\"}","{\\"msg\\": \\"Resource test::Resource[agent1,key=key3],v=1 skipped due to failed dependencies: ['test::Fail[agent1,key=key2]']\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"failed\\": \\"['test::Fail[agent1,key=key2]']\\", \\"resource\\": \\"test::Resource[agent1,key=key3],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.928584+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key3],v=1. (deploy_id: d0e9451d-bdab-4a58-b53d-cb391d0194f7) - duration: 0.0001 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key3],v=1\\", \\"duration\\": 0.0001373291015625, \\"deploy_id\\": \\"d0e9451d-bdab-4a58-b53d-cb391d0194f7\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.928658+01:00\\"}"}	skipped	\N	nochange	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key3],v=1"}
1507b364-f9e0-4974-92e4-b2f741ad91a7	deploy	2026-12-16 09:59:03.929527+01	2026-12-16 09:59:03.933456+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: 70bc78de-f683-48cd-bdc0-30b815a4fc7a).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 1, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key1\\"}, \\"deploy_id\\": \\"70bc78de-f683-48cd-bdc0-30b815a4fc7a\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.930144+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key1],v=1. (deploy_id: 70bc78de-f683-48cd-bdc0-30b815a4fc7a) - duration: 0.0032 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key1],v=1\\", \\"duration\\": 0.00323486328125, \\"deploy_id\\": \\"70bc78de-f683-48cd-bdc0-30b815a4fc7a\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.933418+01:00\\"}"}	deployed	{"test::Resource[agent1,key=key1],v=1": {"value": {"current": null, "desired": "val1"}, "purged": {"current": true, "desired": false}}}	created	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key1],v=1"}
5b9c1e3a-5881-40a3-a3ea-f42ba3092cfc	deploy	2026-12-16 09:59:03.934353+01	2026-12-16 09:59:03.937519+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: 6bbb47cd-0c7c-479d-8f89-1a593df3c2b3).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 1, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key6\\"}, \\"deploy_id\\": \\"6bbb47cd-0c7c-479d-8f89-1a593df3c2b3\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.935010+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key6],v=1. (deploy_id: 6bbb47cd-0c7c-479d-8f89-1a593df3c2b3) - duration: 0.0024 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key6],v=1\\", \\"duration\\": 0.0024328231811523438, \\"deploy_id\\": \\"6bbb47cd-0c7c-479d-8f89-1a593df3c2b3\\"}, \\"timestamp\\": \\"2026-12-16T09:59:03.937483+01:00\\"}"}	deployed	{"test::Resource[agent1,key=key6],v=1": {"value": {"current": null, "desired": "val6"}, "purged": {"current": true, "desired": false}}}	created	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key6],v=1"}
f2ce7379-a90b-400e-9d34-aa9e5764f35d	dryrun	2026-12-16 09:59:04.063134+01	2026-12-16 09:59:04.064795+01	{"{\\"msg\\": \\"Running dryrun for test::Fail[agent1,key=key2],v=1 dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392.\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Fail[agent1,key=key2],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.063308+01:00\\"}","{\\"msg\\": \\"Finished dryrun for test::Fail[agent1,key=key2],v=1. dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392 - duration 0.0012 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"duration\\": 0.0012104511260986328, \\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Fail[agent1,key=key2],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.064704+01:00\\"}"}	dry	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Fail[agent1,key=key2],v=1"}
dd828b8f-1661-4c97-9286-5516f2e93dee	dryrun	2026-12-16 09:59:04.073906+01	2026-12-16 09:59:04.07473+01	{"{\\"msg\\": \\"Running dryrun for test::Resource[agent1,key=key1],v=1 dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392.\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key1],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.074051+01:00\\"}","{\\"msg\\": \\"Finished dryrun for test::Resource[agent1,key=key1],v=1. dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392 - duration 0.0005 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"duration\\": 0.0004868507385253906, \\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key1],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.074668+01:00\\"}"}	dry	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key1],v=1"}
0144474b-5b33-48fc-ba7e-bd603ec89e2e	dryrun	2026-12-16 09:59:04.07999+01	2026-12-16 09:59:04.080892+01	{"{\\"msg\\": \\"Running dryrun for test::Resource[agent1,key=key3],v=1 dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392.\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key3],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.080139+01:00\\"}","{\\"msg\\": \\"Finished dryrun for test::Resource[agent1,key=key3],v=1. dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392 - duration 0.0006 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"duration\\": 0.0005717277526855469, \\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key3],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.080834+01:00\\"}"}	dry	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key3],v=1"}
82a71d9b-02a3-419a-b59e-2323e59a7d10	dryrun	2026-12-16 09:59:04.084506+01	2026-12-16 09:59:04.084805+01	{"{\\"msg\\": \\"Running dryrun for test::Resource[agent1,key=key5],v=1 dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392.\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key5],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.084557+01:00\\"}","{\\"msg\\": \\"Finished dryrun for test::Resource[agent1,key=key5],v=1. dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392 - duration 0.0002 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"duration\\": 0.00018334388732910156, \\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key5],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.084788+01:00\\"}"}	dry	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key5],v=1"}
0d87d132-27e4-4208-b312-f0b1defec654	dryrun	2026-12-16 09:59:04.08648+01	2026-12-16 09:59:04.08685+01	{"{\\"msg\\": \\"Running dryrun for test::Resource[agent1,key=key6],v=1 dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392.\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key6],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.086517+01:00\\"}","{\\"msg\\": \\"Finished dryrun for test::Resource[agent1,key=key6],v=1. dry_run_id: 91bf8774-1a1e-4048-ad43-1e6a760b2392 - duration 0.0003 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"duration\\": 0.0002734661102294922, \\"dry_run_id\\": \\"91bf8774-1a1e-4048-ad43-1e6a760b2392\\", \\"resource_id\\": \\"test::Resource[agent1,key=key6],v=1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.086828+01:00\\"}"}	dry	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	1	{"test::Resource[agent1,key=key6],v=1"}
f803ff6c-ab60-47fa-bd27-3bf9eb65393a	store	2026-12-16 09:59:04.232978+01	2026-12-16 09:59:04.234961+01	{"{\\"msg\\": \\"Successfully stored version 3\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 3}, \\"timestamp\\": \\"2026-12-16T09:59:04.234971+01:00\\"}"}	\N	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	3	{"test::Resource[agent1,key=key3],v=3","test::Resource[agent1,key=key8],v=3","test::Resource[agent1,key=key1],v=3","test::Fail[agent1,key=key2],v=3","test::Resource[agent1,key=key7],v=3","test::Resource[agent1,key=key4],v=3","test::Resource[agent1,key=key5],v=3"}
89a325bf-760e-424d-b887-bbdfbc4fbe4b	store	2026-12-16 09:59:04.071412+01	2026-12-16 09:59:04.08146+01	{"{\\"msg\\": \\"Successfully stored version 2\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"version\\": 2}, \\"timestamp\\": \\"2026-12-16T09:59:04.081479+01:00\\"}"}	\N	\N	\N	6991a89d-9da8-47a4-a862-cb6322eefea8	2	{"test::Resource[agent1,key=key3],v=2","test::Resource[agent1,key=key7],v=2","test::Resource[agent1,key=key11],v=2","test::Resource[agent1,key=key1],v=2","test::Resource[agent1,key=key5],v=2","test::Resource[agent1,key=key4],v=2","test::Fail[agent1,key=key2],v=2","test::Resource[agent1,key=key10],v=2","test::Resource[agent1,key=key9],v=2"}
c6c59133-905d-4082-a71a-4ab052cc4214	deploy	2026-12-16 09:59:04.089983+01	2026-12-16 09:59:04.097905+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: 87fada4e-51a4-4f7a-9599-4521dff90e29).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 2, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key9\\"}, \\"deploy_id\\": \\"87fada4e-51a4-4f7a-9599-4521dff90e29\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.091414+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key9],v=2. (deploy_id: 87fada4e-51a4-4f7a-9599-4521dff90e29) - duration: 0.0064 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key9],v=2\\", \\"duration\\": 0.006403684616088867, \\"deploy_id\\": \\"87fada4e-51a4-4f7a-9599-4521dff90e29\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.097864+01:00\\"}"}	deployed	{"test::Resource[agent1,key=key9],v=2": {"value": {"current": null, "desired": "val9"}, "purged": {"current": true, "desired": false}}}	created	6991a89d-9da8-47a4-a862-cb6322eefea8	2	{"test::Resource[agent1,key=key9],v=2"}
361b5f7a-14bb-47fa-abe7-7c6d6667f869	deploy	2026-12-16 09:59:04.098815+01	2026-12-16 09:59:04.101877+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: 11649ee9-c0af-4545-8088-c45708c6b528).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 2, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key10\\"}, \\"deploy_id\\": \\"11649ee9-c0af-4545-8088-c45708c6b528\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.099476+01:00\\"}","{\\"msg\\": \\"Resource test::Resource[agent1,key=key10] was marked as non-compliant.\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"changes\\": {\\"value\\": {\\"current\\": null, \\"desired\\": \\"val10\\"}, \\"purged\\": {\\"current\\": true, \\"desired\\": false}}, \\"resource_id\\": \\"test::Resource[agent1,key=key10]\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.099682+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key10],v=2. (deploy_id: 11649ee9-c0af-4545-8088-c45708c6b528) - duration: 0.0023 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key10],v=2\\", \\"duration\\": 0.002323150634765625, \\"deploy_id\\": \\"11649ee9-c0af-4545-8088-c45708c6b528\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.101839+01:00\\"}"}	non_compliant	{"test::Resource[agent1,key=key10],v=2": {"value": {"current": null, "desired": "val10"}, "purged": {"current": true, "desired": false}}}	nochange	6991a89d-9da8-47a4-a862-cb6322eefea8	2	{"test::Resource[agent1,key=key10],v=2"}
f49246f1-251c-4738-b1f4-c3f772ee582f	deploy	2026-12-16 09:59:04.103337+01	2026-12-16 09:59:04.106179+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: a22c4766-5563-45e7-afa2-3b1592f828e1).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 2, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key7\\"}, \\"deploy_id\\": \\"a22c4766-5563-45e7-afa2-3b1592f828e1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.103904+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key7],v=2. (deploy_id: a22c4766-5563-45e7-afa2-3b1592f828e1) - duration: 0.0022 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key7],v=2\\", \\"duration\\": 0.002202749252319336, \\"deploy_id\\": \\"a22c4766-5563-45e7-afa2-3b1592f828e1\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.106146+01:00\\"}"}	deployed	{"test::Resource[agent1,key=key7],v=2": {"value": {"current": null, "desired": "val7"}, "purged": {"current": true, "desired": false}}}	created	6991a89d-9da8-47a4-a862-cb6322eefea8	2	{"test::Resource[agent1,key=key7],v=2"}
3b3dee72-b22a-4dce-8031-c6702d0be890	deploy	2026-12-16 09:59:04.106935+01	2026-12-16 09:59:04.111421+01	{"{\\"msg\\": \\"Start run because a new version was released (deploy_id: 837d0c8d-bd0e-426d-b21d-87853396d306).\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"reason\\": \\"a new version was released\\", \\"resource\\": {\\"version\\": 2, \\"attribute\\": \\"key\\", \\"agent_name\\": \\"agent1\\", \\"entity_type\\": \\"test::Resource\\", \\"attribute_value\\": \\"key11\\"}, \\"deploy_id\\": \\"837d0c8d-bd0e-426d-b21d-87853396d306\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.107489+01:00\\"}","{\\"msg\\": \\"Resource test::Resource[agent1,key=key11] was marked as non-compliant.\\", \\"args\\": [], \\"level\\": \\"INFO\\", \\"kwargs\\": {\\"changes\\": {\\"value\\": {\\"current\\": null, \\"desired\\": \\"val11\\"}, \\"purged\\": {\\"current\\": true, \\"desired\\": false}}, \\"resource_id\\": \\"test::Resource[agent1,key=key11]\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.107694+01:00\\"}","{\\"msg\\": \\"End run for resource test::Resource[agent1,key=key11],v=2. (deploy_id: 837d0c8d-bd0e-426d-b21d-87853396d306) - duration: 0.0038 s\\", \\"args\\": [], \\"level\\": \\"DEBUG\\", \\"kwargs\\": {\\"r_id\\": \\"test::Resource[agent1,key=key11],v=2\\", \\"duration\\": 0.0037682056427001953, \\"deploy_id\\": \\"837d0c8d-bd0e-426d-b21d-87853396d306\\"}, \\"timestamp\\": \\"2026-12-16T09:59:04.111321+01:00\\"}"}	non_compliant	{"test::Resource[agent1,key=key11],v=2": {"value": {"current": null, "desired": "val11"}, "purged": {"current": true, "desired": false}}}	nochange	6991a89d-9da8-47a4-a862-cb6322eefea8	2	{"test::Resource[agent1,key=key11],v=2"}
\.


--
-- Data for Name: resourceaction_resource; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resourceaction_resource (environment, resource_action_id, resource_id, resource_version) FROM stdin;
db3f3b05-7d6e-4134-bfae-d934043f2587	9c6a883e-eb7a-4b97-9f8d-b4e6063fdc01	fs::File[localhost,path=/tmp/test]	1
db3f3b05-7d6e-4134-bfae-d934043f2587	315c0580-ebb1-4fb1-86a8-0b0b722375fc	fs::File[localhost,path=/tmp/test]	1
87b7caf6-8a9c-47ea-88d1-086e48633655	04f40876-aeb8-4640-9c8e-aab3c8fa8e2f	std::AgentConfig[internal,agentname=localhost]	1
87b7caf6-8a9c-47ea-88d1-086e48633655	04f40876-aeb8-4640-9c8e-aab3c8fa8e2f	fs::File[localhost,path=/tmp/test]	1
87b7caf6-8a9c-47ea-88d1-086e48633655	c1353555-632b-442d-b25c-d27dd68be7fc	std::AgentConfig[internal,agentname=localhost]	1
87b7caf6-8a9c-47ea-88d1-086e48633655	45e31145-f0e6-4a4f-aeba-1b4e63f98d72	fs::File[localhost,path=/tmp/test]	1
db3f3b05-7d6e-4134-bfae-d934043f2587	00f0a452-2248-46b0-9f79-854ea1ffe3a5	fs::File[localhost,path=/tmp/test]	2
db3f3b05-7d6e-4134-bfae-d934043f2587	08ab6c72-737e-42e9-b918-f6e258902fc5	fs::File[localhost,path=/tmp/test_orphan]	3
db3f3b05-7d6e-4134-bfae-d934043f2587	08ab6c72-737e-42e9-b918-f6e258902fc5	fs::File[localhost,path=/tmp/test]	3
db3f3b05-7d6e-4134-bfae-d934043f2587	74e30c74-900f-45c1-83ca-dcbd32215a4d	fs::File[localhost,path=/tmp/test_orphan]	3
db3f3b05-7d6e-4134-bfae-d934043f2587	69954e19-7fed-4611-973e-07d746c9b882	fs::File[localhost,path=/tmp/test]	4
db3f3b05-7d6e-4134-bfae-d934043f2587	ce77cb9a-6e75-4d3d-83f5-7a401822834b	fs::File[localhost,path=/tmp/test]	5
db3f3b05-7d6e-4134-bfae-d934043f2587	96aaa5e0-18e2-45a5-9909-47f55e825a1c	fs::File[localhost,path=/tmp/test]	6
db3f3b05-7d6e-4134-bfae-d934043f2587	8ad7cf81-45ce-47d9-8c16-055b3457ab9a	fs::File[localhost,path=/tmp/test]	7
db3f3b05-7d6e-4134-bfae-d934043f2587	8ad7cf81-45ce-47d9-8c16-055b3457ab9a	test::Resource[agent3,key=key3]	7
db3f3b05-7d6e-4134-bfae-d934043f2587	8ad7cf81-45ce-47d9-8c16-055b3457ab9a	test::Resource[agent2,key=key2]	7
db3f3b05-7d6e-4134-bfae-d934043f2587	f9b2e3ae-ca0d-4fa2-9270-7eaa0f1064fa	test::Resource[agent2,key=key2]	7
db3f3b05-7d6e-4134-bfae-d934043f2587	44f8ea3d-4e75-4526-bbab-baeeeea498ca	test::Resource[agent3,key=key3]	7
db3f3b05-7d6e-4134-bfae-d934043f2587	1b87b86b-3e1a-40f8-87ea-d1b1317607a7	test::Resource[agent2,key=key2]	8
db3f3b05-7d6e-4134-bfae-d934043f2587	1b87b86b-3e1a-40f8-87ea-d1b1317607a7	fs::File[localhost,path=/tmp/test]	8
6991a89d-9da8-47a4-a862-cb6322eefea8	07eb7e62-4d0d-4c2e-a125-1a468fc94354	test::Fail[agent1,key=key2]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	07eb7e62-4d0d-4c2e-a125-1a468fc94354	test::Resource[agent1,key=key5]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	07eb7e62-4d0d-4c2e-a125-1a468fc94354	test::Resource[agent1,key=key1]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	07eb7e62-4d0d-4c2e-a125-1a468fc94354	test::Resource[agent1,key=key6]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	07eb7e62-4d0d-4c2e-a125-1a468fc94354	test::Resource[agent1,key=key3]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	07eb7e62-4d0d-4c2e-a125-1a468fc94354	test::Resource[agent1,key=key4]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	e32dd262-faf0-4e96-8c72-8b8ba158a9bb	test::Fail[agent1,key=key2]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	df16d6e5-7597-4b07-876e-ed3a33af217b	test::Resource[agent1,key=key3]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	1507b364-f9e0-4974-92e4-b2f741ad91a7	test::Resource[agent1,key=key1]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	5b9c1e3a-5881-40a3-a3ea-f42ba3092cfc	test::Resource[agent1,key=key6]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	f2ce7379-a90b-400e-9d34-aa9e5764f35d	test::Fail[agent1,key=key2]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	dd828b8f-1661-4c97-9286-5516f2e93dee	test::Resource[agent1,key=key1]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key3]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key7]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key11]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key1]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key5]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key4]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Fail[agent1,key=key2]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key10]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	89a325bf-760e-424d-b887-bbdfbc4fbe4b	test::Resource[agent1,key=key9]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	0144474b-5b33-48fc-ba7e-bd603ec89e2e	test::Resource[agent1,key=key3]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	82a71d9b-02a3-419a-b59e-2323e59a7d10	test::Resource[agent1,key=key5]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	0d87d132-27e4-4208-b312-f0b1defec654	test::Resource[agent1,key=key6]	1
6991a89d-9da8-47a4-a862-cb6322eefea8	c6c59133-905d-4082-a71a-4ab052cc4214	test::Resource[agent1,key=key9]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	361b5f7a-14bb-47fa-abe7-7c6d6667f869	test::Resource[agent1,key=key10]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	f49246f1-251c-4738-b1f4-c3f772ee582f	test::Resource[agent1,key=key7]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	3b3dee72-b22a-4dce-8031-c6702d0be890	test::Resource[agent1,key=key11]	2
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Resource[agent1,key=key3]	3
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Resource[agent1,key=key8]	3
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Resource[agent1,key=key1]	3
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Fail[agent1,key=key2]	3
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Resource[agent1,key=key7]	3
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Resource[agent1,key=key4]	3
6991a89d-9da8-47a4-a862-cb6322eefea8	f803ff6c-ab60-47fa-bd27-3bf9eb65393a	test::Resource[agent1,key=key5]	3
\.


--
-- Data for Name: role; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.role (id, name) FROM stdin;
\.


--
-- Data for Name: role_assignment; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.role_assignment (user_id, environment, role_id) FROM stdin;
\.


--
-- Data for Name: scheduler; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.scheduler (environment, last_processed_model_version) FROM stdin;
87b7caf6-8a9c-47ea-88d1-086e48633655	1
db3f3b05-7d6e-4134-bfae-d934043f2587	8
6991a89d-9da8-47a4-a862-cb6322eefea8	2
\.


--
-- Data for Name: schedulersession; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.schedulersession (hostname, environment, first_seen, expired, sid) FROM stdin;
hugo-Latitude-5421	db3f3b05-7d6e-4134-bfae-d934043f2587	2026-12-16 09:57:54.359599+01	\N	e7685358-6bec-4f9e-8f34-87d0bc833360
hugo-Latitude-5421	87b7caf6-8a9c-47ea-88d1-086e48633655	2026-12-16 09:57:54.466204+01	\N	99908c6e-99af-4362-ace0-cfce9efc421a
hugo-Latitude-5421	6991a89d-9da8-47a4-a862-cb6322eefea8	2026-12-16 09:59:03.746691+01	2026-12-16 09:59:04.227058+01	6a8e8940-c8d1-46ee-b2b0-1405fb64c65b
\.


--
-- Data for Name: schemamanager; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.schemamanager (name, installed_versions) FROM stdin;
core	{1,202211230,202212010,202301100,202301110,202301120,202301160,202301170,202301190,202302200,202302270,202303070,202303071,202304060,202304070,202306060,202308010,202308020,202308100,202309120,202309130,202310040,202310090,202310180,202311170,202312190,202401160,202401260,202402080,202402130,202403010,202403110,202403120,202403210,202403220,202403280,202407290,202409090,202410310,202411140,202501140,202503030,202504040,202504220,202505090,202505150,202505260,202506160,202506250,202507030,202507080,202508040,202509050,202509090,202509100,202509110,202509180,202510150,202511030,202511100,202511180,202601020,202601080,202601130,202601260,202601270,202603040,202605060,202605150,202607040,202607130,202607150,202610050,202610051,202610150,202610160,202610161,202610280,202611160,202611170,202612080,202612160}
\.


--
-- Data for Name: token; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.token (jti, created_by, client_types, environment, issued_at, expires_at, last_used, revoked_at) FROM stdin;
\.


--
-- Data for Name: unknownparameter; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.unknownparameter (id, name, environment, source, resource_id, version, metadata, resolved) FROM stdin;
\.


--
-- Name: agent_modules agent_modules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_modules
    ADD CONSTRAINT agent_modules_pkey PRIMARY KEY (environment, cm_version, inmanta_module_name, agent_name);


--
-- Name: agent agent_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent
    ADD CONSTRAINT agent_pkey PRIMARY KEY (environment, name);


--
-- Name: schedulersession agentprocess_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schedulersession
    ADD CONSTRAINT agentprocess_pkey PRIMARY KEY (sid);


--
-- Name: compile compile_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compile
    ADD CONSTRAINT compile_pkey PRIMARY KEY (id);


--
-- Name: configurationmodel_modules configurationmodel_modules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configurationmodel_modules
    ADD CONSTRAINT configurationmodel_modules_pkey PRIMARY KEY (environment, cm_version, inmanta_module_name);


--
-- Name: configurationmodel configurationmodel_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configurationmodel
    ADD CONSTRAINT configurationmodel_pkey PRIMARY KEY (environment, version);


--
-- Name: discoveredresource discoveredresource_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discoveredresource
    ADD CONSTRAINT discoveredresource_pkey PRIMARY KEY (environment, discovered_resource_id);


--
-- Name: dryrun dryrun_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dryrun
    ADD CONSTRAINT dryrun_pkey PRIMARY KEY (id);


--
-- Name: dryrun_resource dryrun_resource_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dryrun_resource
    ADD CONSTRAINT dryrun_resource_pkey PRIMARY KEY (dryrun_id, resource_id);


--
-- Name: environment environment_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environment
    ADD CONSTRAINT environment_pkey PRIMARY KEY (id);


--
-- Name: environmentmetricsgauge environmentmetricsgauge_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environmentmetricsgauge
    ADD CONSTRAINT environmentmetricsgauge_pkey PRIMARY KEY (environment, "timestamp", metric_name, category);


--
-- Name: environmentmetricstimer environmentmetricstimer_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environmentmetricstimer
    ADD CONSTRAINT environmentmetricstimer_pkey PRIMARY KEY (environment, "timestamp", metric_name, category);


--
-- Name: file file_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file
    ADD CONSTRAINT file_pkey PRIMARY KEY (content_hash);


--
-- Name: inmanta_module inmanta_module_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inmanta_module
    ADD CONSTRAINT inmanta_module_pkey PRIMARY KEY (environment, name, version);


--
-- Name: module_files module_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.module_files
    ADD CONSTRAINT module_files_pkey PRIMARY KEY (environment, inmanta_module_name, inmanta_module_version, path);


--
-- Name: notification notification_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification
    ADD CONSTRAINT notification_pkey PRIMARY KEY (environment, id);


--
-- Name: parameter parameter_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parameter
    ADD CONSTRAINT parameter_pkey PRIMARY KEY (id);


--
-- Name: project project_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project
    ADD CONSTRAINT project_name_key UNIQUE (name);


--
-- Name: project project_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project
    ADD CONSTRAINT project_pkey PRIMARY KEY (id);


--
-- Name: report report_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report
    ADD CONSTRAINT report_pkey PRIMARY KEY (id);


--
-- Name: resource_diff resource_diff_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_diff
    ADD CONSTRAINT resource_diff_pkey PRIMARY KEY (id);


--
-- Name: resource_persistent_state resource_persistent_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_persistent_state
    ADD CONSTRAINT resource_persistent_state_pkey PRIMARY KEY (environment, resource_id);


--
-- Name: resource resource_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource
    ADD CONSTRAINT resource_pkey PRIMARY KEY (environment, resource_set, resource_id);


--
-- Name: resource_set_configuration_model resource_set_configuration_model_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_set_configuration_model
    ADD CONSTRAINT resource_set_configuration_model_pkey PRIMARY KEY (environment, model, resource_set);


--
-- Name: resource_set resource_set_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_set
    ADD CONSTRAINT resource_set_pkey PRIMARY KEY (environment, id);


--
-- Name: resourceaction resourceaction_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resourceaction
    ADD CONSTRAINT resourceaction_pkey PRIMARY KEY (action_id);


--
-- Name: resourceaction_resource resourceaction_resource_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resourceaction_resource
    ADD CONSTRAINT resourceaction_resource_pkey PRIMARY KEY (environment, resource_id, resource_version, resource_action_id);


--
-- Name: role_assignment role_assignment_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_assignment
    ADD CONSTRAINT role_assignment_pkey PRIMARY KEY (user_id, environment, role_id);


--
-- Name: role role_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role
    ADD CONSTRAINT role_name_key UNIQUE (name);


--
-- Name: role role_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role
    ADD CONSTRAINT role_pkey PRIMARY KEY (id);


--
-- Name: scheduler scheduler_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduler
    ADD CONSTRAINT scheduler_pkey PRIMARY KEY (environment);


--
-- Name: schemamanager schemamanager_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schemamanager
    ADD CONSTRAINT schemamanager_pkey PRIMARY KEY (name);


--
-- Name: token token_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.token
    ADD CONSTRAINT token_pkey PRIMARY KEY (jti);


--
-- Name: unknownparameter unknownparameter_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.unknownparameter
    ADD CONSTRAINT unknownparameter_pkey PRIMARY KEY (id);


--
-- Name: inmanta_user user_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inmanta_user
    ADD CONSTRAINT user_pkey PRIMARY KEY (id);


--
-- Name: inmanta_user user_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inmanta_user
    ADD CONSTRAINT user_username_key UNIQUE (username);


--
-- Name: agent_modules_environment_agent_name_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_modules_environment_agent_name_index ON public.agent_modules USING btree (environment, agent_name);


--
-- Name: compile_completed_environment_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX compile_completed_environment_idx ON public.compile USING btree (completed, environment);


--
-- Name: compile_env_remote_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX compile_env_remote_id_index ON public.compile USING btree (environment, remote_id);


--
-- Name: compile_env_requested_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX compile_env_requested_index ON public.compile USING btree (environment, requested);


--
-- Name: compile_env_started_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX compile_env_started_index ON public.compile USING btree (environment, started DESC);


--
-- Name: compile_environment_version_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX compile_environment_version_index ON public.compile USING btree (environment, version);


--
-- Name: compile_substitute_compile_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX compile_substitute_compile_id_index ON public.compile USING btree (substitute_compile_id);


--
-- Name: configurationmodel_env_released_version_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX configurationmodel_env_released_version_index ON public.configurationmodel USING btree (environment, released, version DESC);


--
-- Name: configurationmodel_env_version_total_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX configurationmodel_env_version_total_index ON public.configurationmodel USING btree (environment, version DESC, total);


--
-- Name: configurationmodel_modules_env_module_name_module_version_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX configurationmodel_modules_env_module_name_module_version_index ON public.configurationmodel_modules USING btree (environment, inmanta_module_name, inmanta_module_version);


--
-- Name: discoveredresource_env_lower_discovered_resource_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX discoveredresource_env_lower_discovered_resource_id_index ON public.discoveredresource USING btree (environment, lower((discovered_resource_id)::text), discovered_resource_id);


--
-- Name: dryrun_env_model_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX dryrun_env_model_index ON public.dryrun USING btree (environment, model);


--
-- Name: environment_name_project_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX environment_name_project_index ON public.environment USING btree (project, name);


--
-- Name: notification_env_created_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX notification_env_created_id_index ON public.notification USING btree (environment, created DESC, id);


--
-- Name: parameter_env_name_resource_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX parameter_env_name_resource_id_index ON public.parameter USING btree (environment, name, resource_id);


--
-- Name: parameter_environment_resource_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX parameter_environment_resource_id_index ON public.parameter USING btree (environment, resource_id);


--
-- Name: parameter_metadata_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX parameter_metadata_index ON public.parameter USING gin (metadata jsonb_path_ops);


--
-- Name: parameter_updated_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX parameter_updated_index ON public.parameter USING btree (updated);


--
-- Name: report_compile_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX report_compile_index ON public.report USING btree (compile);


--
-- Name: report_started_compile_returncode; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX report_started_compile_returncode ON public.report USING btree (compile, returncode);


--
-- Name: resource_attributes_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_attributes_index ON public.resource USING gin (attributes jsonb_path_ops);


--
-- Name: resource_diff_environment_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_diff_environment_created ON public.resource_diff USING btree (environment, created);


--
-- Name: resource_diff_environment_resource_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_diff_environment_resource_id ON public.resource_diff USING btree (environment, resource_id);


--
-- Name: resource_env_attr_hash_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_env_attr_hash_index ON public.resource USING btree (environment, attribute_hash);


--
-- Name: resource_environment_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_environment_agent_idx ON public.resource USING btree (environment, agent);


--
-- Name: resource_environment_resource_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_environment_resource_id_index ON public.resource USING btree (environment, resource_id);


--
-- Name: resource_environment_resource_id_value_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_environment_resource_id_value_index ON public.resource USING btree (environment, resource_id_value);


--
-- Name: resource_environment_resource_set_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_environment_resource_set_id_index ON public.resource USING btree (environment, resource_set);


--
-- Name: resource_environment_resource_type_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_environment_resource_type_index ON public.resource USING btree (environment, resource_type);


--
-- Name: resource_persistent_state_env_lower_agent_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_persistent_state_env_lower_agent_index ON public.resource_persistent_state USING btree (environment, lower((agent)::text), agent, lower((resource_id)::text));


--
-- Name: resource_persistent_state_env_lower_resource_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_persistent_state_env_lower_resource_id_index ON public.resource_persistent_state USING btree (environment, lower((resource_id)::text), resource_id);


--
-- Name: resource_persistent_state_env_lower_resource_id_value_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_persistent_state_env_lower_resource_id_value_index ON public.resource_persistent_state USING btree (environment, lower((resource_id_value)::text), resource_id_value, lower((resource_id)::text));


--
-- Name: resource_persistent_state_env_lower_resource_type_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_persistent_state_env_lower_resource_type_index ON public.resource_persistent_state USING btree (environment, lower((resource_type)::text), resource_type, lower((resource_id)::text));


--
-- Name: resource_persistent_state_environment_orphaned_after_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_persistent_state_environment_orphaned_after_index ON public.resource_persistent_state USING btree (environment) WHERE (orphaned_after IS NULL);


--
-- Name: resource_persistent_state_environment_resource_id_orphaned_afte; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_persistent_state_environment_resource_id_orphaned_afte ON public.resource_persistent_state USING btree (environment, resource_id, orphaned_after);


--
-- Name: resource_requires_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_requires_index ON public.resource USING gin (((attributes -> 'requires'::text)));


--
-- Name: resource_set_configuration_model_environment_resource_set_id_in; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_set_configuration_model_environment_resource_set_id_in ON public.resource_set_configuration_model USING btree (environment, resource_set);


--
-- Name: resource_set_environment_name_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resource_set_environment_name_id_index ON public.resource_set USING btree (environment, name, id);


--
-- Name: resourceaction_environment_action_started_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resourceaction_environment_action_started_index ON public.resourceaction USING btree (environment, action, started DESC);


--
-- Name: resourceaction_environment_version_started_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resourceaction_environment_version_started_index ON public.resourceaction USING btree (environment, version, started DESC);


--
-- Name: resourceaction_resource_environment_resource_version_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resourceaction_resource_environment_resource_version_index ON public.resourceaction_resource USING btree (environment, resource_version);


--
-- Name: resourceaction_resource_resource_action_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resourceaction_resource_resource_action_id_index ON public.resourceaction_resource USING btree (resource_action_id);


--
-- Name: resourceaction_started_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX resourceaction_started_index ON public.resourceaction USING btree (started);


--
-- Name: schedulersession_env_expired_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX schedulersession_env_expired_index ON public.schedulersession USING btree (environment, expired);


--
-- Name: schedulersession_env_hostname_expired_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX schedulersession_env_hostname_expired_index ON public.schedulersession USING btree (environment, hostname, expired);


--
-- Name: schedulersession_expired_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX schedulersession_expired_index ON public.schedulersession USING btree (expired) WHERE (expired IS NULL);


--
-- Name: schedulersession_sid_expired_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX schedulersession_sid_expired_index ON public.schedulersession USING btree (sid, expired);


--
-- Name: token_environment_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX token_environment_index ON public.token USING btree (environment);


--
-- Name: unknownparameter_env_version_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX unknownparameter_env_version_index ON public.unknownparameter USING btree (environment, version);


--
-- Name: unknownparameter_resolved_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX unknownparameter_resolved_index ON public.unknownparameter USING btree (resolved);


--
-- Name: agent agent_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent
    ADD CONSTRAINT agent_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: agent_modules agent_modules_environment_agent_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_modules
    ADD CONSTRAINT agent_modules_environment_agent_name_fkey FOREIGN KEY (environment, agent_name) REFERENCES public.agent(environment, name) ON DELETE CASCADE;


--
-- Name: agent_modules agent_modules_environment_cm_version_inmanta_module_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_modules
    ADD CONSTRAINT agent_modules_environment_cm_version_inmanta_module_name_fkey FOREIGN KEY (environment, cm_version, inmanta_module_name) REFERENCES public.configurationmodel_modules(environment, cm_version, inmanta_module_name) ON DELETE CASCADE;


--
-- Name: schedulersession agentprocess_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schedulersession
    ADD CONSTRAINT agentprocess_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: compile compile_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compile
    ADD CONSTRAINT compile_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: compile compile_substitute_compile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compile
    ADD CONSTRAINT compile_substitute_compile_id_fkey FOREIGN KEY (substitute_compile_id) REFERENCES public.compile(id) ON DELETE CASCADE;


--
-- Name: configurationmodel configurationmodel_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configurationmodel
    ADD CONSTRAINT configurationmodel_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: configurationmodel_modules configurationmodel_modules_env_module_name_module_version_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configurationmodel_modules
    ADD CONSTRAINT configurationmodel_modules_env_module_name_module_version_fkey FOREIGN KEY (environment, inmanta_module_name, inmanta_module_version) REFERENCES public.inmanta_module(environment, name, version) ON DELETE RESTRICT;


--
-- Name: configurationmodel_modules configurationmodel_modules_environment_cm_version_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configurationmodel_modules
    ADD CONSTRAINT configurationmodel_modules_environment_cm_version_fkey FOREIGN KEY (environment, cm_version) REFERENCES public.configurationmodel(environment, version) ON DELETE CASCADE;


--
-- Name: dryrun dryrun_environment_model_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dryrun
    ADD CONSTRAINT dryrun_environment_model_fkey FOREIGN KEY (environment, model) REFERENCES public.configurationmodel(environment, version) ON DELETE CASCADE;


--
-- Name: dryrun_resource dryrun_resource_dryrun_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dryrun_resource
    ADD CONSTRAINT dryrun_resource_dryrun_id_fkey FOREIGN KEY (dryrun_id) REFERENCES public.dryrun(id) ON DELETE CASCADE;


--
-- Name: environment environment_project_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environment
    ADD CONSTRAINT environment_project_fkey FOREIGN KEY (project) REFERENCES public.project(id) ON DELETE CASCADE;


--
-- Name: environmentmetricsgauge environmentmetricsgauge_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environmentmetricsgauge
    ADD CONSTRAINT environmentmetricsgauge_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: environmentmetricstimer environmentmetricstimer_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environmentmetricstimer
    ADD CONSTRAINT environmentmetricstimer_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: inmanta_module inmanta_module_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inmanta_module
    ADD CONSTRAINT inmanta_module_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: module_files module_files_environment_inmanta_module_name_inmanta_modul_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.module_files
    ADD CONSTRAINT module_files_environment_inmanta_module_name_inmanta_modul_fkey FOREIGN KEY (environment, inmanta_module_name, inmanta_module_version) REFERENCES public.inmanta_module(environment, name, version) ON DELETE CASCADE;


--
-- Name: module_files module_files_file_content_hash_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.module_files
    ADD CONSTRAINT module_files_file_content_hash_fkey FOREIGN KEY (file_content_hash) REFERENCES public.file(content_hash) ON DELETE RESTRICT;


--
-- Name: notification notification_compile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification
    ADD CONSTRAINT notification_compile_id_fkey FOREIGN KEY (compile_id) REFERENCES public.compile(id) ON DELETE CASCADE;


--
-- Name: notification notification_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification
    ADD CONSTRAINT notification_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: parameter parameter_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parameter
    ADD CONSTRAINT parameter_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: report report_compile_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report
    ADD CONSTRAINT report_compile_fkey FOREIGN KEY (compile) REFERENCES public.compile(id) ON DELETE CASCADE;


--
-- Name: resource_diff resource_diff_environment_resource_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_diff
    ADD CONSTRAINT resource_diff_environment_resource_id_fkey FOREIGN KEY (environment, resource_id) REFERENCES public.resource_persistent_state(environment, resource_id) ON DELETE CASCADE;


--
-- Name: resource_persistent_state resource_persistent_state_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_persistent_state
    ADD CONSTRAINT resource_persistent_state_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: resource_persistent_state resource_persistent_state_non_compliant_diff_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_persistent_state
    ADD CONSTRAINT resource_persistent_state_non_compliant_diff_fkey FOREIGN KEY (non_compliant_diff) REFERENCES public.resource_diff(id) ON DELETE RESTRICT;


--
-- Name: resource resource_resource_set_id_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource
    ADD CONSTRAINT resource_resource_set_id_environment_fkey FOREIGN KEY (resource_set, environment) REFERENCES public.resource_set(id, environment) ON DELETE CASCADE;


--
-- Name: resource_set_configuration_model resource_set_configuration_mod_environment_resource_set_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_set_configuration_model
    ADD CONSTRAINT resource_set_configuration_mod_environment_resource_set_id_fkey FOREIGN KEY (environment, resource_set) REFERENCES public.resource_set(environment, id);


--
-- Name: resource_set_configuration_model resource_set_configuration_model_environment_model_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_set_configuration_model
    ADD CONSTRAINT resource_set_configuration_model_environment_model_fkey FOREIGN KEY (environment, model) REFERENCES public.configurationmodel(environment, version) ON DELETE CASCADE;


--
-- Name: resource_set resource_set_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resource_set
    ADD CONSTRAINT resource_set_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: resourceaction resourceaction_environment_version_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resourceaction
    ADD CONSTRAINT resourceaction_environment_version_fkey FOREIGN KEY (environment, version) REFERENCES public.configurationmodel(environment, version) ON DELETE CASCADE;


--
-- Name: resourceaction_resource resourceaction_resource_resource_action_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resourceaction_resource
    ADD CONSTRAINT resourceaction_resource_resource_action_id_fkey FOREIGN KEY (resource_action_id) REFERENCES public.resourceaction(action_id) ON DELETE CASCADE;


--
-- Name: role_assignment role_assignment_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_assignment
    ADD CONSTRAINT role_assignment_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: role_assignment role_assignment_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_assignment
    ADD CONSTRAINT role_assignment_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.role(id) ON DELETE RESTRICT;


--
-- Name: role_assignment role_assignment_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_assignment
    ADD CONSTRAINT role_assignment_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.inmanta_user(id) ON DELETE CASCADE;


--
-- Name: scheduler scheduler_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduler
    ADD CONSTRAINT scheduler_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: token token_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.token
    ADD CONSTRAINT token_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: unknownparameter unknownparameter_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.unknownparameter
    ADD CONSTRAINT unknownparameter_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- Name: unknownparameter unknownparameter_environment_version_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.unknownparameter
    ADD CONSTRAINT unknownparameter_environment_version_fkey FOREIGN KEY (environment, version) REFERENCES public.configurationmodel(environment, version) ON DELETE CASCADE;


--
-- Name: discoveredresource unmanagedresource_environment_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discoveredresource
    ADD CONSTRAINT unmanagedresource_environment_fkey FOREIGN KEY (environment) REFERENCES public.environment(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

