begin;
set local search_path=selection_private,pg_catalog,pg_temp;
create temp table execution_receipt(payload jsonb);
grant insert on execution_receipt to ezcare_e31_owner;
do $roles$ declare actor text; r record; begin
 foreach actor in array array['anon','authenticated','authenticator','service_role'] loop
 if has_schema_privilege(actor,'selection_private','USAGE') or has_function_privilege(actor,'selection_private.hybrid(jsonb)','EXECUTE') then raise exception 'application role entered experiment'; end if;
 end loop;
 if has_function_privilege('ezcare_e31_ingest','selection_private.approve_execution(jsonb)','EXECUTE') or
 has_function_privilege('ezcare_e31_read','selection_private.e3_base_hybrid(jsonb)','EXECUTE') or
 has_function_privilege('ezcare_e31_read','selection_private.stage(jsonb)','EXECUTE') then raise exception 'role separation failed'; end if;
 for r in select c.oid,c.relrowsecurity,c.relforcerowsecurity from pg_class c join pg_namespace n on n.oid=c.relnamespace
 where n.nspname='selection_private' and c.relkind='r' loop
 if not r.relrowsecurity or not r.relforcerowsecurity or has_table_privilege('ezcare_e31_read',r.oid,'SELECT')
 or has_table_privilege('ezcare_e31_ingest',r.oid,'INSERT') then raise exception 'table privilege/RLS bypass';end if;
 end loop;
end $roles$;
set local role ezcare_e31_owner;
do $fixture$
declare
 doc text:='synthetic:e31-one'; stamp text:=repeat('a',64); ver text:=repeat('b',64); finding text:=repeat('c',64); layout text:=repeat('d',64);
 ca text:=repeat('1',64); cb text:=repeat('2',64); ba text:=repeat('3',64); bb text:=repeat('4',64); bc text:=repeat('5',64);
 sa text:=repeat('6',64); sb text:=repeat('7',64); sc text:=repeat('8',64); sd text:=repeat('9',64);
 ea text:=repeat('e',64); eb text:=repeat('f',64); rev text:=repeat('0',64); input_sha text:=repeat('a',64);
 text_a text:='Synthetic adult qualification A.'; text_b text:='Synthetic child qualification B.';
 text_c text:='Fictional marker for synthetic scope verification.';
 text_d text:='Marker marker marker marker marker marker marker marker marker marker distraction.';
 sha_a text; sha_b text; sha_c text; sha_d text; hash_a text; hash_b text; checksum text;
 va extensions.vector:=array_prepend(1::real,array_fill(0::real,array[383]))::extensions.vector;
 vb extensions.vector:=array_prepend(0::real,array_prepend(1::real,array_fill(0::real,array[382])))::extensions.vector;
 source_ref jsonb; payload jsonb; children jsonb; bindings jsonb; targets jsonb; manifest jsonb; staged jsonb;
 bind_a jsonb; bind_b jsonb; bind_c jsonb; request jsonb; state jsonb; snapshot text; counts int;
 budget_key text; saved_deadline timestamptz; passed text[]:=array['request_roles_denied','indexer_cannot_approve','internal_functions_denied','forced_RLS_and_private_tables'];
