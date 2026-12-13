-- E3 overlay over exact B2 migration templates in ezcare_e3_fixture ONLY.
-- No application grants; all actual staging is restricted to synthetic fixture identities/configs.
set local role ezcare_e3_owner;
set local search_path=selection_private,pg_catalog,pg_temp;
create table e3_installation(receipt jsonb not null);
create table e3_manifests(id sha256_text primary key references index_versions,
 payload jsonb not null, sha sha256_text not null,
 check (payload->>'dataset'='synthetic_fixture'),
 check (sha=encode(sha256(convert_to(payload::text,'UTF8')),'hex')));
create table e3_bindings(child sha256_text references children, association sha256_text,
 evidence sha256_text not null, revision sha256_text not null, focus text not null,
 aspect text not null check(aspect in ('definition','causes','symptoms','diagnostic_information',
 'management','prevention','warning_signs','precautions','population')),
 decision text not null default 'pending' check(decision in ('pending','accept','reject','uncertain','context-required')),
 lifecycle text not null default 'current' check(lifecycle in ('current','withdrawn','superseded')),
 context_count int not null check(context_count>0),primary key(child,association));
create table e3_contexts(child sha256_text references children, section_id sha256_text references sections,
 sha sha256_text not null, allowed boolean not null default true,primary key(child,section_id));
create table e3_review_events(seq bigint generated always as identity primary key,
 association sha256_text not null, revision sha256_text not null, decision text not null,
 actor text not null check(actor='synthetic_fixture_owner'),created timestamptz not null default clock_timestamp());
create table e3_vector_checksums(config text not null,child sha256_text not null,
 vector_sha sha256_text not null,primary key(config,child),
 foreign key(config,child) references embeddings(config,child));
do $rls$ declare n text; begin
 foreach n in array array['e3_installation','e3_manifests','e3_bindings','e3_contexts','e3_review_events','e3_vector_checksums'] loop
 execute format('alter table selection_private.%I enable row level security',n);
 execute format('alter table selection_private.%I force row level security',n);
 execute format('create policy e3_owner on selection_private.%I to ezcare_e3_owner using(true) with check(true)',n);
 end loop;
end $rls$;
alter function hybrid_scope(jsonb) rename to e3_base_scope;
create function hybrid_scope(p jsonb) returns setof visible_children language sql stable
set search_path=pg_catalog,selection_private,pg_temp as $fn$
 select v.* from e3_base_scope(p) v where exists(
 select 1 from embeddings e join e3_vector_checksums checksum on (checksum.config,checksum.child)=(e.config,e.child)
 where e.child=v.id and e.config=p->>'config'
 and checksum.vector_sha=encode(sha256(convert_to(e.value::text,'UTF8')),'hex')) and exists(
 select 1 from e3_bindings b where b.child=v.id and b.lifecycle='current' and b.decision<>'reject'
 and (p->>'mode'='offline_candidate' or (p->>'mode'='technical' and b.decision='accept'))
 and (coalesce(jsonb_array_length(p->'aspects'),0)=0 or b.aspect in(select jsonb_array_elements_text(p->'aspects')))
 and b.context_count=(select count(*) from e3_contexts c where c.child=v.id)
 and exists(select 1 from e3_contexts c where c.child=v.id and c.section_id=v.section_id)
 and not exists(select 1 from e3_contexts c join sections s on s.id=c.section_id
   where c.child=v.id and (not c.allowed or c.sha<>s.sha or s.version_id<>v.version_id)));
