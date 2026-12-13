-- Rollback-only synthetic schema, policy and pgvector lifecycle verification.
begin;
set local search_path=selection_private,pg_catalog,pg_temp;
create temp table e3_fixture_receipt(payload jsonb);
grant insert on e3_fixture_receipt to ezcare_e3_owner;
do $test$
declare actor text; r record;
begin
 foreach actor in array array['anon','authenticated','authenticator','service_role'] loop
 if has_schema_privilege(actor,'selection_private','USAGE') or
 has_function_privilege(actor,'selection_private.hybrid(jsonb)','EXECUTE') or
 has_function_privilege(actor,'selection_private.control(jsonb)','EXECUTE') then
 raise exception 'request role entered E3'; end if;
 perform set_config('role',actor,true);
 begin perform selection_private.hybrid('{}'); raise exception 'request bypass' using errcode='XX000';
 exception when insufficient_privilege then null; end;
 perform set_config('role','none',true);
 end loop;
 for r in select c.oid,c.relrowsecurity,c.relforcerowsecurity from pg_class c
 join pg_namespace n on n.oid=c.relnamespace where n.nspname='selection_private' and c.relkind='r' loop
 if not r.relrowsecurity or not r.relforcerowsecurity or
 has_table_privilege('ezcare_e3_read',r.oid,'SELECT') or has_table_privilege('ezcare_e3_ingest',r.oid,'INSERT') then
 raise exception 'E3 table boundary failed'; end if;
 end loop;
 if has_function_privilege('ezcare_e3_read','selection_private.control(jsonb)','EXECUTE') or
 has_function_privilege('ezcare_e3_read','selection_private.e3_base_hybrid(jsonb)','EXECUTE') or
 has_function_privilege('ezcare_e3_ingest','selection_private.e3_base_control(jsonb)','EXECUTE') or
 has_function_privilege('ezcare_e3_ingest','selection_private.hybrid(jsonb)','EXECUTE') then
 raise exception 'E3 role separation failed'; end if;
end $test$;
set local role ezcare_e3_owner;
do $test$
declare actor text; stamp text:=repeat('a',64); ix text:=repeat('b',64); ix2 text:=repeat('c',64);
 ver text:=repeat('d',64); part text:=repeat('e',64); ancestor text:=repeat('f',64);
 child text:=repeat('1',64); par text:=repeat('2',64); lay text:=repeat('3',64);
 finding text:=repeat('4',64); assoc text:=repeat('5',64); evidence text:=repeat('6',64); revision text:=repeat('7',64);
 doc text:='synthetic:e3-one'; cfg text:='e3-synthetic-384';
 body text:='Fictional marker label. This synthetic fixture is not medical evidence.';
 parent_body text:='Only a fictional adult population; applicability is uncertain.';
 sha text; ancestor_sha text; vec extensions.vector:=array_fill(0.125::real,array[384])::extensions.vector;
 manifest jsonb; staged jsonb; binding jsonb; req jsonb; state jsonb; old_snapshot text;
 passed text[]:=array['request_role_denials','forced_RLS_and_no_table_grants','reader_indexer_internal_function_isolation'];
