-- E3.1 applies only inside ezcare_e3_experiment. E3 fixture and B2 remain unchanged.
set local role ezcare_e31_owner;
set local search_path=selection_private,pg_catalog,pg_temp;
create table e31_manifests(sha sha256_text primary key,canonical text not null,payload jsonb not null,
 check(sha=encode(sha256(convert_to(canonical,'UTF8')),'hex')),check(payload=canonical::jsonb));
create table e31_approvals(manifest sha256_text references e31_manifests,scope text not null
 check(scope in ('embeddings','stage','activate','retrieval_smoke')),actor text not null check(actor='local_owner'),
 created timestamptz not null default clock_timestamp(),primary key(manifest,scope));
create table e31_indexes(idx sha256_text primary key references index_versions,manifest sha256_text references e31_manifests,
 deadline timestamptz not null);
create table e31_contexts(child sha256_text,association sha256_text,section_id sha256_text references sections,
 sha sha256_text not null,allowed boolean not null default true,
 primary key(child,association,section_id),foreign key(child,association) references e3_bindings);
create table e31_binary_vectors(config text,child sha256_text,binary_sha sha256_text not null,
 identity_sha sha256_text not null,primary key(config,child),foreign key(config,child) references embeddings(config,child));
do $rls$ declare n text; begin
 foreach n in array array['e31_manifests','e31_approvals','e31_indexes','e31_contexts','e31_binary_vectors'] loop
 execute format('alter table selection_private.%I enable row level security',n);
 execute format('alter table selection_private.%I force row level security',n);
 execute format('create policy execution_owner on selection_private.%I to ezcare_e31_owner using(true) with check(true)',n);
 end loop;
end $rls$;

-- Owner-only approval registration, never callable by indexer/reader/application roles.
create function approve_execution(p jsonb) returns jsonb language plpgsql security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare value jsonb:= (p->>'canonical')::jsonb; scope text;
begin
 if p->>'owner_confirmed' is distinct from 'true' or p->>'manifest_sha' is distinct from
 encode(sha256(convert_to(p->>'canonical','UTF8')),'hex') or value->>'mode'<>'offline_candidate'
 or coalesce(jsonb_array_length(p->'scopes'),0)=0 then raise exception 'Exact explicit owner approval is required'; end if;
 if value->>'dataset' not in ('medical_candidate','synthetic_fixture') then raise exception 'Unsupported execution dataset'; end if;
 insert into e31_manifests values(p->>'manifest_sha',p->>'canonical',value) on conflict do nothing;
 if not exists(select 1 from e31_manifests where sha=p->>'manifest_sha' and canonical=p->>'canonical') then
 raise exception 'Executable manifest is immutable'; end if;
 for scope in select jsonb_array_elements_text(p->'scopes') loop
 insert into e31_approvals values(p->>'manifest_sha',scope,'local_owner',clock_timestamp()) on conflict do nothing;
 end loop;
 return jsonb_build_object('approved',p->>'manifest_sha','clinical_review','pending');
end $fn$;

create function e31_binding_scope(p jsonb,wanted text) returns setof e3_bindings language sql stable
set search_path=pg_catalog,selection_private,pg_temp as $fn$
 select b.* from e3_bindings b join children child on child.id=b.child join sections own on own.id=child.section_id
 where b.child=wanted and b.focus=p->>'focus' and (p->'aspects') ? b.aspect
 and (p->'associations') ? b.association and b.lifecycle='current' and b.decision<>'reject'
 and (p->>'mode'='offline_candidate' or (p->>'mode'='technical' and b.decision='accept'))
 and b.context_count=(select count(*) from e31_contexts c where (c.child,c.association)=(b.child,b.association))
 and exists(select 1 from e31_contexts c where (c.child,c.association)=(b.child,b.association) and c.section_id=own.id)
 and not exists(select 1 from e31_contexts c join sections s on s.id=c.section_id
 where (c.child,c.association)=(b.child,b.association) and (not c.allowed or c.sha<>s.sha or s.version_id<>own.version_id));
