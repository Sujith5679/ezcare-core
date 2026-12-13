-- Versioned E3.1 resource budget amendment. Base overlays remain immutable.
-- Only the cumulative deadline changes. This script grants no execution approval.
set local role ezcare_e31_owner;
set local search_path=selection_private,pg_catalog,pg_temp;
create or replace function e31_budget_minutes(value jsonb) returns integer language plpgsql immutable
set search_path=pg_catalog,selection_private,pg_temp as $budget$
begin
 if value->>'dataset'='synthetic_fixture' and not (value ? 'resource_budget_amendment') and not (value ? 'contract') then return 30; end if;
 if value->>'contract' is distinct from 'ezcare.selective-execution.e31.2'
 or value->'limits' is distinct from '{"batch_size":16,"cpu_threads":4,"maximum_children":595,"maximum_database_bytes":268435456,"maximum_documents":124,"maximum_embedding_tokens":138230,"maximum_model_download_bytes":0,"maximum_new_vector_bytes":918680,"maximum_process_memory_bytes":2147483648,"maximum_working_storage_bytes":536870912,"wall_time_minutes":90}'::jsonb
 or value->'resource_budget_amendment' is distinct from '{"changes":{"wall_time_minutes":{"from":30,"to":90}},"contract":"ezcare.resource-budget-amendment.e31.1","deadline_policy":"one cumulative deadline; no reset, extension or inherited approval","historical_preparation_sha256":"7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327","previous_executable_sha256":"93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e"}'::jsonb then
 raise exception 'Only the versioned 30-to-90-minute resource amendment is permitted'; end if;
 return 90;
end $budget$;
revoke all on function e31_budget_minutes(jsonb) from public,anon,authenticated,authenticator,service_role,ezcare_e31_ingest,ezcare_e31_read;

create or replace function control(p jsonb) returns jsonb language plpgsql security definer
set search_path=pg_catalog,selection_private,pg_temp as $fn$
declare executable e31_manifests%rowtype; item jsonb; ctx jsonb; declared jsonb; context_map jsonb; wanted_idx text; requested_deadline timestamptz; budget_minutes integer;
begin
 perform pg_advisory_xact_lock(20261212,201);
 select * into strict executable from e31_manifests where sha=p->>'manifest_sha';
 budget_minutes:=e31_budget_minutes(executable.payload);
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
 requested_deadline:=to_timestamp((p->>'deadline_epoch')::double precision);
 if requested_deadline<=clock_timestamp() or requested_deadline>clock_timestamp()+make_interval(mins=>budget_minutes) then raise exception 'Invalid execution deadline'; end if;
 perform e3_base_control(p);
 insert into e31_indexes values(p->>'index',executable.sha,requested_deadline) on conflict do nothing;
 if exists(select 1 from e31_indexes where idx=p->>'index' and (manifest<>executable.sha or e31_indexes.deadline is distinct from requested_deadline or e31_indexes.deadline<=clock_timestamp())) then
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