$fn$;
alter function hybrid(jsonb) rename to e3_base_hybrid;
create function hybrid(p jsonb) returns jsonb language plpgsql stable security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare base jsonb; result jsonb; generation text; inventory jsonb;
begin
 if coalesce(p->>'mode','') not in ('offline_candidate','technical')
 or coalesce(jsonb_array_length(p->'aspects'),0)>9 then
 raise exception 'E3 review mode unavailable'; end if;
 base:=e3_base_hybrid(p||'{"action":"state"}'::jsonb);
 select encode(sha256(convert_to((base->>'snapshot')||
 coalesce((select string_agg(row_to_json(b)::text,'' order by child,association) from e3_bindings b),'')||
 coalesce((select string_agg(row_to_json(c)::text,'' order by child,section_id) from e3_contexts c),'')||
 (p->>'mode')||coalesce((p->'aspects')::text,'[]'),'UTF8')),'hex') into generation;
 if p->>'action'<>'state' and generation is distinct from p->>'snapshot' then
 raise exception 'E3 source/review/context generation changed'; end if;
 result:=e3_base_hybrid(p||jsonb_build_object('snapshot',base->>'snapshot'));
 if p->>'action'='state' then
 select jsonb_agg(jsonb_build_object('id',c.id,'availability',c.availability,'documents',
 (select count(distinct v.doc) from hybrid_scope(p) v join memberships m on m.version_id=v.version_id
 where m.collection=c.id)) order by c.id) into inventory from collections c;
 result:=jsonb_set(result,'{result,collections}',inventory);
 end if;
 return result||jsonb_build_object('snapshot',generation,'review_mode',p->>'mode');