$fn$;
create or replace function hybrid_scope(p jsonb) returns setof visible_children language sql stable
set search_path=pg_catalog,selection_private,pg_temp as $fn$
 select v.* from e3_base_scope(p) v where exists(select 1 from e31_binding_scope(p,v.id))
 and exists(select 1 from embeddings e join e3_vector_checksums t on (t.config,t.child)=(e.config,e.child)
 join e31_binary_vectors b on (b.config,b.child)=(e.config,e.child)
 where e.child=v.id and e.config=p->>'config'
 and t.vector_sha=encode(sha256(convert_to(e.value::text,'UTF8')),'hex')
 and b.binary_sha=encode(sha256(substring(extensions.vector_send(e.value) from 5)),'hex'));
$fn$;
create or replace function hybrid(p jsonb) returns jsonb language plpgsql stable security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare base jsonb; result jsonb; generation text; rows jsonb; inventory jsonb;
begin
 if coalesce(p->>'mode','') not in ('offline_candidate','technical') or length(coalesce(p->>'focus','')) not between 1 and 120
 or coalesce(jsonb_array_length(p->'aspects'),0) not between 1 and 9
 or coalesce(jsonb_array_length(p->'associations'),0) not between 1 and 1000 then
 raise exception 'Explicit topic/aspect/association/review scope is required before ranking'; end if;
 base:=e3_base_hybrid(p||'{"action":"state"}'::jsonb);
 if exists(select 1 from e31_indexes i join e31_manifests m on m.sha=i.manifest
 where i.idx=base->>'manifest' and m.payload->>'dataset'='medical_candidate' and
 (not exists(select 1 from e31_approvals a where a.manifest=m.sha and a.scope='activate') or
 not exists(select 1 from e31_approvals a where a.manifest=m.sha and a.scope='retrieval_smoke'))) then
 raise exception 'No current approval for experimental retrieval'; end if;
 select encode(sha256(convert_to((base->>'snapshot')||
 coalesce((select string_agg(row_to_json(b)::text,'' order by child,association) from e3_bindings b),'')||
 coalesce((select string_agg(row_to_json(c)::text,'' order by child,association,section_id) from e31_contexts c),'')||
 jsonb_build_array(p->'mode',p->'focus',p->'aspects',p->'associations',p->'collections',p->'source',p->'version')::text,'UTF8')),'hex') into generation;
 if p->>'action'<>'state' and p->>'snapshot' is distinct from generation then raise exception 'Execution scope/source/review generation changed'; end if;
 result:=e3_base_hybrid(p||jsonb_build_object('snapshot',base->>'snapshot'));
 if p->>'action'='state' then
 select jsonb_agg(jsonb_build_object('id',c.id,'availability',c.availability,'documents',
 (select count(distinct v.doc) from hybrid_scope(p) v join memberships m on m.version_id=v.version_id where m.collection=c.id)) order by c.id)
 into inventory from collections c;
 result:=jsonb_set(result,'{result,collections}',inventory);
 elsif p->>'action' in ('exact','ann','lexical','context') then
 select coalesce(jsonb_agg(row||jsonb_build_object('association_ids',
 (select jsonb_agg(b.association order by b.association) from e31_binding_scope(p,row->>'id') b)) order by position),'[]')
 into rows from jsonb_array_elements(result->'result') with ordinality hits(row,position);
 result:=jsonb_set(result,'{result}',rows);
 end if;
 return result||jsonb_build_object('snapshot',generation,'review_mode',p->>'mode');
end $fn$;

