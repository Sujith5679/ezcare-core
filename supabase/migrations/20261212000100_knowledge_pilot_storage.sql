-- B2 offline evidence. App schemas and Supabase request grants remain independent.
create role ezcare_knowledge_owner nologin nobypassrls;
create role ezcare_knowledge_ingest nologin nobypassrls;
create role ezcare_knowledge_read nologin nobypassrls;
create schema knowledge_private authorization ezcare_knowledge_owner;
revoke all on schema knowledge_private from public, anon, authenticated, service_role, authenticator;
grant usage on schema knowledge_private to ezcare_knowledge_ingest, ezcare_knowledge_read;
grant usage on schema extensions to ezcare_knowledge_owner;

set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;
alter default privileges revoke execute on functions from public;
create domain sha256_text as text check (value ~ '^[a-f0-9]{64}$');

create table approved_cohort (doc text primary key);
create table migration_receipt (singleton boolean primary key check (singleton), hashes jsonb not null);
create table sources (id text primary key);
create table collections (id text primary key, availability text not null
    check (availability in ('eligible_only', 'terminology_only', 'unavailable', 'reserved')));
insert into collections values ('clinical_guidelines','eligible_only'), ('biomedical_research','eligible_only'),
    ('medical_references','eligible_only'), ('indian_healthcare','eligible_only'),
    ('patient_education','unavailable'), ('medication_knowledge','reserved'), ('medical_terminology','terminology_only');
create table documents (
    id text primary key references approved_cohort(doc), source text not null references sources
);
create table findings (
    doc text primary key references approved_cohort,
    version text, finding sha256_text, state text not null, reasons jsonb not null,
    accepted boolean not null,
    check (not accepted or (version is not null and finding is not null
        and state in ('offline_synthetic_evaluation','restricted_sections')))
);
create table denied_documents (
    doc text primary key references approved_cohort, reason text not null,
    denied_at timestamptz not null default statement_timestamp()
);
create table authority (singleton boolean primary key default true check (singleton), stamp sha256_text not null);
create table document_versions (
    id sha256_text primary key, doc text not null references documents,
    version text not null, finding sha256_text not null, cleaned_sha sha256_text not null,
    license text not null check (license in ('cc0_1_0','cc_by_1_0','cc_by_2_0','cc_by_3_0','cc_by_4_0')),
    clinical_review text not null default 'pending' check (clinical_review = 'pending'),
    title text not null, specialty text not null, evidence text not null, jurisdiction text not null,
    provenance jsonb not null, unique (doc, version, finding), unique (id, doc)
);
create index knowledge_version_filters on document_versions (evidence, specialty, jurisdiction, version);
create table memberships (
    version_id sha256_text references document_versions, collection text references collections,
    primary key (version_id, collection)
);
create index knowledge_collection_documents on memberships (collection, version_id);
create table sections (
    id sha256_text primary key, version_id sha256_text not null references document_versions,
    ordinal integer not null check (ordinal > 0), role text not null, heading text not null,
    body text not null, sha sha256_text not null, unique (version_id, ordinal),
    check (sha = encode(sha256(convert_to(body,'UTF8')),'hex'))
);
create table layouts (
    id sha256_text primary key, child_tokens int not null check (child_tokens between 128 and 512),
    parent_tokens int not null check (parent_tokens between 512 and 1200),
    overlap int not null check (overlap between 0 and 20),
    contract jsonb not null, check (parent_tokens >= child_tokens)
);
create table parents (
    id sha256_text primary key, section_id sha256_text not null references sections,
    layout sha256_text not null references layouts,
    start_at int not null check (start_at >= 0), end_at int not null check (end_at > start_at),
    tokens int not null check (tokens > 0),
    unique (section_id, layout, start_at, end_at),
    unique (id, section_id, layout)
);
create table children (
    id sha256_text primary key, section_id sha256_text not null,
    layout sha256_text not null, parent sha256_text not null,
    start_at int not null check (start_at >= 0), end_at int not null check (end_at > start_at),
    tokens int not null check (tokens > 0), body text not null, sha sha256_text not null,
    lexemes tsvector generated always as (to_tsvector('pg_catalog.simple'::regconfig,body)) stored,
    foreign key (parent, section_id, layout) references parents (id, section_id, layout),
    unique (section_id, layout, start_at, end_at), unique (id, sha),
    check (sha = encode(sha256(convert_to(body,'UTF8')),'hex'))
);
create index knowledge_children_fts on children using gin (lexemes);
create table embedding_configs (
    id text primary key, dims smallint not null check (dims in (384,512,768,1024)),
    metric text not null check (metric in ('cosine','inner')),
    contract jsonb not null check (jsonb_typeof(contract)='object'), unique (id,dims,metric),
    check (id <> 'bge-small-en-v1.5-b2' or (dims=384 and metric='cosine'))
);
create table embeddings (
    config text not null, dims smallint not null, metric text not null,
    child sha256_text not null, text_sha sha256_text not null, input_sha sha256_text not null,
    value extensions.vector not null,
    primary key (config,child),
    foreign key (config,dims,metric) references embedding_configs (id,dims,metric),
    foreign key (child,text_sha) references children (id,sha),
    check (extensions.vector_dims(value)=dims),
    check (metric <> 'cosine' or extensions.vector_norm(value)>0)
);
create index knowledge_bge_small_hnsw on embeddings using hnsw
    ((value::extensions.vector(384)) extensions.vector_cosine_ops)
    where config='bge-small-en-v1.5-b2';
create table index_versions (
    id sha256_text primary key, layout sha256_text not null references layouts,
    config text not null references embedding_configs, authority_stamp sha256_text not null,
    state text not null default 'staging' check (state in ('staging','ready','invalidated')),
    created_at timestamptz not null default statement_timestamp(), unique (id,config)
);
create table index_documents (
    idx sha256_text references index_versions, doc text references approved_cohort,
    version_id sha256_text not null, version text not null, finding sha256_text not null,
    sections int not null check (sections > 0), children int not null check (children >= 0),
    loaded boolean not null default false, primary key (idx,doc)
);
create index knowledge_index_documents_versions on index_documents (idx, version_id) where loaded;
create table indexing_runs (
    id bigint generated always as identity primary key, idx sha256_text not null references index_versions,
    action text not null, happened_at timestamptz not null default clock_timestamp()
);
create table active_indexes (
    config text primary key, idx sha256_text not null,
    foreign key (idx,config) references index_versions (id,config)
);
create table terminology (
    code text primary key, source text not null references sources, label text not null,
    aliases text[] not null, release_sha sha256_text not null, license text not null
);
create index knowledge_term_aliases on terminology using gin (aliases);
create index knowledge_term_labels on terminology (lower(label));
create table term_relations (
    parent text references terminology, child text references terminology,
    release_sha sha256_text not null, relation text not null check (relation='classification_parent'),
    primary key (parent,child,relation), check (parent <> child)
);
create table term_associations (
    section_id sha256_text references sections, code text references terminology,
    primary key (section_id,code)
);

do $rls$
declare name text;
begin
    for name in select t.tablename from pg_tables t where t.schemaname='knowledge_private' loop
        execute format('alter table knowledge_private.%I enable row level security', name);
        execute format('alter table knowledge_private.%I force row level security', name);
        execute format('create policy knowledge_internal on knowledge_private.%I to ezcare_knowledge_owner using (true) with check (true)',name);
    end loop;
end;
$rls$;
revoke all on all tables in schema knowledge_private from public, anon, authenticated, service_role, authenticator;
reset role;