begin
 sha_a:=encode(sha256(convert_to(text_a,'UTF8')),'hex');sha_b:=encode(sha256(convert_to(text_b,'UTF8')),'hex');
 sha_c:=encode(sha256(convert_to(text_c,'UTF8')),'hex');sha_d:=encode(sha256(convert_to(text_d,'UTF8')),'hex');
 hash_a:=encode(sha256(substring(extensions.vector_send(va) from 5)),'hex');hash_b:=encode(sha256(substring(extensions.vector_send(vb) from 5)),'hex');
 source_ref:=jsonb_build_object('document_id',doc,'source_version','fixture-v1','source','synthetic_fixture');
 targets:=jsonb_build_array(jsonb_build_object('doc',doc,'id',ver,'version','fixture-v1','finding',finding,'sections',4,'children',2));
 children:=jsonb_build_array(
 jsonb_build_object('chunk_id',ca,'document_id',doc,'source_version','fixture-v1','section',3,'start',0,'end',length(text_c),'tokens',16,'parent_start',0,'parent_end',length(text_c),'text_sha256',sha_c),
 jsonb_build_object('chunk_id',cb,'document_id',doc,'source_version','fixture-v1','section',4,'start',0,'end',length(text_d),'tokens',16,'parent_start',0,'parent_end',length(text_d),'text_sha256',sha_d));
 bindings:=jsonb_build_array(
 jsonb_build_object('child',ca,'association',ba,'evidence',ea,'revision',rev,'focus','alpha','aspect','precautions','decision','pending','lifecycle','current','context',jsonb_build_object('1',sha_a,'3',sha_c)),
 jsonb_build_object('child',ca,'association',bb,'evidence',eb,'revision',rev,'focus','beta','aspect','warning_signs','decision','pending','lifecycle','current','context',jsonb_build_object('2',sha_b,'3',sha_c)),
 jsonb_build_object('child',cb,'association',bc,'evidence',eb,'revision',rev,'focus','beta','aspect','precautions','decision','pending','lifecycle','current','context',jsonb_build_object('4',sha_d)));
 payload:=jsonb_build_object('dataset','synthetic_fixture','mode','offline_candidate','children',children,'bindings',bindings,'database_targets',targets,
 'sources',jsonb_build_array(jsonb_build_object('source',source_ref,'quality_hash',finding,'license','cc_by_4_0','cleaned_sha256',sha_c)),
 'database_sections',jsonb_build_object(doc,jsonb_build_object('1',sha_a,'2',sha_b,'3',sha_c,'4',sha_d)),
 'embedding_inputs',jsonb_build_object(ca,input_sha,cb,input_sha));
 payload:=payload||jsonb_build_object('contract','ezcare.selective-execution.e31.2','limits','{"batch_size":16,"cpu_threads":4,"maximum_children":595,"maximum_database_bytes":268435456,"maximum_documents":124,"maximum_embedding_tokens":138230,"maximum_model_download_bytes":0,"maximum_new_vector_bytes":918680,"maximum_process_memory_bytes":2147483648,"maximum_working_storage_bytes":536870912,"wall_time_minutes":90}'::jsonb,'resource_budget_amendment','{"changes":{"wall_time_minutes":{"from":30,"to":90}},"contract":"ezcare.resource-budget-amendment.e31.1","deadline_policy":"one cumulative deadline; no reset, extension or inherited approval","historical_preparation_sha256":"7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327","previous_executable_sha256":"93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e"}'::jsonb);
 checksum:=encode(sha256(convert_to(payload::text,'UTF8')),'hex');
 perform approve_execution(jsonb_build_object('canonical',payload::text,'manifest_sha',checksum,'scopes','["stage"]'::jsonb,'owner_confirmed',true));
 perform set_config('role','ezcare_e31_ingest',true);
 manifest:=jsonb_build_object('manifest_sha',checksum,'authority',stamp,'action','sync','observations',jsonb_build_array(jsonb_build_object(
 'doc',doc,'version','fixture-v1','finding',finding,'state','offline_synthetic_evaluation','reasons','[]'::jsonb,'accepted',true)));
 perform control(manifest);
 manifest:=jsonb_build_object('manifest_sha',checksum,'authority',stamp,'action','begin','index',checksum,'layout',layout,
 'deadline_epoch',extract(epoch from clock_timestamp()+interval '80 minutes'),'config','e31-fixture-384',
 'contract','{"child":384,"parent":800,"overlap":10}'::jsonb,'configs',jsonb_build_array(jsonb_build_object(
 'id','e31-fixture-384','dimension',384,'metric','cosine','contract','{"synthetic":true}'::jsonb)),'targets',targets);
 perform control(manifest);

 passed:=array_append(passed,'versioned_90_minute_budget_accepts_80_minute_start');
 perform set_config('role','ezcare_e31_owner',true);
 select deadline into saved_deadline from e31_indexes where idx=checksum;
 for budget_key in select jsonb_object_keys(payload->'limits') loop
 begin
 perform e31_budget_minutes(jsonb_set(payload,array['limits',budget_key],to_jsonb((payload#>>array['limits',budget_key])::bigint+1)));
 raise exception 'Changed non-approved resource limit accepted' using errcode='XX000';
 exception when raise_exception then null;end;
 passed:=array_append(passed,'reject_changed_'||budget_key);
 end loop;
 begin perform e31_budget_minutes(payload-'resource_budget_amendment');raise exception 'Missing amendment accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'missing_amendment_denied');
 begin perform e31_budget_minutes(jsonb_set(payload,'{resource_budget_amendment,previous_executable_sha256}',to_jsonb(repeat('0',64))));raise exception 'Wrong prior accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'wrong_previous_manifest_denied');
 begin perform control(jsonb_set(manifest,'{deadline_epoch}',to_jsonb(extract(epoch from clock_timestamp()+interval '91 minutes'))));raise exception 'Over-90 accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'over_90_minute_deadline_denied');
 begin perform control(jsonb_set(manifest,'{deadline_epoch}',to_jsonb(extract(epoch from saved_deadline+interval '1 second'))));raise exception 'Reset accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'stored_deadline_reset_denied');
 begin perform control(jsonb_set(manifest,'{deadline_epoch}',to_jsonb(extract(epoch from clock_timestamp()-interval '1 second'))));raise exception 'Expired start accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'expired_begin_denied');
 perform set_config('role','ezcare_e31_owner',true);
 update e31_indexes set deadline=clock_timestamp()-interval '1 second' where idx=checksum;
 begin perform stage(jsonb_build_object('manifest_sha',checksum,'index',checksum));raise exception 'Expired staging accepted' using errcode='XX000';exception when no_data_found then null;end;
 passed:=array_append(passed,'expired_staging_denied');
 begin perform control(jsonb_build_object('action','activate','manifest_sha',checksum,'index',checksum));raise exception 'Expired activation accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'expired_activation_denied');
 begin perform control(jsonb_build_object('action','rollback','manifest_sha',checksum,'index',checksum));raise exception 'Expired rollback accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'expired_rollback_denied');
 insert into pg_temp.execution_receipt values(jsonb_build_object('checks',cardinality(passed),'passed',passed,'rolled_back',true,'medical_vectors',0,'fixture_vectors',0));
end $fixture$;
reset role;
select payload from pg_temp.execution_receipt;
rollback;