begin
 sha:=encode(sha256(convert_to(body,'UTF8')),'hex');
 ancestor_sha:=encode(sha256(convert_to(parent_body,'UTF8')),'hex');
 insert into approved_cohort values(doc);
 perform set_config('role','ezcare_e3_ingest',true);
 perform control(jsonb_build_object('fixture',true,'action','sync','authority',stamp,'observations',jsonb_build_array(
 jsonb_build_object('doc',doc,'version','fixture-v1','finding',finding,'state','offline_synthetic_evaluation','reasons','[]'::jsonb,'accepted',true))));
 manifest:=jsonb_build_object('fixture',true,'action','begin','authority',stamp,'index',ix,'layout',lay,'config',cfg,
 'manifest',jsonb_build_object('dataset','synthetic_fixture','cohort',jsonb_build_array(doc),'content_sha',sha),
 'contract','{"child":384,"parent":800,"overlap":10}'::jsonb,
 'configs',jsonb_build_array(jsonb_build_object('id',cfg,'dimension',384,'metric','cosine','contract','{"synthetic":true}'::jsonb)),
 'targets',jsonb_build_array(jsonb_build_object('doc',doc,'id',ver,'version','fixture-v1','finding',finding,'sections',2,'children',1)));
 begin perform control(manifest-'fixture'); raise exception 'missing owner scope accepted' using errcode='XX000';
 exception when raise_exception then null; end;
 passed:=array_append(passed,'real_index_execution_disabled');
 begin perform control(manifest||'{"manifest":{"dataset":"real_medical"}}');
 raise exception 'real dataset accepted' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'nonfixture_manifest_rejected');
 perform control(manifest);
 begin perform control(jsonb_set(manifest,'{manifest,content_sha}',to_jsonb(repeat('0',64))));
 raise exception 'manifest changed' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'immutable_manifest');
 begin perform control(jsonb_build_object('fixture',true,'action','activate','index',ix,'authority',stamp));
 raise exception 'incomplete activation' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'incomplete_activation_denied');
 staged:=jsonb_build_object('fixture',true,'index',ix,'authority',stamp,'document',jsonb_build_object(
 'doc',doc,'id',ver,'version','fixture-v1','finding',finding,'source','synthetic_fixture','cleaned_sha',sha,
 'license','cc_by_4_0','clinical_review','pending','title','Fictional marker','specialty','fixture',
 'evidence','guidelines','jurisdiction','international','reference','{}'::jsonb,'collections','["clinical_guidelines"]'::jsonb,
 'sections',jsonb_build_array(jsonb_build_object('id',ancestor,'ordinal',1,'role','body','heading','Scope','body',parent_body,'sha',ancestor_sha,'children','[]'::jsonb),
 jsonb_build_object('id',part,'ordinal',2,'role','body','heading','Marker','body',body,'sha',sha,
 'children',jsonb_build_array(jsonb_build_object('id',child,'parent',par,'pstart',0,'pend',length(body),'parent_tokens',16,
 'start',0,'end',length(body),'tokens',16,'body',body,'sha',sha,'input_sha',sha,'vector',vec::text,
 'vector_sha',encode(sha256(convert_to(vec::text,'UTF8')),'hex')))))));
 begin perform stage(jsonb_set(staged,'{document,collections}','["patient_education"]'));
 raise exception 'patient education contamination' using errcode='XX000'; exception when raise_exception then null; end;
 begin perform stage(jsonb_set(staged,'{document,collections}','["indian_healthcare"]'));
 raise exception 'India contamination' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'unavailable_collection_staging_denied');
 begin perform stage(jsonb_set(staged,'{document,sections,1,children,0,vector}','"[1,2,3]"'));
 raise exception 'vector dimensions bypassed' using errcode='XX000'; exception when check_violation or raise_exception then null; end;
 passed:=array_append(passed,'vector_dimension_integrity');
 begin perform stage(jsonb_set(staged,'{document,sections,1,children,0,vector_sha}',to_jsonb(repeat('0',64))));
 raise exception 'vector hash bypassed' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'vector_checksum_integrity');
 begin perform stage(jsonb_set(staged,'{document,sections,1,children,0,sha}',to_jsonb(repeat('0',64))));
 raise exception 'child hash bypassed' using errcode='XX000'; exception when raise_exception or check_violation then null; end;
 passed:=array_append(passed,'source_slice_checksum_integrity');
 perform stage(staged);
 begin perform control(jsonb_build_object('fixture',true,'action','activate','index',ix,'authority',stamp));
 raise exception 'unbound activation' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'unbound_context_activation_denied');
 binding:=jsonb_build_object('child',child,'association',assoc,'evidence',evidence,'revision',revision,'focus','fictional-marker','aspect','precautions',
 'context',jsonb_build_array(jsonb_build_object('section',ancestor,'sha',ancestor_sha),jsonb_build_object('section',part,'sha',sha)));
 begin perform control(jsonb_build_object('fixture',true,'action','bind','bindings',jsonb_build_array(
 jsonb_set(binding,'{context,0,sha}',to_jsonb(repeat('0',64))))));
 raise exception 'context hash bypass' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'ancestor_context_hash_integrity');
 perform control(jsonb_build_object('fixture',true,'action','bind','bindings',jsonb_build_array(binding)));
 perform control(jsonb_build_object('fixture',true,'action','activate','index',ix,'authority',stamp));
 passed:=array_append(passed,'complete_atomic_activation');
 perform set_config('role','ezcare_e3_read',true);
 req:=jsonb_build_object('action','state','mode','offline_candidate','authority',stamp,'config',cfg,'k',10,'vector',vec::text,'aspects','["precautions"]'::jsonb);
 state:=hybrid(req);old_snapshot:=state->>'snapshot';req:=req||jsonb_build_object('snapshot',old_snapshot);
 if jsonb_array_length(hybrid(req||'{"action":"exact"}')->'result')<>1 then raise exception 'synthetic dense failed'; end if;
 passed:=array_append(passed,'synthetic_pgvector_dense_retrieval');
 if jsonb_array_length(hybrid(req||'{"action":"lexical","query":"fictional marker","lexical":"weighted"}')->'result')<>1 then raise exception 'synthetic lexical failed'; end if;
 passed:=array_append(passed,'synthetic_lexical_retrieval');
 if hybrid(req||jsonb_build_object('action','context','ids',jsonb_build_array(child)))#>>'{result,0,body}'<>body then raise exception 'context mismatch'; end if;
 passed:=array_append(passed,'source_context_reconstruction');
 if jsonb_array_length(hybrid(req||'{"action":"exact","collections":["patient_education"]}')->'result')<>0 then raise exception 'collection leak'; end if;
 passed:=array_append(passed,'collection_filter_isolation');
 state:=hybrid(req||'{"action":"state","mode":"technical"}');
 if jsonb_array_length(hybrid(req||jsonb_build_object('action','exact','mode','technical','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'pending in technical mode'; end if;
 passed:=array_append(passed,'pending_not_technically_reviewed');
 begin perform hybrid(req||'{"mode":"clinical"}'); raise exception 'clinical mode enabled' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'clinical_mode_disabled');
 perform set_config('role','ezcare_e3_ingest',true);
 begin perform control(jsonb_build_object('fixture',true,'action','review','association',assoc,'revision',repeat('0',64),'decision','accept','actor','synthetic_fixture_owner'));
 raise exception 'stale review' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'revision_bound_review');
 perform control(jsonb_build_object('fixture',true,'action','review','association',assoc,'revision',revision,'decision','accept','actor','synthetic_fixture_owner'));
 perform set_config('role','ezcare_e3_read',true);
 begin perform hybrid(req||'{"action":"assert"}'); raise exception 'stale snapshot accepted' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'review_generation_invalidation');
 state:=hybrid(req||'{"action":"state","mode":"technical"}');
 if jsonb_array_length(hybrid(req||jsonb_build_object('action','exact','mode','technical','snapshot',state->>'snapshot'))->'result')<>1 then raise exception 'technical accept lost'; end if;
 passed:=array_append(passed,'technical_accept_without_clinical_promotion');
 perform set_config('role','ezcare_e3_ingest',true);
 perform control(manifest||jsonb_build_object('index',ix2));
 perform stage(staged||jsonb_build_object('index',ix2));
 perform control(jsonb_build_object('fixture',true,'action','activate','index',ix2,'authority',stamp));
 perform control(jsonb_build_object('fixture',true,'action','rollback','index',ix,'authority',stamp));
 passed:=array_append(passed,'atomic_switch_and_permitted_rollback');
 -- Every destructive fixture branch rolls back locally before the next independent branch.
 begin
 perform control(jsonb_build_object('fixture',true,'action','hold_section','section',ancestor));
 perform set_config('role','ezcare_e3_read',true);state:=hybrid(req||'{"action":"state"}');
 if jsonb_array_length(hybrid(req||jsonb_build_object('action','exact','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'held ancestor leaked'; end if;
 raise exception 'fixture branch rollback' using errcode='ZX001'; exception when sqlstate 'ZX001' then null; end;
 passed:=array_append(passed,'held_ancestor_excludes_child');
 begin
 perform control(jsonb_build_object('fixture',true,'action','review','association',assoc,'revision',revision,'decision','reject','actor','synthetic_fixture_owner'));
 perform set_config('role','ezcare_e3_read',true);state:=hybrid(req||'{"action":"state"}');
 if jsonb_array_length(hybrid(req||jsonb_build_object('action','exact','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'rejected evidence leaked'; end if;
 perform set_config('role','ezcare_e3_ingest',true);
 begin perform control(jsonb_build_object('fixture',true,'action','rollback','index',ix2,'authority',stamp)); raise exception 'rejected rollback' using errcode='XX000'; exception when raise_exception then null; end;
 raise exception 'fixture branch rollback' using errcode='ZX001'; exception when sqlstate 'ZX001' then null; end;
 passed:=array_append(passed,'rejection_excludes_retrieval_and_rollback');
 foreach actor in array array['withdrawn','superseded'] loop
 begin
 perform control(jsonb_build_object('fixture',true,'action','lifecycle','evidence',evidence,'state',actor));
 perform set_config('role','ezcare_e3_read',true);state:=hybrid(req||'{"action":"state"}');
 if jsonb_array_length(hybrid(req||jsonb_build_object('action','exact','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'lifecycle leakage'; end if;
 perform set_config('role','ezcare_e3_ingest',true);
 begin perform control(jsonb_build_object('fixture',true,'action','rollback','index',ix2,'authority',stamp)); raise exception 'lifecycle rollback' using errcode='XX000'; exception when raise_exception then null; end;
 raise exception 'fixture branch rollback' using errcode='ZX001'; exception when sqlstate 'ZX001' then null; end;
 passed:=array_append(passed,actor||'_cannot_resurrect');
 end loop;
 perform set_config('role','ezcare_e3_ingest',true);
 begin
 perform control(jsonb_build_object('fixture',true,'action','deny','doc',doc,'reason','synthetic permission revoked'));
 perform set_config('role','ezcare_e3_read',true);state:=hybrid(req||'{"action":"state"}');
 if jsonb_array_length(hybrid(req||jsonb_build_object('action','exact','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'permission leakage'; end if;
 raise exception 'fixture branch rollback' using errcode='ZX001'; exception when sqlstate 'ZX001' then null; end;
 passed:=array_append(passed,'permission_revocation');
 begin perform control(jsonb_build_object('fixture',true,'action','activate','index',ix,'authority',repeat('0',64)));
 raise exception 'stale authority activation' using errcode='XX000'; exception when raise_exception then null; end;
 passed:=array_append(passed,'stale_source_authority_denied');
 perform set_config('role','ezcare_e3_owner',true);
 insert into pg_temp.e3_fixture_receipt values(jsonb_build_object('passed',passed,'checks',cardinality(passed),'fixture_vectors',1,'clinical_approvals',0,'rolled_back',true));
end $test$;
set local role none;
select payload from pg_temp.e3_fixture_receipt;
rollback;