end $fn$;
alter function control(jsonb) rename to e3_base_control;
create function control(p jsonb) returns jsonb language plpgsql security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare item jsonb; ctx jsonb; manifest_payload jsonb; key text; count_context int;
begin
 perform pg_advisory_xact_lock(20261212,201);
 if p->>'fixture' is distinct from 'true' then raise exception 'Real E3 indexing is not authorized'; end if;
 if p->>'action'='begin' then
 manifest_payload:=p->'manifest';
 if manifest_payload->>'dataset' is distinct from 'synthetic_fixture' or
 exists(select 1 from jsonb_array_elements(p->'targets') x where x->>'doc' not like 'synthetic:e3-%') or
 exists(select 1 from jsonb_array_elements(p->'configs') x where x#>>'{contract,synthetic}' is distinct from 'true')
 then raise exception 'Only synthetic E3 fixture manifests are executable'; end if;
 perform e3_base_control(p);
 insert into e3_manifests values(p->>'index',manifest_payload,encode(sha256(convert_to(manifest_payload::text,'UTF8')),'hex')) on conflict do nothing;
 if not exists(select 1 from e3_manifests where id=p->>'index' and e3_manifests.payload=manifest_payload) then
 raise exception 'E3 manifest is immutable'; end if;
 return jsonb_build_object('prepared',p->>'index');
 elsif p->>'action'='bind' then
 for item in select value from jsonb_array_elements(p->'bindings') loop
 count_context:=jsonb_array_length(item->'context');
 if count_context<1 or not exists(select 1 from children where id=item->>'child') then
 raise exception 'E3 binding requires a staged child and complete source context'; end if;
 insert into e3_bindings(child,association,evidence,revision,focus,aspect,context_count)
 values(item->>'child',item->>'association',item->>'evidence',item->>'revision',item->>'focus',item->>'aspect',count_context);
 for ctx in select value from jsonb_array_elements(item->'context') loop
 if not exists(select 1 from children ch join sections child_section on child_section.id=ch.section_id
 join sections required on required.version_id=child_section.version_id
 where ch.id=item->>'child' and required.id=ctx->>'section' and required.sha=ctx->>'sha') then
 raise exception 'E3 context source/hash mismatch'; end if;
 insert into e3_contexts(child,section_id,sha) values(item->>'child',ctx->>'section',ctx->>'sha') on conflict do nothing;
 end loop;
 end loop;
 return '{"bound":true}'::jsonb;
 elsif p->>'action'='review' then
 if p->>'decision' not in ('accept','reject','uncertain','context-required') or
 p->>'actor' is distinct from 'synthetic_fixture_owner' or not exists(
 select 1 from e3_bindings where association=p->>'association' and revision=p->>'revision' and lifecycle='current') then
 raise exception 'E3 review requires explicit revision-bound fixture owner decision'; end if;
 insert into e3_review_events(association,revision,decision,actor) values(p->>'association',p->>'revision',p->>'decision',p->>'actor');
 update e3_bindings set decision=p->>'decision' where association=p->>'association' and revision=p->>'revision';
 return '{"clinical_review":"pending"}'::jsonb;
 elsif p->>'action'='lifecycle' then
 if p->>'state' not in ('withdrawn','superseded') then raise exception 'No restoration bypass'; end if;
 update e3_bindings set lifecycle=p->>'state' where evidence=p->>'evidence';
 return '{"invalidated":true}'::jsonb;
 elsif p->>'action'='hold_section' then
 update e3_contexts set allowed=false where section_id=p->>'section';
 return '{"held":true}'::jsonb;
 elsif p->>'action' in ('activate','rollback') then
 if not exists(select 1 from e3_manifests where id=p->>'index') or exists(
 select 1 from index_documents d join sections s on s.version_id=d.version_id
 join children ch on ch.section_id=s.id join index_versions i on i.id=d.idx and ch.layout=i.layout
 where d.idx=p->>'index' and not exists(select 1 from e3_bindings b where b.child=ch.id
 and b.lifecycle='current' and b.decision<>'reject' and b.context_count=(select count(*) from e3_contexts c where c.child=ch.id)
 and not exists(select 1 from e3_contexts c where c.child=ch.id and not c.allowed))) then
 raise exception 'Denied or unbound E3 evidence cannot activate or roll back'; end if;
 end if;
 if p->>'action' not in ('sync','deny','activate','rollback','invalidate') then raise exception 'Unknown E3 fixture control'; end if;
 if p->>'action'='sync' and exists(select 1 from jsonb_array_elements(p->'observations') x where x->>'doc' not like 'synthetic:e3-%') then
 raise exception 'Nonfixture authority is prohibited'; end if;
 return e3_base_control(p);
end $fn$;
alter function stage(jsonb) rename to e3_base_stage;
create function stage(p jsonb) returns jsonb language plpgsql security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare item jsonb; result jsonb; config_id text;
begin
 if p->>'fixture' is distinct from 'true' or p#>>'{document,doc}' not like 'synthetic:e3-%'
 or p#>>'{document,source}' is distinct from 'synthetic_fixture'
 or exists(select 1 from jsonb_array_elements(p#>'{document,collections}') c
 where c#>>'{}' not in ('clinical_guidelines','medical_references','biomedical_research'))
 then raise exception 'Real medical E3 staging and unavailable collections are disabled'; end if;
 select config into strict config_id from index_versions where id=p->>'index';
 for item in select child from jsonb_array_elements(p#>'{document,sections}') section,
 jsonb_array_elements(section->'children') child loop
 if item->>'vector_sha' is distinct from encode(sha256(convert_to((item->>'vector')::extensions.vector::text,'UTF8')),'hex') then
 raise exception 'E3 vector checksum mismatch'; end if;
 end loop;
 result:=e3_base_stage(p);
 for item in select child from jsonb_array_elements(p#>'{document,sections}') section,
 jsonb_array_elements(section->'children') child loop
 insert into e3_vector_checksums values(config_id,item->>'id',item->>'vector_sha') on conflict do nothing;
 if not exists(select 1 from embeddings e join e3_vector_checksums c on (c.config,c.child)=(e.config,e.child)
 where e.config=config_id and e.child=item->>'id' and c.vector_sha=item->>'vector_sha'
 and c.vector_sha=encode(sha256(convert_to(e.value::text,'UTF8')),'hex')) then
 raise exception 'E3 stored vector checksum mismatch'; end if;
 end loop;
 return result;
end $fn$;
-- Only the three checked entry points remain accessible, with no table access.
revoke execute on all functions in schema selection_private from public,anon,authenticated,service_role,authenticator,ezcare_e3_read,ezcare_e3_ingest;
grant execute on function hybrid(jsonb) to ezcare_e3_read;
grant execute on function control(jsonb),stage(jsonb) to ezcare_e3_ingest;
revoke all on all tables in schema selection_private from public,anon,authenticated,service_role,authenticator,ezcare_e3_read,ezcare_e3_ingest;
set local role none;
