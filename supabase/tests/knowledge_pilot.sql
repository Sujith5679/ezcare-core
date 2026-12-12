begin;
set local search_path = pg_catalog, knowledge_private, pg_temp;

do $grants$
declare role_name text; r record;
begin
    foreach role_name in array array['anon','authenticated','authenticator','service_role'] loop
        if has_schema_privilege(role_name,'knowledge_private','USAGE')
            or has_function_privilege(role_name,'knowledge_private.read(jsonb)','EXECUTE')
            or has_function_privilege(role_name,'knowledge_private.hybrid(jsonb)','EXECUTE')
            or has_function_privilege(role_name,'knowledge_private.stage(jsonb)','EXECUTE')
            or has_function_privilege(role_name,'knowledge_private.control(jsonb)','EXECUTE') then
            raise exception 'request role can enter pilot schema';
        end if;
        perform set_config('role',role_name,true);
        begin
            perform knowledge_private.read('{"action":"models"}'::jsonb);
            raise exception 'request role accessed pilot function';
        exception when insufficient_privilege then null;
        end;
        begin
            perform knowledge_private.hybrid('{"action":"state"}'::jsonb);
            raise exception 'request role accessed hybrid function';
        exception when insufficient_privilege then null;
        end;
        begin
            perform 1 from knowledge_private.children limit 1;
            raise exception 'request role accessed a pilot table';
        exception when insufficient_privilege then null;
        end;
        perform set_config('role','none',true);
    end loop;
    for r in select c.oid,c.relrowsecurity,c.relforcerowsecurity
        from pg_class c join pg_namespace n on n.oid=c.relnamespace
        where n.nspname='knowledge_private' and c.relkind='r'
    loop
        if not r.relrowsecurity or not r.relforcerowsecurity
            or has_table_privilege('ezcare_knowledge_read',r.oid,'SELECT')
            or has_table_privilege('ezcare_knowledge_ingest',r.oid,'INSERT') then
            raise exception 'table bypasses the local function boundary';
        end if;
    end loop;
    if has_function_privilege('ezcare_knowledge_read','knowledge_private.control(jsonb)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_read','knowledge_private.hybrid_dense(jsonb,integer)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_read','knowledge_private.hybrid_lexical(jsonb,integer)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_read','knowledge_private.hybrid_terms(jsonb)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_read','knowledge_private.read_internal(jsonb)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_read','knowledge_private.read_with_terms(jsonb)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_read','knowledge_private.approximate(jsonb)','EXECUTE')
        or has_function_privilege('ezcare_knowledge_ingest','knowledge_private.control_internal(jsonb)','EXECUTE') then
        raise exception 'internal or operator functions are exposed';
    end if;
end
$grants$;

do $fixtures$
<<fixtures>>
declare
    stamp text := repeat('f',64);
    ix text := repeat('1',64);
    next_ix text := repeat('2',64);
    changed_ix text := repeat('9',64);
    next_stamp text := repeat('0',64);
    ver text := repeat('3',64);
    section_key text := repeat('4',64);
    child_key text := repeat('5',64);
    parent_key text := repeat('6',64);
    layout_key text := repeat('7',64);
    finding_key text := repeat('8',64);
    doc text := 'synthetic:b2-fixture';
    model text := 'fixture-inner-768';
    body text := 'Fictional renal marker for an offline fixture.';
    sha text := encode(sha256(convert_to(body,'UTF8')),'hex');
    v extensions.vector := array_fill(0.125::real,array[768])::extensions.vector;
    manifest jsonb;
    staged jsonb;
    req jsonb;
    section_next jsonb;
    child_next jsonb;
    doc_next jsonb;
    hybrid_request jsonb;
    hybrid_state jsonb;
