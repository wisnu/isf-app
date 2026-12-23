--
-- PostgreSQL database dump
--

\restrict 3Y8SXfrfUfXwWi3GWzUUMOaRTPxQAZDinGp9r4uIkzdEf5SXZcZA9CvetEn9A6v

-- Dumped from database version 16.15 (Ubuntu 16.15-1.pgdg24.04+2)
-- Dumped by pg_dump version 16.15 (Ubuntu 16.15-1.pgdg24.04+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: isf_auth; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA isf_auth;


--
-- Name: SCHEMA isf_auth; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA isf_auth IS 'isf-app authorization data — role-to-menu mapping. Owned by isf-app.';


--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA public;


--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS 'standard public schema';


--
-- Name: bump_menu_cache_version(); Type: FUNCTION; Schema: isf_auth; Owner: -
--

CREATE FUNCTION isf_auth.bump_menu_cache_version() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    INSERT INTO isf_auth.menu_cache_version (id, version, updated_at)
    VALUES (1, 1, NOW())
    ON CONFLICT (id) DO UPDATE
    SET version = isf_auth.menu_cache_version.version + 1,
        updated_at = NOW();
    RETURN NULL;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: audit_log; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.audit_log (
    id bigint NOT NULL,
    ts timestamp with time zone DEFAULT now() NOT NULL,
    event character varying(80) NOT NULL,
    user_id character varying(20),
    tenant_id character varying(40),
    ip character varying(64),
    ua text,
    payload jsonb
);


--
-- Name: TABLE audit_log; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.audit_log IS 'Append-only audit log untuk event auth (login_success/failed, logout, refresh, dst).';


--
-- Name: audit_log_id_seq; Type: SEQUENCE; Schema: isf_auth; Owner: -
--

CREATE SEQUENCE isf_auth.audit_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: audit_log_id_seq; Type: SEQUENCE OWNED BY; Schema: isf_auth; Owner: -
--

ALTER SEQUENCE isf_auth.audit_log_id_seq OWNED BY isf_auth.audit_log.id;


--
-- Name: export_job; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.export_job (
    id uuid NOT NULL,
    user_id character varying(20) NOT NULL,
    report character varying(60) NOT NULL,
    format character varying(10) NOT NULL,
    title character varying(300) NOT NULL,
    params jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(10) DEFAULT 'QUEUED'::character varying NOT NULL,
    bytes_written bigint DEFAULT 0 NOT NULL,
    file_name character varying(200),
    file_size bigint,
    file_path character varying(200),
    error character varying(500),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    expires_at timestamp with time zone,
    heartbeat_at timestamp with time zone,
    CONSTRAINT export_job_format_check CHECK (((format)::text = ANY ((ARRAY['xlsx'::character varying, 'csv'::character varying])::text[]))),
    CONSTRAINT export_job_status_check CHECK (((status)::text = ANY ((ARRAY['QUEUED'::character varying, 'RUNNING'::character varying, 'DONE'::character varying, 'FAILED'::character varying, 'EXPIRED'::character varying])::text[])))
);


--
-- Name: login_failure; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.login_failure (
    id bigint NOT NULL,
    username character varying(255) NOT NULL,
    ip character varying(64) DEFAULT ''::character varying NOT NULL,
    failed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: login_failure_id_seq; Type: SEQUENCE; Schema: isf_auth; Owner: -
--

CREATE SEQUENCE isf_auth.login_failure_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: login_failure_id_seq; Type: SEQUENCE OWNED BY; Schema: isf_auth; Owner: -
--

ALTER SEQUENCE isf_auth.login_failure_id_seq OWNED BY isf_auth.login_failure.id;


--
-- Name: menu; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.menu (
    menu_key character varying(64) NOT NULL,
    label character varying(120) NOT NULL,
    group_label character varying(60) NOT NULL,
    route_path character varying(200),
    sort_order integer DEFAULT 0 NOT NULL,
    status character(1) DEFAULT 'A'::bpchar NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE menu; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.menu IS 'Master menu webapp. Mirror dari frontend AppSidebar.vue.';


--
-- Name: menu_cache_version; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.menu_cache_version (
    id smallint DEFAULT 1 NOT NULL,
    version bigint DEFAULT 0 NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT menu_cache_version_id_check CHECK ((id = 1))
);


--
-- Name: push_subscription; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.push_subscription (
    id bigint NOT NULL,
    user_id character varying(20) NOT NULL,
    endpoint text NOT NULL,
    p256dh text NOT NULL,
    auth text NOT NULL,
    user_agent character varying(300),
    last_seen_max_id bigint,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_used_at timestamp with time zone,
    session_id bigint
);


--
-- Name: push_subscription_id_seq; Type: SEQUENCE; Schema: isf_auth; Owner: -
--

CREATE SEQUENCE isf_auth.push_subscription_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: push_subscription_id_seq; Type: SEQUENCE OWNED BY; Schema: isf_auth; Owner: -
--

ALTER SEQUENCE isf_auth.push_subscription_id_seq OWNED BY isf_auth.push_subscription.id;


--
-- Name: push_test_rate; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.push_test_rate (
    user_id character varying(20) NOT NULL,
    last_test_at timestamp with time zone NOT NULL
);


--
-- Name: role_menu_permission; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.role_menu_permission (
    id integer NOT NULL,
    role_id character varying(50) NOT NULL,
    menu_key character varying(100) NOT NULL,
    action character varying(20) NOT NULL,
    updated_by character varying(100),
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT role_menu_permission_action_check CHECK (((action)::text = ANY (ARRAY[('view'::character varying)::text, ('tambah'::character varying)::text, ('edit'::character varying)::text, ('hapus'::character varying)::text, ('detail'::character varying)::text])))
);


--
-- Name: role_menu_permission_id_seq; Type: SEQUENCE; Schema: isf_auth; Owner: -
--

CREATE SEQUENCE isf_auth.role_menu_permission_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: role_menu_permission_id_seq; Type: SEQUENCE OWNED BY; Schema: isf_auth; Owner: -
--

ALTER SEQUENCE isf_auth.role_menu_permission_id_seq OWNED BY isf_auth.role_menu_permission.id;


--
-- Name: tenant_memberships; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.tenant_memberships (
    user_id character varying(20) NOT NULL,
    tenant_id character varying(40) NOT NULL,
    is_default boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE tenant_memberships; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.tenant_memberships IS 'Mapping user ↔ tenant + flag default.';


--
-- Name: tenants; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.tenants (
    id character varying(40) NOT NULL,
    name character varying(120) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE tenants; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.tenants IS 'Daftar tenant per portal (perusahaan_a, perusahaan_b).';


--
-- Name: user_credentials; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.user_credentials (
    user_id character varying(20) NOT NULL,
    password_hash text NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE user_credentials; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.user_credentials IS 'bcrypt password hash per user (provider password).';


--
-- Name: user_provider_links; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.user_provider_links (
    user_id character varying(20) NOT NULL,
    provider character varying(40) NOT NULL,
    external_id text NOT NULL,
    email character varying(255),
    linked_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE user_provider_links; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.user_provider_links IS 'Link user ke IdP eksternal (Google sub + email).';


--
-- Name: user_session; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.user_session (
    id bigint NOT NULL,
    token_hash bytea NOT NULL,
    user_id character varying(20),
    data jsonb DEFAULT '{}'::jsonb NOT NULL,
    auth_method character varying(20),
    user_agent character varying(300),
    ip character varying(64),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen_at timestamp with time zone DEFAULT now() NOT NULL,
    expires_at timestamp with time zone NOT NULL
);


--
-- Name: user_session_id_seq; Type: SEQUENCE; Schema: isf_auth; Owner: -
--

CREATE SEQUENCE isf_auth.user_session_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_session_id_seq; Type: SEQUENCE OWNED BY; Schema: isf_auth; Owner: -
--

ALTER SEQUENCE isf_auth.user_session_id_seq OWNED BY isf_auth.user_session.id;


--
-- Name: users; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.users (
    id character varying(20) NOT NULL,
    username character varying(120) NOT NULL,
    display_name character varying(200) NOT NULL,
    status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    session_version integer DEFAULT 0 NOT NULL
);


--
-- Name: TABLE users; Type: COMMENT; Schema: isf_auth; Owner: -
--

COMMENT ON TABLE isf_auth.users IS 'Portal-level identitas. username uppercase (normalized di boundary BFF).';


--
-- Name: webauthn_credential; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.webauthn_credential (
    id bigint NOT NULL,
    user_id character varying(20) NOT NULL,
    credential_id bytea NOT NULL,
    public_key bytea NOT NULL,
    sign_count bigint DEFAULT 0 NOT NULL,
    transports text[],
    rp_id character varying(255) NOT NULL,
    name character varying(100) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_used_at timestamp with time zone
);


--
-- Name: webauthn_credential_id_seq; Type: SEQUENCE; Schema: isf_auth; Owner: -
--

CREATE SEQUENCE isf_auth.webauthn_credential_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: webauthn_credential_id_seq; Type: SEQUENCE OWNED BY; Schema: isf_auth; Owner: -
--

ALTER SEQUENCE isf_auth.webauthn_credential_id_seq OWNED BY isf_auth.webauthn_credential.id;


--
-- Name: webauthn_user; Type: TABLE; Schema: isf_auth; Owner: -
--

CREATE TABLE isf_auth.webauthn_user (
    user_id character varying(20) NOT NULL,
    user_handle bytea NOT NULL
);


--
-- Name: audit_log id; Type: DEFAULT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.audit_log ALTER COLUMN id SET DEFAULT nextval('isf_auth.audit_log_id_seq'::regclass);


--
-- Name: login_failure id; Type: DEFAULT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.login_failure ALTER COLUMN id SET DEFAULT nextval('isf_auth.login_failure_id_seq'::regclass);


--
-- Name: push_subscription id; Type: DEFAULT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.push_subscription ALTER COLUMN id SET DEFAULT nextval('isf_auth.push_subscription_id_seq'::regclass);


--
-- Name: role_menu_permission id; Type: DEFAULT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.role_menu_permission ALTER COLUMN id SET DEFAULT nextval('isf_auth.role_menu_permission_id_seq'::regclass);


--
-- Name: user_session id; Type: DEFAULT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_session ALTER COLUMN id SET DEFAULT nextval('isf_auth.user_session_id_seq'::regclass);


--
-- Name: webauthn_credential id; Type: DEFAULT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_credential ALTER COLUMN id SET DEFAULT nextval('isf_auth.webauthn_credential_id_seq'::regclass);


--
-- Name: audit_log audit_log_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.audit_log
    ADD CONSTRAINT audit_log_pkey PRIMARY KEY (id);


--
-- Name: export_job export_job_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.export_job
    ADD CONSTRAINT export_job_pkey PRIMARY KEY (id);


--
-- Name: login_failure login_failure_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.login_failure
    ADD CONSTRAINT login_failure_pkey PRIMARY KEY (id);


--
-- Name: menu_cache_version menu_cache_version_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.menu_cache_version
    ADD CONSTRAINT menu_cache_version_pkey PRIMARY KEY (id);


--
-- Name: menu menu_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.menu
    ADD CONSTRAINT menu_pkey PRIMARY KEY (menu_key);


--
-- Name: push_subscription push_subscription_endpoint_key; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.push_subscription
    ADD CONSTRAINT push_subscription_endpoint_key UNIQUE (endpoint);


--
-- Name: push_subscription push_subscription_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.push_subscription
    ADD CONSTRAINT push_subscription_pkey PRIMARY KEY (id);


--
-- Name: push_test_rate push_test_rate_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.push_test_rate
    ADD CONSTRAINT push_test_rate_pkey PRIMARY KEY (user_id);


--
-- Name: role_menu_permission role_menu_permission_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.role_menu_permission
    ADD CONSTRAINT role_menu_permission_pkey PRIMARY KEY (id);


--
-- Name: tenant_memberships tenant_memberships_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.tenant_memberships
    ADD CONSTRAINT tenant_memberships_pkey PRIMARY KEY (user_id, tenant_id);


--
-- Name: tenants tenants_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.tenants
    ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);


--
-- Name: role_menu_permission uq_role_menu_action; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.role_menu_permission
    ADD CONSTRAINT uq_role_menu_action UNIQUE (role_id, menu_key, action);


--
-- Name: user_credentials user_credentials_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_credentials
    ADD CONSTRAINT user_credentials_pkey PRIMARY KEY (user_id);


--
-- Name: user_provider_links user_provider_links_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_provider_links
    ADD CONSTRAINT user_provider_links_pkey PRIMARY KEY (user_id, provider);


--
-- Name: user_provider_links user_provider_links_provider_external_id_key; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_provider_links
    ADD CONSTRAINT user_provider_links_provider_external_id_key UNIQUE (provider, external_id);


--
-- Name: user_session user_session_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_session
    ADD CONSTRAINT user_session_pkey PRIMARY KEY (id);


--
-- Name: user_session user_session_token_hash_key; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_session
    ADD CONSTRAINT user_session_token_hash_key UNIQUE (token_hash);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: webauthn_credential webauthn_credential_credential_id_key; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_credential
    ADD CONSTRAINT webauthn_credential_credential_id_key UNIQUE (credential_id);


--
-- Name: webauthn_credential webauthn_credential_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_credential
    ADD CONSTRAINT webauthn_credential_pkey PRIMARY KEY (id);


--
-- Name: webauthn_user webauthn_user_pkey; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_user
    ADD CONSTRAINT webauthn_user_pkey PRIMARY KEY (user_id);


--
-- Name: webauthn_user webauthn_user_user_handle_key; Type: CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_user
    ADD CONSTRAINT webauthn_user_user_handle_key UNIQUE (user_handle);


--
-- Name: idx_audit_event_ts; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX idx_audit_event_ts ON isf_auth.audit_log USING btree (event, ts);


--
-- Name: idx_audit_user_ts; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX idx_audit_user_ts ON isf_auth.audit_log USING btree (user_id, ts);


--
-- Name: idx_login_failure_key_ts; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX idx_login_failure_key_ts ON isf_auth.login_failure USING btree (username, ip, failed_at);


--
-- Name: idx_login_failure_ts; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX idx_login_failure_ts ON isf_auth.login_failure USING btree (failed_at);


--
-- Name: ix_export_job_status; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_export_job_status ON isf_auth.export_job USING btree (status);


--
-- Name: ix_export_job_user_created; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_export_job_user_created ON isf_auth.export_job USING btree (user_id, created_at DESC);


--
-- Name: ix_push_subscription_session; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_push_subscription_session ON isf_auth.push_subscription USING btree (session_id);


--
-- Name: ix_push_subscription_user; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_push_subscription_user ON isf_auth.push_subscription USING btree (user_id);


--
-- Name: ix_user_session_expiry; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_user_session_expiry ON isf_auth.user_session USING btree (expires_at);


--
-- Name: ix_user_session_user; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_user_session_user ON isf_auth.user_session USING btree (user_id);


--
-- Name: ix_webauthn_credential_user; Type: INDEX; Schema: isf_auth; Owner: -
--

CREATE INDEX ix_webauthn_credential_user ON isf_auth.webauthn_credential USING btree (user_id);


--
-- Name: role_menu_permission trg_role_menu_permission_cache_version; Type: TRIGGER; Schema: isf_auth; Owner: -
--

CREATE TRIGGER trg_role_menu_permission_cache_version AFTER INSERT OR DELETE OR UPDATE OR TRUNCATE ON isf_auth.role_menu_permission FOR EACH STATEMENT EXECUTE FUNCTION isf_auth.bump_menu_cache_version();


--
-- Name: export_job export_job_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.export_job
    ADD CONSTRAINT export_job_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: push_subscription push_subscription_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.push_subscription
    ADD CONSTRAINT push_subscription_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: push_test_rate push_test_rate_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.push_test_rate
    ADD CONSTRAINT push_test_rate_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: tenant_memberships tenant_memberships_tenant_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.tenant_memberships
    ADD CONSTRAINT tenant_memberships_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES isf_auth.tenants(id) ON DELETE CASCADE;


--
-- Name: tenant_memberships tenant_memberships_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.tenant_memberships
    ADD CONSTRAINT tenant_memberships_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: user_credentials user_credentials_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_credentials
    ADD CONSTRAINT user_credentials_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: user_provider_links user_provider_links_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_provider_links
    ADD CONSTRAINT user_provider_links_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: user_session user_session_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.user_session
    ADD CONSTRAINT user_session_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: webauthn_credential webauthn_credential_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_credential
    ADD CONSTRAINT webauthn_credential_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- Name: webauthn_user webauthn_user_user_id_fkey; Type: FK CONSTRAINT; Schema: isf_auth; Owner: -
--

ALTER TABLE ONLY isf_auth.webauthn_user
    ADD CONSTRAINT webauthn_user_user_id_fkey FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict 3Y8SXfrfUfXwWi3GWzUUMOaRTPxQAZDinGp9r4uIkzdEf5SXZcZA9CvetEn9A6v

