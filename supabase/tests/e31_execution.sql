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
 passed text[]:=array['request_roles_denied','indexer_cannot_approve','internal_functions_denied','forced_RLS_and_private_tables'];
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
 checksum:=encode(sha256(convert_to(payload::text,'UTF8')),'hex');
 perform approve_execution(jsonb_build_object('canonical',payload::text,'manifest_sha',checksum,'scopes','["stage"]'::jsonb,'owner_confirmed',true));
 perform set_config('role','ezcare_e31_ingest',true);
 manifest:=jsonb_build_object('manifest_sha',checksum,'authority',stamp,'action','sync','observations',jsonb_build_array(jsonb_build_object(
 'doc',doc,'version','fixture-v1','finding',finding,'state','offline_synthetic_evaluation','reasons','[]'::jsonb,'accepted',true)));
 perform control(manifest);
 manifest:=jsonb_build_object('manifest_sha',checksum,'authority',stamp,'action','begin','index',checksum,'layout',layout,
 'deadline_epoch',extract(epoch from clock_timestamp()+interval '20 minutes'),'config','e31-fixture-384',
 'contract','{"child":384,"parent":800,"overlap":10}'::jsonb,'configs',jsonb_build_array(jsonb_build_object(
 'id','e31-fixture-384','dimension',384,'metric','cosine','contract','{"synthetic":true}'::jsonb)),'targets',targets);
 perform control(manifest);
 staged:=jsonb_build_object('manifest_sha',checksum,'index',checksum,'authority',stamp,'document',jsonb_build_object(
 'doc',doc,'id',ver,'version','fixture-v1','finding',finding,'source','synthetic_fixture','cleaned_sha',sha_c,'license','cc_by_4_0',
 'clinical_review','pending','title','Fictional marker','specialty','fixture','evidence','guidelines','jurisdiction','international',
 'reference',source_ref,'collections','["clinical_guidelines"]'::jsonb,'sections',jsonb_build_array(
 jsonb_build_object('id',sa,'ordinal',1,'role','body','heading','A','body',text_a,'sha',sha_a,'children','[]'::jsonb),
 jsonb_build_object('id',sb,'ordinal',2,'role','body','heading','B','body',text_b,'sha',sha_b,'children','[]'::jsonb),
 jsonb_build_object('id',sc,'ordinal',3,'role','body','heading','Marker','body',text_c,'sha',sha_c,'children',jsonb_build_array(jsonb_build_object(
 'id',ca,'parent',repeat('b',64),'pstart',0,'pend',length(text_c),'parent_tokens',16,'start',0,'end',length(text_c),'tokens',16,
 'body',text_c,'sha',sha_c,'input_sha',input_sha,'vector',va::text,'binary_sha',hash_a,
 'vector_identity',encode(sha256(convert_to(checksum||'|'||ca||'|'||input_sha||'|'||hash_a,'UTF8')),'hex')))),
 jsonb_build_object('id',sd,'ordinal',4,'role','body','heading','Distractor','body',text_d,'sha',sha_d,'children',jsonb_build_array(jsonb_build_object(
 'id',cb,'parent',repeat('c',64),'pstart',0,'pend',length(text_d),'parent_tokens',16,'start',0,'end',length(text_d),'tokens',16,
 'body',text_d,'sha',sha_d,'input_sha',input_sha,'vector',vb::text,'binary_sha',hash_b,
 'vector_identity',encode(sha256(convert_to(checksum||'|'||cb||'|'||input_sha||'|'||hash_b,'UTF8')),'hex')))))));
 begin perform stage(jsonb_set(staged,'{document,sections,2,children,0,binary_sha}',to_jsonb(repeat('0',64))));
 raise exception 'binary checksum bypass' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'binary_vector_checksum_and_identity');
 begin perform stage(jsonb_set(staged,'{document,sections,0,sha}',to_jsonb(repeat('0',64))));
 raise exception 'unauthorized section' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'exact_canonical_section_manifest');
 perform stage(staged);
 passed:=array_append(passed,'exact_manifest_staging');
 bind_a:=jsonb_build_object('child',ca,'association',ba,'evidence',ea,'revision',rev,'focus','alpha','aspect','precautions','context',jsonb_build_array(jsonb_build_object('ordinal',1,'section',sa,'sha',sha_a),jsonb_build_object('ordinal',3,'section',sc,'sha',sha_c)));
 bind_b:=jsonb_build_object('child',ca,'association',bb,'evidence',eb,'revision',rev,'focus','beta','aspect','warning_signs','context',jsonb_build_array(jsonb_build_object('ordinal',2,'section',sb,'sha',sha_b),jsonb_build_object('ordinal',3,'section',sc,'sha',sha_c)));
 bind_c:=jsonb_build_object('child',cb,'association',bc,'evidence',eb,'revision',rev,'focus','beta','aspect','precautions','context',jsonb_build_array(jsonb_build_object('ordinal',4,'section',sd,'sha',sha_d)));
 begin perform control(jsonb_build_object('manifest_sha',checksum,'index',checksum,'action','bind','bindings',jsonb_build_array(jsonb_set(bind_a,'{context}','[]'))));
 raise exception 'missing qualification' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'missing_association_qualification_denied');
 perform control(jsonb_build_object('manifest_sha',checksum,'index',checksum,'action','bind','bindings',jsonb_build_array(bind_a,bind_b,bind_c)));
 passed:=array_append(passed,'different_context_sets_for_shared_child');
 perform control(jsonb_build_object('manifest_sha',checksum,'action','activate','index',checksum,'authority',stamp));
 passed:=array_append(passed,'candidate_atomic_activation');
 perform set_config('role','ezcare_e31_read',true);
 request:=jsonb_build_object('action','state','authority',stamp,'config','e31-fixture-384','mode','offline_candidate','focus','alpha',
 'aspects','["precautions"]'::jsonb,'associations',jsonb_build_array(ba,bb,bc),'k',1,'vector',vb::text,'query','marker','lexical','weighted');
 state:=hybrid(request);request:=request||jsonb_build_object('snapshot',state->>'snapshot');
 if hybrid(request||'{"action":"exact"}')#>>'{result,0,id}'<>ca then raise exception 'topic filter applied after top-k';end if;
 passed:=array_append(passed,'topic_scope_before_dense_top_k');
 if hybrid(request||'{"action":"lexical"}')#>>'{result,0,id}'<>ca then raise exception 'topic filter applied after lexical rank';end if;
 passed:=array_append(passed,'topic_scope_before_lexical_top_k');
 state:=hybrid(request||'{"action":"state","collections":["patient_education"]}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','collections','["patient_education"]'::jsonb,'snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'collection leakage';end if;
 passed:=array_append(passed,'collection_scope_before_ranking');
 state:=hybrid(request||'{"action":"state","version":"unapproved-v2"}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','version','unapproved-v2','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'version scope leakage';end if;
 state:=hybrid(request||'{"action":"state","source":"unapproved-source"}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','source','unapproved-source','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'source scope leakage';end if;
 passed:=array_append(passed,'source_version_scope_before_ranking');
 begin perform hybrid(request-'focus');raise exception 'missing topic accepted' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'missing_topic_fails_closed');
 begin perform hybrid(request||'{"mode":"clinical"}');raise exception 'clinical allowed' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'clinical_retrieval_disabled');
 state:=hybrid(request||'{"action":"state","focus":"beta","aspects":["warning_signs"]}');
 if hybrid(request||jsonb_build_object('action','exact','focus','beta','aspects','["warning_signs"]'::jsonb,'snapshot',state->>'snapshot'))#>>'{result,0,id}'<>ca then raise exception 'shared child lost alternate qualification';end if;
 passed:=array_append(passed,'aspect_scope_and_independent_qualification_set');
 state:=hybrid(request||'{"action":"state","mode":"technical"}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','mode','technical','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'pending leaked into technical mode';end if;
 passed:=array_append(passed,'review_state_before_ranking');
 perform set_config('role','ezcare_e31_ingest',true);
 perform control(jsonb_build_object('manifest_sha',checksum,'action','hold_section','section',sa));
 perform set_config('role','ezcare_e31_read',true);
 begin perform hybrid(request||'{"action":"assert"}');raise exception 'context generation remained valid' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'qualification_change_invalidates_snapshot');
 state:=hybrid(request||'{"action":"state"}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'held A qualification leaked';end if;
 state:=hybrid(request||'{"action":"state","focus":"beta","aspects":["warning_signs"]}');
 if hybrid(request||jsonb_build_object('action','exact','focus','beta','aspects','["warning_signs"]'::jsonb,'snapshot',state->>'snapshot'))#>>'{result,0,id}'<>ca then raise exception 'unrelated held A invalidated B';end if;
 passed:=array_append(passed,'held_context_affects_only_own_association');
 snapshot:=state->>'snapshot';
 perform set_config('role','ezcare_e31_ingest',true);
 perform control(jsonb_build_object('manifest_sha',checksum,'action','review','association',bb,'revision',rev,'decision','reject'));
 perform set_config('role','ezcare_e31_read',true);
 begin perform hybrid(request||jsonb_build_object('action','assert','focus','beta','aspects','["warning_signs"]'::jsonb,'snapshot',snapshot));
 raise exception 'review generation remained valid' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'review_change_invalidates_scoped_snapshot');
 state:=hybrid(request||'{"action":"state","focus":"beta","aspects":["warning_signs"]}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','focus','beta','aspects','["warning_signs"]'::jsonb,'snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'rejected association survived ranking';end if;
 passed:=array_append(passed,'rejected_binding_cannot_borrow_other_context');
 perform set_config('role','ezcare_e31_ingest',true);
 begin perform control(jsonb_build_object('manifest_sha',checksum,'action','rollback','index',checksum,'authority',stamp));raise exception 'denied rollback' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'rollback_cannot_restore_denied_shared_child');
 begin
 perform control(jsonb_build_object('manifest_sha',checksum,'action','lifecycle','evidence',eb,'state','superseded'));
 perform set_config('role','ezcare_e31_read',true);state:=hybrid(request||'{"action":"state","focus":"beta"}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','focus','beta','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'superseded evidence leaked';end if;
 raise exception 'fixture rollback' using errcode='ZX001';exception when sqlstate 'ZX001' then null;end;
 passed:=array_append(passed,'superseded_evidence_excluded');
 perform control(jsonb_build_object('manifest_sha',checksum,'action','lifecycle','evidence',eb,'state','withdrawn'));
 perform set_config('role','ezcare_e31_read',true);state:=hybrid(request||'{"action":"state","focus":"beta"}');
 if jsonb_array_length(hybrid(request||jsonb_build_object('action','exact','focus','beta','snapshot',state->>'snapshot'))->'result')<>0 then raise exception 'withdrawal leakage';end if;
 passed:=array_append(passed,'withdrawal_excludes_all_current_bindings');
 perform set_config('role','ezcare_e31_owner',true);
 -- Register a medical-shaped fixture manifest with embeddings-only scope; staging must remain denied.
 payload:=payload||'{"dataset":"medical_candidate"}';checksum:=encode(sha256(convert_to(payload::text,'UTF8')),'hex');
 perform approve_execution(jsonb_build_object('canonical',payload::text,'manifest_sha',checksum,'scopes','["embeddings"]'::jsonb,'owner_confirmed',true));
 perform set_config('role','ezcare_e31_ingest',true);
 begin perform control(manifest||jsonb_build_object('manifest_sha',checksum,'index',checksum));raise exception 'inherited medical staging approval' using errcode='XX000';exception when raise_exception then null;end;
 passed:=array_append(passed,'embeddings_approval_does_not_grant_staging');
 begin perform control(manifest||jsonb_build_object('manifest_sha',repeat('f',64)));raise exception 'wrong executable approval' using errcode='XX000';exception when no_data_found then null;end;
 passed:=array_append(passed,'old_or_wrong_checksum_cannot_authorize_execution');
 perform set_config('role','ezcare_e31_owner',true);
 insert into pg_temp.execution_receipt values(jsonb_build_object('checks',cardinality(passed),'passed',passed,'synthetic_vectors',2,'rolled_back',true,'medical_vectors',0));
end $fixture$;
reset role;
select payload from pg_temp.execution_receipt;
rollback;