create or replace function control(p jsonb) returns jsonb language plpgsql security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare executable e31_manifests%rowtype; item jsonb; ctx jsonb; declared jsonb; context_map jsonb; wanted_idx text; deadline timestamptz;
begin
 perform pg_advisory_xact_lock(20261212,201);
 select * into strict executable from e31_manifests where sha=p->>'manifest_sha';
 if executable.payload->>'dataset'='medical_candidate' and not exists(select 1 from e31_approvals
 where manifest=executable.sha and scope=case when p->>'action' in ('activate','rollback') then 'activate' else 'stage' end) then
 raise exception 'Exact execution scope has no owner approval'; end if;
 if pg_database_size(current_database())>268435456 then raise exception 'Experiment database cap exceeded'; end if;
 if p->>'action'='sync' then
 if jsonb_array_length(p->'observations')<>jsonb_array_length(executable.payload->'sources') or exists(
 select 1 from jsonb_array_elements(p->'observations') x where not exists(
 select 1 from jsonb_array_elements(executable.payload->'sources') source where source#>>'{source,document_id}'=x->>'doc'
 and source#>>'{source,source_version}'=x->>'version' and source->>'quality_hash'=x->>'finding')) then
 raise exception 'Authority outside executable cohort'; end if;
 insert into approved_cohort select source#>>'{source,document_id}' from jsonb_array_elements(executable.payload->'sources') source on conflict do nothing;
 return e3_base_control(p);
 elsif p->>'action'='begin' then
 if p->>'index'<>executable.sha or p->'targets' is distinct from executable.payload->'database_targets' then
 raise exception 'Index/targets do not match the executable manifest'; end if;
 if executable.payload->>'dataset'='medical_candidate' and
 (p->'contract' is distinct from executable.payload->'layout' or p->>'layout' is distinct from executable.payload->>'database_layout_id'
 or p->>'config' is distinct from 'bge-small-e31-'||substr(executable.sha,1,16)
 or jsonb_array_length(p->'configs')<>1 or p#>>'{configs,0,dimension}'<>'384' or p#>>'{configs,0,metric}'<>'cosine'
 or p#>'{configs,0,contract}' is distinct from jsonb_build_object('manifest_sha256',executable.sha,'model',executable.payload->'model','runtime',executable.payload->'runtime')) then
 raise exception 'Unapproved database layout or model contract'; end if;
 deadline:=to_timestamp((p->>'deadline_epoch')::double precision);
 if deadline<=clock_timestamp() or deadline>clock_timestamp()+interval '30 minutes' then raise exception 'Invalid execution deadline'; end if;
 perform e3_base_control(p);
 insert into e31_indexes values(p->>'index',executable.sha,deadline) on conflict do nothing;
 if exists(select 1 from e31_indexes where idx=p->>'index' and (manifest<>executable.sha or e31_indexes.deadline<clock_timestamp())) then
 raise exception 'Expired or changed index execution'; end if;
 return jsonb_build_object('prepared',executable.sha);
 elsif p->>'action'='bind' then
 if not exists(select 1 from e31_indexes where idx=p->>'index' and manifest=executable.sha and e31_indexes.deadline>clock_timestamp()) then
 raise exception 'No current prepared executable index'; end if;
 for item in select value from jsonb_array_elements(p->'bindings') loop
 select value into strict declared from jsonb_array_elements(executable.payload->'bindings') where
 value->>'child'=item->>'child' and value->>'association'=item->>'association';
 select jsonb_object_agg(c->>'ordinal',c->'sha') into context_map from jsonb_array_elements(item->'context') c;
 if (declared->>'evidence',declared->>'revision',declared->>'focus',declared->>'aspect',declared->'context') is distinct from
 (item->>'evidence',item->>'revision',item->>'focus',item->>'aspect',context_map)
 or jsonb_array_length(item->'context')<>jsonb_object_length_compat(declared->'context') then
 raise exception 'Association-specific qualifications/context differ from executable manifest'; end if;
 insert into e3_bindings(child,association,evidence,revision,focus,aspect,decision,lifecycle,context_count)
 values(item->>'child',item->>'association',item->>'evidence',item->>'revision',item->>'focus',item->>'aspect',declared->>'decision',declared->>'lifecycle',jsonb_array_length(item->'context')) on conflict do nothing;
 for ctx in select value from jsonb_array_elements(item->'context') loop
 if not exists(select 1 from children ch join sections own on own.id=ch.section_id join sections s on s.version_id=own.version_id
 where ch.id=item->>'child' and s.id=ctx->>'section' and s.ordinal=(ctx->>'ordinal')::int and s.sha=ctx->>'sha') then
 raise exception 'Context source/section/hash mismatch'; end if;
 insert into e31_contexts(child,association,section_id,sha) values(item->>'child',item->>'association',ctx->>'section',ctx->>'sha') on conflict do nothing;
 end loop;
 end loop;
 return '{"bound":true}'::jsonb;
 elsif p->>'action' in ('activate','rollback') then
 wanted_idx:=p->>'index';
 if not exists(select 1 from e31_indexes where e31_indexes.idx=wanted_idx and manifest=executable.sha and e31_indexes.deadline>clock_timestamp()) or exists(
 select 1 from index_documents d join sections s on s.version_id=d.version_id join index_versions i on i.id=d.idx
 join children child on child.section_id=s.id and child.layout=i.layout where d.idx=wanted_idx and not exists(
 select 1 from e3_bindings b where b.child=child.id and b.lifecycle='current' and b.decision<>'reject'
 and b.context_count=(select count(*) from e31_contexts c where (c.child,c.association)=(b.child,b.association))
 and not exists(select 1 from e31_contexts c where (c.child,c.association)=(b.child,b.association) and not c.allowed))) then
 raise exception 'Denied, incomplete or expired index cannot activate/roll back'; end if;
 return e3_base_control(p);
 elsif p->>'action'='hold_section' then
 update e31_contexts set allowed=false where section_id=p->>'section';return '{"held":true}'::jsonb;
 elsif p->>'action'='lifecycle' then
 if p->>'state' not in ('withdrawn','superseded') then raise exception 'No restoration bypass'; end if;
 update e3_bindings set lifecycle=p->>'state' where evidence=p->>'evidence';return '{"invalidated":true}'::jsonb;
 elsif p->>'action'='review' then
 if p->>'decision' not in ('accept','reject','uncertain','context-required') or
 executable.payload->>'dataset'<>'synthetic_fixture' then raise exception 'Real owner adjudication remains in the canonical reviewed workflow'; end if;
 if not exists(select 1 from e3_bindings where association=p->>'association' and revision=p->>'revision') then raise exception 'Stale review revision'; end if;
 update e3_bindings set decision=p->>'decision' where association=p->>'association' and revision=p->>'revision';return '{"clinical_review":"pending"}'::jsonb;
 elsif p->>'action' in ('deny','invalidate') then return e3_base_control(p);
 end if;
 raise exception 'Unsupported execution control';
end $fn$;

create or replace function stage(p jsonb) returns jsonb language plpgsql security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare executable e31_manifests%rowtype; item jsonb; section jsonb; declared jsonb; source jsonb; config_id text; result jsonb; binary_hash text;
begin
 perform pg_advisory_xact_lock(20261212,201);
 select m.* into strict executable from e31_indexes i join e31_manifests m on m.sha=i.manifest
 where i.idx=p->>'index' and i.deadline>clock_timestamp();
 if executable.payload->>'dataset'='medical_candidate' and not exists(select 1 from e31_approvals where manifest=executable.sha and scope='stage') then
 raise exception 'No medical staging approval'; end if;
 if p->>'manifest_sha'<>executable.sha or p#>>'{document,clinical_review}'<>'pending' then raise exception 'Staging scope mismatch'; end if;
 select value into strict source from jsonb_array_elements(executable.payload->'sources') where value#>>'{source,document_id}'=p#>>'{document,doc}';
 if p#>'{document,reference}' is distinct from source->'source' or p#>>'{document,license}' is distinct from source->>'license'
 or p#>>'{document,cleaned_sha}' is distinct from source->>'cleaned_sha256' then raise exception 'Staged source metadata differs from executable manifest'; end if;
 if executable.payload->>'dataset'='medical_candidate' and
 jsonb_build_object('title',p#>'{document,title}','evidence',p#>'{document,evidence}','jurisdiction',p#>'{document,jurisdiction}',
 'specialty',p#>'{document,specialty}','source',p#>'{document,source}','collections',p#>'{document,collections}') is distinct from
 executable.payload#>array['database_documents',p#>>'{document,doc}'] then raise exception 'Unapproved document/collection metadata'; end if;
 for section in select value from jsonb_array_elements(p#>'{document,sections}') loop
 if executable.payload#>>array['database_sections',p#>>'{document,doc}',section->>'ordinal'] is distinct from section->>'sha' then
 raise exception 'Unapproved canonical section'; end if;
 end loop;
 if exists(select 1 from jsonb_array_elements_text(p#>'{document,collections}') c where c not in ('clinical_guidelines','medical_references','biomedical_research')) then
 raise exception 'Unavailable collection cannot be populated'; end if;
 for item in select child from jsonb_array_elements(p#>'{document,sections}') s,jsonb_array_elements(s->'children') child loop
 select value into strict declared from jsonb_array_elements(executable.payload->'children') where value->>'chunk_id'=item->>'id';
 if (declared->>'document_id',declared->>'source_version',(declared->>'start')::int,(declared->>'end')::int,declared->>'text_sha256') is distinct from
 (p#>>'{document,doc}',p#>>'{document,version}',(item->>'start')::int,(item->>'end')::int,item->>'sha')
 or executable.payload#>>array['embedding_inputs',item->>'id'] is distinct from item->>'input_sha' then raise exception 'Unapproved child/input geometry'; end if;
 if ((declared->>'tokens')::int,(declared->>'parent_start')::int,(declared->>'parent_end')::int) is distinct from
 ((item->>'tokens')::int,(item->>'pstart')::int,(item->>'pend')::int) or extensions.vector_dims((item->>'vector')::extensions.vector)<>384
 or abs(extensions.vector_norm((item->>'vector')::extensions.vector)-1)>0.001 then raise exception 'Child tokens, parent or normalized-vector contract differs'; end if;
 binary_hash:=encode(sha256(substring(extensions.vector_send((item->>'vector')::extensions.vector) from 5)),'hex');
 if binary_hash is distinct from item->>'binary_sha' or item->>'vector_identity' is distinct from
 encode(sha256(convert_to(executable.sha||'|'||(item->>'id')||'|'||(item->>'input_sha')||'|'||binary_hash,'UTF8')),'hex') then
 raise exception 'Vector binary checksum/identity mismatch'; end if;
 end loop;
 result:=e3_base_stage(p);
 select config into strict config_id from index_versions where id=p->>'index';
 insert into e3_vector_checksums select config_id,e.child,encode(sha256(convert_to(e.value::text,'UTF8')),'hex')
 from embeddings e where e.config=config_id on conflict do nothing;
 insert into e31_binary_vectors select config_id,embedded->>'id',embedded->>'binary_sha',embedded->>'vector_identity'
 from jsonb_array_elements(p#>'{document,sections}') s,jsonb_array_elements(s->'children') embedded on conflict do nothing;
 if exists(select 1 from jsonb_array_elements(p#>'{document,sections}') s,jsonb_array_elements(s->'children') embedded
 join embeddings e on e.child=embedded->>'id' and e.config=config_id join e31_binary_vectors b on (b.config,b.child)=(e.config,e.child)
 where b.binary_sha is distinct from embedded->>'binary_sha' or b.identity_sha is distinct from embedded->>'vector_identity'
 or b.binary_sha<>encode(sha256(substring(extensions.vector_send(e.value) from 5)),'hex')) then raise exception 'Cached vector/checkpoint mismatch'; end if;
 if pg_database_size(current_database())>268435456 then raise exception 'Experiment database cap exceeded'; end if;
 return result;
end $fn$;

-- Utility is private, including when used inside definer functions.
create function jsonb_object_length_compat(value jsonb) returns int language sql immutable
set search_path=pg_catalog,pg_temp as $fn$ select count(*)::int from jsonb_object_keys(value) $fn$;
revoke execute on all functions in schema selection_private from public,anon,authenticated,authenticator,service_role,ezcare_e31_read,ezcare_e31_ingest;
grant execute on function hybrid(jsonb) to ezcare_e31_read;
grant execute on function control(jsonb),stage(jsonb) to ezcare_e31_ingest;
revoke all on all tables in schema selection_private from public,anon,authenticated,authenticator,service_role,ezcare_e31_read,ezcare_e31_ingest;
reset role;