begin
    insert into approved_cohort values(doc);
    insert into findings values(doc,'synthetic-v1',finding_key,'offline_synthetic_evaluation','[]',true);
    insert into authority(singleton,stamp) values(true,fixtures.stamp)
        on conflict (singleton) do update set stamp=excluded.stamp;
    insert into embedding_configs(id,dims,metric,contract)
        values('fixture-cosine-384',384,'cosine','{}'::jsonb);
    manifest := jsonb_build_object('action','begin','authority',stamp,'index',ix,'layout',layout_key,
        'config',model,'contract','{"child":384,"parent":800,"overlap":10}'::jsonb,
        'configs',jsonb_build_array(jsonb_build_object('id',model,'dimension',768,'metric','inner','contract','{}'::jsonb)),
        'targets',jsonb_build_array(jsonb_build_object('doc',doc,'id',ver,'version','synthetic-v1',
                'finding',finding_key,'sections',1,'children',1)));
    staged := jsonb_build_object('authority',stamp,'index',ix,'document',
        jsonb_build_object('doc',doc,'id',ver,'version','synthetic-v1','finding',finding_key,
            'source','synthetic_fixture','cleaned_sha',sha,'license','cc_by_4_0',
            'clinical_review','pending','title','Fictional renal marker','specialty','synthetic',
            'evidence','guidelines','jurisdiction','IN','reference','{}'::jsonb,
            'collections','["clinical_guidelines","indian_healthcare"]'::jsonb,
            'sections',jsonb_build_array(jsonb_build_object('id',section_key,'ordinal',1,'role','body',
                'heading','Fixture','body',body,'sha',sha,
                'children',jsonb_build_array(jsonb_build_object('id',child_key,'parent',parent_key,
                    'pstart',0,'pend',length(body),'parent_tokens',11,'start',0,'end',length(body),
                    'tokens',11,'body',body,'sha',sha,'input_sha',sha,'vector',v::text))))));
    req := jsonb_build_object('action','exact','authority',stamp,'config',model,'vector',v::text,'k',10);
    perform set_config('role','ezcare_knowledge_ingest',true);
    perform knowledge_private.control(manifest);
    begin
        perform knowledge_private.control(jsonb_build_object('action','activate','index',ix,'authority',stamp));
        raise exception 'incomplete synthetic manifest was published' using errcode='XX000';
    exception when raise_exception then null; end;
    begin
        perform knowledge_private.stage(jsonb_set(staged,'{document,sections,0,children,0,pend}','99999'));
        raise exception 'overlong parent accepted' using errcode='XX000';
    exception when raise_exception then null; end;
    begin
        perform knowledge_private.stage(jsonb_set(staged,'{document,sections,0,children,0,vector}','"[1,2,3]"'));
        raise exception 'wrong model dimension accepted' using errcode='XX000';
    exception when check_violation then null; end;
    perform knowledge_private.stage(staged);
    if not knowledge_private.stage(staged) ? 'reused_document' then
        raise exception 'replayed write failed idempotence';
    end if;
    perform knowledge_private.control(jsonb_build_object('action','activate','index',ix,'authority',stamp));
    perform set_config('role','ezcare_knowledge_read',true);
    if jsonb_array_length(knowledge_private.read(req)) <> 1
        or knowledge_private.read(req)->0->>'id' <> child_key
        or (knowledge_private.read(req)->0->>'distance')::float8 <> -12.0
        or jsonb_array_length(knowledge_private.read(req || '{"collection":"indian_healthcare","specialty":"synthetic","jurisdiction":"IN","version":"synthetic-v1"}')) <> 1
        or jsonb_array_length(knowledge_private.read(req || '{"collection":"patient_education"}')) <> 0
        or jsonb_array_length(knowledge_private.read(req || '{"action":"lexical","query":"fictional renal"}')) <> 1
        or knowledge_private.read(req || jsonb_build_object('action','inspect','chunk',child_key))->0->>'parent_text' <> body then
        raise exception 'fixture retrieval or metadata failed';
    end if;
    begin
        perform knowledge_private.read(req || jsonb_build_object('authority',repeat('0',64)));
        raise exception 'stale reader authority served' using errcode='XX000';
    exception when raise_exception then null; end;
    begin
        perform knowledge_private.read(req || '{"config":"fixture-cosine-384"}');
        raise exception 'query vector entered the wrong embedding space' using errcode='XX000';
    exception when raise_exception then null; end;
    perform set_config('role','ezcare_knowledge_ingest',true);
    perform knowledge_private.control(manifest || jsonb_build_object('index',next_ix));
    perform knowledge_private.stage(staged || jsonb_build_object('index',next_ix));
    perform knowledge_private.control(jsonb_build_object('action','activate','index',next_ix,'authority',stamp));
    perform knowledge_private.control(jsonb_build_object('action','rollback','index',ix,'authority',stamp));

    perform set_config('role','none',true);
    update authority set stamp=next_stamp;
    update findings f set version='synthetic-v2', finding=repeat('b',64) where f.doc=fixtures.doc;
    insert into sources values('source_identifiers') on conflict do nothing;
    insert into terminology values('D999999','source_identifiers','D999999',array[]::text[],
                                   next_stamp,'cc_by_4_0') on conflict do nothing;
    body := 'Fictional updated marker. MeSH: D999999.';
    sha := encode(sha256(convert_to(body,'UTF8')),'hex');
    child_next := (staged#>'{document,sections,0,children,0}') ||
        jsonb_build_object('id',repeat('a',64),'parent',repeat('c',64),
            'end',length(body),'pend',length(body),'body',body,'sha',sha,'input_sha',sha);
    section_next := (staged#>'{document,sections,0}') ||
        jsonb_build_object('id',repeat('d',64),'body',body,'sha',sha,
            'children',jsonb_build_array(child_next),'codes','["D999999"]'::jsonb);
    doc_next := (staged->'document') ||
        jsonb_build_object('id',repeat('e',64),'version','synthetic-v2','finding',repeat('b',64),
            'cleaned_sha',sha,'sections',jsonb_build_array(section_next));
    perform set_config('role','ezcare_knowledge_ingest',true);
    begin
        perform knowledge_private.control(jsonb_build_object('action','rollback','index',ix,'authority',next_stamp));
        raise exception 'rollback restored a superseded version' using errcode='XX000';
    exception when raise_exception then null; end;
    perform knowledge_private.control(manifest ||
        jsonb_build_object('index',changed_ix,'authority',next_stamp,'targets',
            jsonb_build_array(jsonb_build_object('doc',doc,'id',repeat('e',64),'version','synthetic-v2',
                'finding',repeat('b',64),'sections',1,'children',1))));
    perform knowledge_private.stage(jsonb_build_object('index',changed_ix,'authority',next_stamp,'document',doc_next));
    perform knowledge_private.control(jsonb_build_object('action','activate','index',changed_ix,'authority',next_stamp));
    perform set_config('role','ezcare_knowledge_read',true);
    req := req || jsonb_build_object('authority',next_stamp);
    if knowledge_private.read(req)->0->>'version' is distinct from 'synthetic-v2'
        or jsonb_array_length(knowledge_private.read(req || '{"version":"synthetic-v1"}')) <> 0
        or jsonb_array_length(knowledge_private.read(req || '{"action":"terminology","query":"D999999"}')->'results') <> 1 then
        raise exception 'updated version or scoped identifier is inconsistent';
    end if;
    hybrid_request := jsonb_build_object('config',model,'authority',next_stamp);
    hybrid_state := knowledge_private.hybrid(hybrid_request || '{"action":"state"}');
    hybrid_request := hybrid_request || jsonb_build_object('snapshot',hybrid_state->>'snapshot');
    if knowledge_private.hybrid(hybrid_request || jsonb_build_object('action','exact','vector',v::text))
            ->'result'->0->>'id' is distinct from repeat('a',64)
        or knowledge_private.hybrid(hybrid_request ||
            '{"action":"lexical","query":"fictional updated","lexical":"phrase","codes":[]}')
            ->'result'->0->>'id' is distinct from repeat('a',64)
        or knowledge_private.hybrid(hybrid_request ||
            '{"action":"lexical","query":"D999999","lexical":"plain","codes":["D999999"]}')
            ->'result'->0->>'id' is distinct from repeat('a',64)
        or knowledge_private.hybrid(hybrid_request ||
            '{"action":"terms","lookups":["D999999"],"collections":["patient_education"]}')
            ->'result'->'matches' is distinct from '[]'::jsonb
        or knowledge_private.hybrid(hybrid_request ||
            jsonb_build_object('action','context','ids',jsonb_build_array(repeat('5',64))))
            ->'result' is distinct from '[]'::jsonb then
        raise exception 'hybrid ranking crossed a finding, version or collection boundary';
    end if;
    perform set_config('role','none',true);
    update findings f set accepted=false,state='privacy_hold' where f.doc=fixtures.doc;
    perform set_config('role','ezcare_knowledge_read',true);
    if knowledge_private.hybrid(hybrid_request ||
        jsonb_build_object('action','context','ids',jsonb_build_array(repeat('a',64))))
        ->'result' is distinct from '[]'::jsonb then
        raise exception 'hybrid served newly held content';
    end if;
    perform set_config('role','none',true);
    update findings f set accepted=true,state='offline_synthetic_evaluation' where f.doc=fixtures.doc;
    perform set_config('role','ezcare_knowledge_ingest',true);
    perform knowledge_private.control(jsonb_build_object('action','deny','doc',doc,'reason','withdrawn fixture'));
    begin
        perform knowledge_private.control(jsonb_build_object('action','rollback','index',changed_ix,'authority',next_stamp));
        raise exception 'rollback revived a denied document' using errcode='XX000';
    exception when raise_exception then null; end;
    perform set_config('role','ezcare_knowledge_read',true);
    begin
        perform knowledge_private.hybrid(hybrid_request || '{"action":"assert"}');
        raise exception 'hybrid reused a snapshot after withdrawal' using errcode='XX000';
    exception when raise_exception then null; end;
    if knowledge_private.read(req) <> '[]'::jsonb
        or knowledge_private.read(req || '{"action":"terminology","query":"D999999"}')->'results' <> '[]'::jsonb then
        raise exception 'withdrawn fixture or source-linked term visible';
    end if;
    perform set_config('role','ezcare_knowledge_ingest',true);
    perform knowledge_private.control(jsonb_build_object('action','invalidate','index',changed_ix));
    perform set_config('role','ezcare_knowledge_read',true);
    begin
        perform knowledge_private.hybrid(hybrid_request || '{"action":"state"}');
        raise exception 'hybrid accessed an invalidated manifest' using errcode='XX000';
    exception when raise_exception then null; end;
    perform set_config('role','none',true);
end
$fixtures$;

rollback;
select 'knowledge pilot role, constraint, retrieval and lifecycle checks passed';
